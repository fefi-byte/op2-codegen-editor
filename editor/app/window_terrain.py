"""Gelaende bearbeiten: Kachel-Stempel setzen, Befahrbarkeit mitfuehren.

Die Kachelgrafik und der Zelltyp (Befahrbarkeit) stehen in derselben 32-Bit-
Zelle der Karte. Beim Stempeln wird die Grafik aus der TileGroup uebernommen
und der Zelltyp aus der gelernten Tabelle (mapview/celltypes.json) -- also
genau der Wert, den die Original-Designer fuer diese Kachel benutzt haben.
Ueber die Auswahl im Panel laesst sich der Zelltyp uebersteuern.

Terrain editing: stamp tile groups and carry the passability along. Graphic
and cell type live in the same 32-bit cell; stamping takes the graphic from
the tile group and the cell type from the learned table, unless the panel
overrides it.
"""
from __future__ import annotations

import sys

import numpy as np

from .common import *
from celltypes import (
    CLIFF, FAST, IMPASSABLE, MEDIUM, SLOW, SPECIAL, default_cell_type,
    speed_class,
)
from tileset import TILE, load_tileset
from .grounds import grounds
from .paint_layers import PaintLayers, B_EARTH, B_VOLCANO, B_CLIFF
from .panels.terrain_panel import POINT_BRUSH, MODE_TILES

# Live-Vorschau der Klippe: so lange muss die Maus stillstehen, bevor
# gerechnet wird. Der Loeser braucht im Median gut 20 ms; ohne Pause wuerde
# jede Mausbewegung eine Rechnung anstossen, die beim naechsten Pixel schon
# veraltet ist.
# Live cliff preview: the mouse has to rest this long before computing.
CLIFFS_LIVE_DELAY = 60      # ms
CLIFFS_LIVE_OPACITY = 0.85

# Farben des Befahrbarkeits-Overlays je Geschwindigkeitsklasse.
# Colors of the passability overlay per speed class.
SPEED_COLORS: dict[str, tuple[int, int, int]] = {
    FAST:       (120, 220, 120),
    MEDIUM:     (240, 220, 110),
    SLOW:       (240, 160,  80),
    IMPASSABLE: (230,  90,  90),
    CLIFF:      (170, 130, 240),
    SPECIAL:    (120, 220, 230),
}
OVERLAY_ALPHA = 75             # war 110: zu bunt, die Kacheln verschwanden

# Bis zu dieser Pinselgroesse wird waehrend des Ziehens live gerechnet.
# Up to this brush size the tiles are computed live while dragging.
LIVE_LIMIT = 21


class TerrainEdit:
    """Eine Stempel-Aktion fuer die Rueckgaengig-Liste.

    One stamp action for the undo stack: which cells changed, and how."""

    display = "Gelände"          # fuer die Statusmeldungen der Undo-Logik

    def __init__(self, changes: list[tuple[int, int, int]], was: str = ""):
        # (tile_index, alter Wert, neuer Wert)
        self.changes = changes
        self.was = was              # Beschriftung im Verlauf, z.B. "Erde"


class _TerrainMixin:
    # ------------------------------------------------------------------
    # Zustand / state

    def _reset_terrain_state(self):
        """Nach dem Laden einer Karte: Zwischenspeicher und Overlay verwerfen."""
        self._tile_pixmaps: dict[int, QPixmap] = {}
        self._tilesets_cache = None
        self._terrain_overlay_item = None
        self._terrain_preview_item = None
        self._tile_index_grid = None      # Kartengroesse kann sich aendern
        self._cell_cache = None
        self.map_edited = False
        # Die Stempel stehen in der Karte -- nach jedem Kartenwechsel neu
        # einlesen (beim ersten Aufruf gibt es das Panel noch nicht).
        # The stamps live in the map -- reload them after every map change
        # (on the first call the panel does not exist yet).
        if hasattr(self, "terrain_panel"):
            # load() statt refresh(): die Vorschaubilder gehoeren zur alten
            # Karte und muessen mit den Tilesets verworfen werden.
            # load() instead of refresh(): the thumbnails belong to the old
            # map and must be dropped together with its tilesets.
            self.terrain_panel.load()
        if self._terrain_active:
            self._refresh_terrain_overlay()

    def _init_terrain(self):
        self._terrain_active = False
        self._stroke_rect = None
        self._stroke_open = False
        self._cliffs_points = []
        self._cliffs_items = []
        self._cliffs_live_items = []
        self._cliffs_live_target = None
        self._cliffs_live_key = None
        self._cliffs_live_timer = QTimer(self)
        self._cliffs_live_timer.setSingleShot(True)
        self._cliffs_live_timer.setInterval(CLIFFS_LIVE_DELAY)
        self._cliffs_live_timer.timeout.connect(self._cliffs_live_compute)
        self._click_new = False
        self._terrain_brush = 1
        self._overlay_enabled = False
        self._overlay_mode = "speed"
        self._reset_terrain_state()

    def _set_overlay_options(self, enabled: bool, mode: str):
        """Schalter und Modus des Befahrbarkeits-Overlays uebernehmen.

        Apply the passability overlay's toggle and mode."""
        self._overlay_enabled = bool(enabled)
        self._overlay_mode = mode or "speed"
        if self._terrain_active:
            if self._overlay_enabled:
                self._refresh_terrain_overlay()
            else:
                self._clear_terrain_overlay()

    # ------------------------------------------------------------------
    # Aktivierung durch den Tab / activation from the tab

    def _set_terrain_mode(self, on: bool):
        """Gelaendemodus an/aus -- das Overlay haengt am Tab, nicht an einem
        eigenen Schalter.

        Terrain mode on/off -- the overlay follows the tab, not a separate
        toggle."""
        on = bool(on)
        if on == self._terrain_active:
            return
        self._terrain_active = on
        self.view.terrain_paint_enabled = on
        if not on:
            self._cliffs_live_path()
        if on:
            # Platzier- und Auswahlzustand merken und beim Verlassen
            # wiederherstellen -- sonst ist nach einem Besuch im Gelaende-Tab
            # das Platzieren dauerhaft aus.
            # Remember the placement/selection state and restore it on the way
            # out -- otherwise placing stays off for good after one visit to
            # the terrain tab.
            self._placement_was_active = self._placement_active
            self._prev_rect_select = self.view.rect_select_enabled
            self._placement_active = False
            self._clear_placement_preview()
            self.view.rect_select_enabled = True
            self.view.setCursor(Qt.CrossCursor)
            self._refresh_terrain_overlay()
            self.statusBar().showMessage(tr("terrain.status_active"))
        else:
            self.view.rect_select_enabled = self._prev_rect_select
            self.view.setCursor(Qt.ArrowCursor)
            self._clear_terrain_overlay()
            self._clear_terrain_preview()
            if self._placement_was_active:
                self._activate_placement()
        self._terrain_banner_update()

    def _terrain_banner_update(self):
        """Ein Schild oben links auf der Karte, solange Gelaende gemalt wird.

        Ob man gerade Gelaende veraendert oder Objekte setzt, war nur an der
        Statuszeile zu erkennen. Das Schild nennt auch den Pinsel.
        A badge in the map's top-left corner while terrain is being painted,
        naming the brush.
        """
        banner = getattr(self.view, "_terrain_banner", None)
        if not self._terrain_active:
            if banner is not None:
                banner.hide()
            return
        if banner is None:
            banner = QLabel(self.view)
            banner.setObjectName("gelaende_banner")
            banner.setStyleSheet(
                "QLabel#gelaende_banner { background: rgba(250, 179, 135, 215);"
                " color: #1e1e2e; font-weight: bold; padding: 4px 10px;"
                " border-radius: 4px; }")
            banner.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            banner.move(12, 12)
            self.view._terrain_banner = banner
        brush_ = self.terrain_panel.selected_brush()
        if self.terrain_panel.mode_() == MODE_TILES:
            s = self.terrain_panel.tile_stamp()
            name = s.display_name if s is not None else tr("tiles.none_short")
            if getattr(self, "_package_frame_on", False):
                name = tr("tiles.banner_frame")
            banner.setText(tr("window.tiles_banner", name=name))
        else:
            banner.setText(tr("window.terrain_banner",
                              brush=tr(f"terrain.brush_{brush_}")))
        banner.adjustSize()
        banner.show()
        banner.raise_()

    # ------------------------------------------------------------------
    # Kachelgrafiken / tile graphics

    def _tilesets(self):
        if self._tilesets_cache is None:
            self._tilesets_cache = {}
            for i, ts in enumerate(self.map.tileset_sources):
                if ts.filename:
                    try:
                        self._tilesets_cache[i] = load_tileset(
                            self.res.read_file(ts.filename + ".bmp"))
                    except Exception as e:  # Kacheln dieses Satzes bleiben leer
                        print(f"Tileset {ts.filename}.bmp nicht ladbar: {e}",
                              file=sys.stderr)
        return self._tilesets_cache

    def _tile_pixmap(self, mapping_index: int) -> QPixmap | None:
        """32x32-Grafik zu einem TileMapping-Index (gepuffert).

        32x32 graphic for a tile mapping index (cached)."""
        cached = self._tile_pixmaps.get(mapping_index)
        if cached is not None:
            return cached
        try:
            m = self.map.tile_mappings[mapping_index]
        except IndexError:
            return None
        ts = self._tilesets().get(m.tileset_index)
        if ts is None or m.tile_graphic_index >= ts.num_tiles:
            return None
        block = ts.pixels[m.tile_graphic_index * TILE:(m.tile_graphic_index + 1) * TILE, :]
        rgb = np.ascontiguousarray(ts.palette[block][:, :, :3].astype(np.uint8))
        img = QImage(rgb.data, TILE, TILE, TILE * 3, QImage.Format_RGB888).copy()
        pix = QPixmap.fromImage(img)
        self._tile_pixmaps[mapping_index] = pix
        return pix

    # ------------------------------------------------------------------
    # Stempeln / stamping

    def _paint_layers(self):
        """Malebenen der geladenen Karte, bei Bedarf aufgebaut."""
        if self.map is None:
            return None
        # Nicht nur auf ein anderes Kartenobjekt pruefen, sondern auf einen
        # anderen INHALT. "Neue Karte" schreibt in dasselbe Op2Map-Objekt --
        # die Pruefung auf Objektgleichheit ging deshalb gut, und der Pinsel
        # arbeitete anschliessend mit den Hoehen- und Biomebenen der ALTEN
        # Karte. Beim Malen kam dadurch voelliger Unsinn heraus.
        # Do not only check for a different map object but for different
        # CONTENT. "New map" writes into the same Op2Map object, so the identity
        # check passed and the brush then worked with the height and biome
        # layers of the OLD map, producing complete nonsense while painting.
        mark = (id(self.map), len(self.map.tiles),
                 int(sum(self.map.tiles[::97])))
        layers = self._layers
        if (layers is None or layers.map is not self.map
                or self._layers_mark != mark):
            # Ohne OP2MappingLib gibt es keine Malebenen: melden statt malen.
            # Without OP2MappingLib there are no paint layers: report it.
            try:
                layers = PaintLayers(self.map)
            except RuntimeError as e:
                self._layers = None
                self.statusBar().showMessage(str(e))
                if not getattr(self, "_maplib_missing_reported", False):
                    self._maplib_missing_reported = True
                    QMessageBox.warning(self, tr("terrain.maplib_fehlt_titel"), str(e))
                return None
            self._layers = layers
            self._layers_mark = mark
        return layers

    def _terrain_cells(self, tx: int, ty: int) -> list[tuple[int, int]]:
        """Zellen unter dem Pinsel -> [(x, y)].

        Runder Pinsel statt Quadrat: ein quadratischer Abdruck zeichnet sich
        als Stufe in die Klippenkante, ein runder nicht.

        Cells under the brush. A round brush rather than a square one: a square
        footprint prints itself as a step into the cliff edge, a round one
        does not.
        """
        if self.map is None or not hasattr(self, "terrain_panel"):
            return []
        if self.terrain_panel.selected_brush() in POINT_BRUSH:
            return [(tx, ty)]
        r = self.terrain_panel.brush_radius()
        half = r // 2
        cell_list = []
        for dy in range(-half, half + 1):
            for dx in range(-half, half + 1):
                if dx * dx + dy * dy > (half + 0.5) ** 2:
                    continue
                x, y = tx + dx, ty + dy
                if 0 <= x < self.map.width and 0 <= y < self.map.height:
                    cell_list.append((x, y))
        return cell_list or [(tx, ty)]

    def _brush_name(self) -> str:
        return tr("terrain.brush_" + self.terrain_panel.selected_brush())

    def _terrain_stroke_begin(self):
        """Anfang eines Pinselstrichs."""
        self._stroke_rect = None
        self._stroke_back = []
        self._stroke_open = True
        self._tile_last = None
        if self.terrain_panel.mode_() == MODE_TILES:
            if getattr(self, "_package_frame_on", False):
                self._package_frame_start = None
            return
        layers = self._paint_layers()
        if layers is not None:
            layers.stroke_begin()
        # Nur der erste Aufruf eines Strichs zaehlt als Klick. Der
        # Klippenpinsel setzt sonst bei jeder Mausbewegung einen Punkt.
        # Only a stroke's first call counts as a click, otherwise the cliff
        # brush would add a point on every mouse move.
        self._click_new = True

    def _terrain_stroke_finish(self):
        """Ende des Strichs: einmal rechnen und alles auf einmal setzen."""
        if self.terrain_panel.mode_() == MODE_TILES:
            if getattr(self, "_package_frame_on", False):
                self._stroke_open = False
                if getattr(self, "_package_frame_start", None) is not None:
                    self._package_frame_done(*self._package_frame_end)
                return
            self._stroke_open = False
            self._tile_last = None
            collected, self._stroke_back = self._stroke_back, []
            if collected:
                s = self.terrain_panel.tile_stamp()
                was = s.name if s is not None and not s.single else tr("tiles.undo_single")
                self._push_undo("terrain", TerrainEdit(collected, was))
            return
        rect_ = self._stroke_rect
        collected = self._stroke_back
        self._stroke_rect = None
        self._stroke_back = []
        self._stroke_open = False
        layers = self._paint_layers()
        if rect_ is None:
            # Live gerechnet -- nur noch den gesammelten Strich in die
            # Rueckgaengig-Kette legen.
            # Computed live -- only the collected stroke still goes into the
            # undo chain.
            if layers is not None:
                collected = self._edge_follow_up(layers, collected)
            if collected:
                self._push_undo("terrain", TerrainEdit(collected, self._brush_name()))
            return
        if layers is None:
            return
        from PySide6.QtWidgets import QApplication
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            change_list = layers.synth_region(rect_)
            self._terrain_adopt(change_list, tr("terrain.brush_"
                                                      + self.terrain_panel.selected_brush()))
        finally:
            QApplication.restoreOverrideCursor()
            # Schutz nur fuer die Dauer des Strichs -- sonst blieben alle je
            # gemalten Zellen fuer immer von der Mischzone ausgenommen. Danach
            # den Bereich einmal ohne Schutz nachrechnen, damit die Grenze auch
            # auf der Innenseite eine Uebergangskachel bekommt.
            # Protection only for the duration of the stroke, otherwise every
            # cell ever painted would stay excluded from the blend zone.
            # Afterwards recompute the area once without protection so the
            # border gets a transition tile on its inner side as well.
            rest = self._edge_follow_up(layers, [])
            if rest:
                # Rand und geschlossene Klippenenden ebenfalls rueckgaengig
                # machbar -- bisher fielen sie aus der Kette.
                self._push_undo("terrain", TerrainEdit(rest, tr("window.verlauf_rand")))

    def _edge_follow_up(self, layers, collected):
        """Nach dem Strich einmal ohne Schutz rechnen -- fuer die Innenkante."""
        area = layers.stroke_finish()
        if area is None:
            return collected
        # Hat der Strich eine Klippe durchschnitten, die Enden ZUERST
        # schliessen -- das Nachrechnen des Rands richtet dann auch den Boden an
        # den neuen Enden mit aus.
        # If the stroke cut through a cliff, close the ends BEFORE recomputing
        # the rim, which then also fixes the ground at the new ends.
        cut, cut_area = layers.cliffs_cuts_close()
        if cut:
            collected = self._changes_write(cut, collected)
            bx0, by0, bx1, by1 = area
            sx0, sy0, sx1, sy1 = cut_area
            area = (min(bx0, sx0), min(by0, sy0), max(bx1, sx1), max(by1, sy1))
        change_list = layers.synth_region(area)
        if not change_list:
            return collected
        for x, y, tile, cell_type in change_list:
            i = self.map.tile_index(x, y)
            old_value = self.map.tiles[i]
            self.map.set_tile(x, y, tile, cell_type)
            if self.map.tiles[i] != old_value:
                collected = list(collected) + [(i, old_value, self.map.tiles[i])]
        coords = [(x, y) for x, y, _, _ in change_list]
        self._repaint_tiles(coords)
        self._patch_cells(coords)
        self._refresh_terrain_overlay()
        return collected

    def _changes_write(self, change_list, collected):
        """Kacheln in die Karte schreiben, zeichnen, Rueckgaengig-Daten sammeln."""
        for x, y, tile, cell_type in change_list:
            i = self.map.tile_index(x, y)
            old_value = self.map.tiles[i]
            self.map.set_tile(x, y, tile, cell_type)
            if self.map.tiles[i] != old_value:
                collected = list(collected) + [(i, old_value, self.map.tiles[i])]
        coords = [(x, y) for x, y, _, _ in change_list]
        self._repaint_tiles(coords)
        self._patch_cells(coords)
        return collected

    def _transitions_cleanup(self):
        """Alle Uebergangskacheln der Karte neu bestimmen.

        Nuetzlich nach dem Laden einer fremden Karte oder nach vielen
        Einzelstrichen: der Aufruf leitet jede Uebergangskachel aus dem
        Familienfeld ab und ersetzt die, an deren Stelle gar keine Grenze
        liegt, durch reinen Boden.

        Recompute every transition tile of the map. Useful after loading a
        foreign map or after many individual strokes: derives each transition
        tile from the family field and replaces those sitting where there is no
        border at all with pure ground.
        """
        layers = self._paint_layers()
        if layers is None:
            return
        change_list = layers.transitions_cleanup()
        self._terrain_adopt(change_list, tr("terrain.btn_aufraeumen"))
        self.statusBar().showMessage(
            tr("terrain.aufgeraeumt", n=len(change_list)), 4000)

    def _terrain_adopt(self, change_list, was: str, collect: bool = False):
        """Berechnete Kacheln setzen, zeichnen und in die Rueckgaengig-Kette."""
        if not change_list:
            self._refresh_terrain_overlay()
            return
        back: list[tuple[int, int, int]] = []
        for x, y, tile, cell_type in change_list:
            i = self.map.tile_index(x, y)
            old_value = self.map.tiles[i]
            self.map.set_tile(x, y, tile, cell_type)
            if self.map.tiles[i] != old_value:
                back.append((i, old_value, self.map.tiles[i]))
        coords = [(x, y) for x, y, _, _ in change_list]
        self._repaint_tiles(coords)
        self._patch_cells(coords)
        if not back:
            return
        self._mark_map_edited()
        if collect:
            # Waehrend eines Strichs sammeln -- sonst entstuende je
            # Mausschritt ein eigener Rueckgaengig-Eintrag.
            # Collect during a stroke, otherwise every mouse step would produce
            # its own undo entry.
            self._stroke_back = self._stroke_back + back
        else:
            self._push_undo("terrain", TerrainEdit(back, was))
        self._refresh_terrain_overlay()
        self.statusBar().showMessage(
            tr("terrain.status_painted", brush=was, n=len(back)))

    def _terrain_stamp(self, tx: int, ty: int):
        """Pinselstrich: Absicht in die Ebenen malen, Kacheln neu ableiten.

        Gemalt wird nicht die Kachel, sondern was dort sein soll. Die Kacheln
        rechnet `synth_region` daraus aus -- inklusive Klippenband an der neuen
        Hoehenkante, mit Zelltyp und passenden Nachbarn.

        A brush stroke paints intent into the layers, not tiles. `synth_region`
        derives the tiles from it, including the cliff band along the new
        height edge with its cell type and matching neighbours.
        """
        # Unter einer groben Karte (Neue Karte rechnet noch) liegt die alte,
        # unsichtbare Karte -- dort nicht malen (editor#19).
        # Under a rough map the old, hidden map lies -- don't paint there.
        if getattr(self, "_coarse_map", None) is not None:
            self.statusBar().showMessage(tr("newmap.grob_nicht_malen"))
            return
        if self.terrain_panel.mode_() == MODE_TILES:
            if getattr(self, "_package_frame_on", False):
                if self._package_frame_start is None:
                    self._package_frame_start = (tx, ty)
                self._package_frame_end = (tx, ty)
                self._package_frame_draw(tx, ty)
                return
            self._tile_set(tx, ty)
            return
        layers = self._paint_layers()
        if layers is None:
            return
        cell_list = self._terrain_cells(tx, ty)
        if not cell_list:
            return
        brush = self.terrain_panel.selected_brush()
        if brush == B_CLIFF:
            self._cliff_point(tx, ty)
            return
        rect_ = layers.male(brush, cell_list)
        if rect_ is None:
            return
        if brush == B_VOLCANO:
            self._stamp_volcano(rect_, layers)

        # Waehrend des Ziehens nur die Ebenen malen und den Bereich merken.
        # Das Ableiten der Kacheln dauert bei grossem Pinsel ueber eine
        # Sekunde -- bei jeder Mausbewegung waere das unbenutzbar. Gerechnet
        # wird einmal beim Loslassen.
        # While dragging, only paint the layers and remember the region.
        # Deriving the tiles takes over a second with a large brush -- doing
        # that on every mouse move would be unusable. It is computed once on
        # release.
        if self._stroke_open:
            # Kleiner Pinsel rechnet live mit, grosser sammelt. Gemessen
            # braucht ein Strich beim Ziehen 51 ms bei Pinsel 11 und 114 ms
            # bei 21 -- darueber ruckelt es sichtbar, also wird dann erst beim
            # Loslassen gerechnet.
            # A small brush computes live, a large one collects. Measured, a
            # drag step takes 51 ms at brush 11 and 114 ms at 21 -- above that
            # it stutters visibly, so it is computed on release instead.
            if self.terrain_panel.brush_radius() > LIVE_LIMIT:
                previous_ = self._stroke_rect
                if previous_ is None:
                    self._stroke_rect = tuple(rect_)
                else:
                    a, b, c, d = previous_
                    self._stroke_rect = (min(a, rect_[0]), min(b, rect_[1]),
                                             max(c, rect_[2]), max(d, rect_[3]))
                self._update_terrain_preview(tx, ty)
                return
            self._terrain_adopt(layers.synth_region(rect_),
                                      tr(f"terrain.brush_{brush}"), collect=True)
            self._update_terrain_preview(tx, ty)
            return
        change_list = layers.synth_region(rect_)
        layers.stroke_finish()
        if not change_list:
            self._refresh_terrain_overlay()
            return
        back: list[tuple[int, int, int]] = []
        for x, y, tile, cell_type in change_list:
            i = self.map.tile_index(x, y)
            old_value = self.map.tiles[i]
            self.map.set_tile(x, y, tile, cell_type)
            if self.map.tiles[i] != old_value:
                back.append((i, old_value, self.map.tiles[i]))
        coords = [(x, y) for x, y, _, _ in change_list]
        self._repaint_tiles(coords)
        self._patch_cells(coords)
        if not back:
            return
        self._mark_map_edited()
        self._push_undo("terrain", TerrainEdit(back, self._brush_name()))
        self._refresh_terrain_overlay()
        self.statusBar().showMessage(
            tr("terrain.status_painted", brush=tr(f"terrain.brush_{brush}"),
               n=len(back)))

    # ------------------------------------------------------------------
    # Klippenlinie / cliff line

    # ------------------------------------------------------------------
    # Live-Vorschau der Klippe / live cliff preview

    def _stamp_volcano(self, rect_, layers):
        """Vulkanstempel setzen -- der ist ein festes Bauteil, keine Flaeche."""
        import numpy as np
        mx = (rect_[0] + rect_[2]) // 2
        my = (rect_[1] + rect_[3]) // 2
        # Der groesste Stempel des Profils, der auf die Karte passt. Die
        # Bibliothek setzt Vulkane nur beim Erzeugen; einen Stempel-Aufruf hat
        # sie nicht, also legt der Editor den Block aus ihren Profildaten.
        # The largest profile stamp that fits. The library only places
        # volcanoes while generating and has no stamp call, so the editor lays
        # the block from its profile data.
        w, h = self.map.width, self.map.height
        matching = [v for v in layers.tm.volcanoes if v.width_ <= w and v.height_ <= h]
        if not matching:
            return
        v = max(matching, key=lambda v: v.width_ * v.height_)
        x0 = int(np.clip(mx - v.width_ // 2, 0, w - v.width_))
        y0 = int(np.clip(my - v.height_ // 2, 0, h - v.height_))
        for dy in range(v.height_):
            for dx in range(v.width_):
                self.map.set_tile(x0 + dx, y0 + dy, int(v.tile_list[dy, dx]),
                                  int(v.cell_types[dy, dx]))

    def _terrain_pick(self, tx: int, ty: int):
        """Rechtsklick: Pinsel auf das umschalten, was dort schon liegt.

        Right-click: switch the brush to whatever is already there."""
        if self.terrain_panel.mode_() == MODE_TILES:
            if self.map is not None and 0 <= tx < self.map.width and 0 <= ty < self.map.height:
                tile = self.map.tile_mapping_index(tx, ty)
                self.terrain_panel.palette.tile_choose(tile)
                self.statusBar().showMessage(tr("tiles.status_picked", n=tile))
            return
        layers = self._paint_layers()
        if layers is None or not (0 <= tx < self.map.width and 0 <= ty < self.map.height):
            return
        # Auch auf Hochland wird der BODEN aufgenommen. Frueher schaltete es
        # dort auf den Hochland-Pinsel um -- den gibt es nicht mehr, und die
        # Hoehe ist ohnehin nichts, was man aufnehmen und weitermalen koennte.
        # On highland the GROUND is picked too: it used to switch to the
        # highland brush, which no longer exists.
        fam = int(layers.family_[ty, tx])
        name_list = layers.tm.families
        brush = name_list[fam] if 0 <= fam < len(name_list) else B_EARTH
        self.terrain_panel.set_brush(brush)
        self.statusBar().showMessage(
            tr("terrain.status_picked_brush", brush=tr(f"terrain.brush_{brush}")))

    def _map_show(self):
        """Kartenbild als Kachel-Element in die (leere) Szene setzen.

        Put the map image into the (empty) scene as a tiled item."""
        from .map_image import MapsItem
        item = MapsItem(self.map, self._tilesets)
        self.scene.addItem(item)
        self._map_item = item
        self.scene.setSceneRect(item.boundingRect())

    def _repaint_tiles(self, coords):
        """Geaenderte Kacheln nachzeichnen: nur ihre Bloecke werden verworfen
        und beim naechsten Zeichnen neu aufgebaut (siehe map_image.py).

        Repaint changed tiles: only their blocks are dropped and rebuilt on
        the next paint (see map_image.py)."""
        if self._map_item is not None:
            self._map_item.tiles_changed(coords)

    def _repaint_tile(self, x: int, y: int):
        self._repaint_tiles([(x, y)])

    def _mark_map_edited(self):
        if not self.map_edited:
            self.map_edited = True
            self.statusBar().showMessage(tr("terrain.status_first_edit"))

    # ------------------------------------------------------------------
    # Overlay / passability overlay

    def _cell_grid(self) -> np.ndarray:
        """Zelltypen als (Hoehe, Breite)-Array.

        Die Kacheln liegen in vertikalen 32er-Streifen; die Umrechnung nach
        (y, x) wird einmal je Karte vorberechnet.

        Cell types as a (height, width) array. Tiles are stored in vertical
        32-column strips; the (y, x) mapping is computed once per map."""
        w, h = self.map.width, self.map.height
        cache = self._cell_cache
        if cache is not None and cache.shape == (h, w):
            return cache
        grid = self._tile_index_grid
        if grid is None or grid.shape != (h, w):
            ys, xs = np.meshgrid(np.arange(h), np.arange(w), indexing="ij")
            grid = ((xs >> 5) * h + ys) * 32 + (xs & 0x1F)
            self._tile_index_grid = grid
        tiles = np.asarray(self.map.tiles, dtype=np.uint32)
        cache = (tiles[grid] & 0x1F).astype(np.uint8)
        self._cell_cache = cache
        return cache

    def _patch_cells(self, coords):
        """Geaenderte Zellen im Puffer nachziehen.

        Das komplette Array aus der Kachelliste neu aufzubauen kostet je
        Stempel ~35 ms; punktuelles Nachziehen ist praktisch gratis.

        Update changed cells in the cache. Rebuilding the whole array from the
        tile list costs ~35 ms per stamp; patching is practically free."""
        cache = self._cell_cache
        if cache is None:
            return
        for x, y in coords:
            if 0 <= x < cache.shape[1] and 0 <= y < cache.shape[0]:
                cache[y, x] = self.map.cell_type(x, y)

    def _overlay_lut(self) -> np.ndarray:
        """Farbtabelle Zelltyp -> RGBA (32 Eintraege).

        Colour lookup table cell type -> RGBA (32 entries)."""
        blocked_only = self._overlay_mode == "blocked"
        lut = np.zeros((32, 4), dtype=np.uint8)
        for cell in range(32):
            cls = speed_class(cell)
            # Hindernis-Modus: nur Sperren und Klippen einfaerben, alles
            # Befahrbare bleibt durchsichtig.
            # Obstacle mode: tint only blockers and cliffs, everything
            # passable stays clear.
            if blocked_only and cls not in (IMPASSABLE, CLIFF):
                continue
            r, g, b = SPEED_COLORS.get(cls, SPEED_COLORS[SPECIAL])
            lut[cell] = (r, g, b, 160 if blocked_only else OVERLAY_ALPHA)
        return lut

    def _terrain_overlay_pixmap(self) -> QPixmap:
        """Ein Pixel je Kachel -- die Skalierung uebernimmt die Szene.

        Ein Pixmap in voller Kachelaufloesung waere auf einer 256x256-Karte
        8192x8192 Pixel gross; das Item wird stattdessen um TILE skaliert.

        One pixel per tile -- the scene does the scaling. A pixmap at full
        tile resolution would be 8192x8192 on a 256x256 map; the item is
        scaled by TILE instead."""
        w, h = self.map.width, self.map.height
        if self._overlay_mode == "height":
            # Hoehenansicht: beim Malen muss man sehen, wo Hochland liegt --
            # die Klippe ist nur die Kante davon, nicht die Flaeche.
            # Height view: while painting you have to see where the highland
            # is -- the cliff is only its edge, not the area.
            layers = self._paint_layers()
            rgba = np.zeros((h, w, 4), dtype=np.uint8)
            if layers is not None:
                high = layers.height_.astype(bool)
                rgba[high] = (200, 170, 90, 90)
                rgba[~high] = (60, 90, 120, 45)
            rgba = np.ascontiguousarray(rgba)
        else:
            rgba = np.ascontiguousarray(self._overlay_lut()[self._cell_grid()])
        img = QImage(rgba.data, w, h, w * 4, QImage.Format_RGBA8888).copy()
        return QPixmap.fromImage(img)

    def _refresh_terrain_overlay(self):
        if not self._terrain_active or self.map is None:
            return
        if not self._overlay_enabled:
            self._clear_terrain_overlay()
            return
        pix = self._terrain_overlay_pixmap()
        item = self._terrain_overlay_item
        if item is None:
            item = self.scene.addPixmap(pix)
            item.setZValue(900)
            item.setScale(TILE)
            self._terrain_overlay_item = item
        else:
            item.setPixmap(pix)

    def _clear_terrain_overlay(self):
        item = self._terrain_overlay_item
        if item is not None:
            try:
                self.scene.removeItem(item)
            except RuntimeError:
                pass
            self._terrain_overlay_item = None

    # ------------------------------------------------------------------
    # Vorschau unter dem Mauszeiger / cursor preview

    def _update_terrain_preview(self, tx: int, ty: int):
        self._clear_terrain_preview()
        if self.terrain_panel.mode_() == MODE_TILES:
            if not getattr(self, "_package_frame_on", False):
                self._tile_preview(tx, ty)
            return
        if self.terrain_panel.selected_brush() == B_CLIFF:
            self._cliffs_target_ring(tx, ty)
            return
        self._cliffs_live_path()
        cells = self._terrain_cells(tx, ty)
        if not cells:
            return
        xs = [c[0] for c in cells]
        ys = [c[1] for c in cells]
        rect = QGraphicsRectItem(min(xs) * SCENE_TILE, min(ys) * SCENE_TILE,
                                 (max(xs) - min(xs) + 1) * SCENE_TILE,
                                 (max(ys) - min(ys) + 1) * SCENE_TILE)
        rect.setPen(QPen(QColor(255, 255, 255), 2, Qt.DashLine))
        rect.setZValue(1000)
        self.scene.addItem(rect)
        self._terrain_preview_item = rect

    def _clear_terrain_preview(self):
        item = self._terrain_preview_item
        if item is not None:
            try:
                self.scene.removeItem(item)
            except RuntimeError:
                pass
            self._terrain_preview_item = None

    # ------------------------------------------------------------------
    # Kacheln und Gruppen einzeln setzen / place tiles and groups one by one

    def _terrain_mode_switched(self):
        self._clear_terrain_preview()
        self._cliffs_live_path()
        self._terrain_banner_update()

    def _tile_anchor(self, s, tx: int, ty: int) -> tuple[int, int]:
        """Linke obere Ecke: der Stempel sitzt mittig unter dem Mauszeiger."""
        return tx - (s.width_ - 1) // 2, ty - (s.height_ - 1) // 2

    def _tile_preview(self, tx: int, ty: int):
        s = self.terrain_panel.tile_stamp()
        if s is None or self.map is None:
            return
        from PySide6.QtWidgets import QGraphicsItemGroup
        x0, y0 = self._tile_anchor(s, tx, ty)
        item_key = (id(s), id(self.map))
        if getattr(self, "_tile_image_key", None) != item_key:
            self._tile_image = self.terrain_panel.palette.img_(s)
            self._tile_image_key = item_key
        group_ = QGraphicsItemGroup()
        img_ = QGraphicsPixmapItem(self._tile_image)
        img_.setOpacity(0.8)
        img_.setPos(x0 * SCENE_TILE, y0 * SCENE_TILE)
        group_.addToGroup(img_)
        frame_ = QGraphicsRectItem(x0 * SCENE_TILE, y0 * SCENE_TILE,
                                   s.width_ * SCENE_TILE, s.height_ * SCENE_TILE)
        color_ = QColor(243, 139, 168) if self._package_foreign_ground(s, x0, y0) else QColor(249, 226, 175)
        pen = QPen(color_, 2, Qt.DashLine)
        pen.setCosmetic(True)
        frame_.setPen(pen)
        group_.addToGroup(frame_)
        group_.setZValue(1000)
        self.scene.addItem(group_)
        self._terrain_preview_item = group_

    def _package_foreign_ground(self, s, x0: int, y0: int) -> bool:
        """Liegt ein Paket ueberwiegend auf einem anderen Boden als seinem?"""
        if getattr(s, "package", None) is None or self.map is None:
            return False
        tm = grounds()
        wanted = next(iter(s.family_list))
        different = total = 0
        for dy in range(s.height_):
            for dx in range(s.width_):
                x, y = x0 + dx, y0 + dy
                if not (0 <= x < self.map.width and 0 <= y < self.map.height):
                    continue
                f = int(tm.family_of[self.map.tile_mapping_index(x, y)])
                if 0 <= f < len(tm.families):
                    total += 1
                    different += tm.families[f] != wanted and not (wanted == "roc" and tm.families[f] == "lav")
        return total > 0 and different > 0.3 * total

    # --- Bereich als Paket speichern / save an area as a package ---------

    def _package_frame_toggle(self, on_: bool):
        self._package_frame_on = bool(on_)
        self._package_frame_start = None
        self._package_frame_path()
        self._clear_terrain_preview()
        self._terrain_banner_update()
        if on_:
            self.statusBar().showMessage(tr("tiles.status_frame_hint"))

    def _package_frame_path(self):
        item = getattr(self, "_package_frame_item", None)
        if item is not None:
            try:
                self.scene.removeItem(item)
            except RuntimeError:
                pass
        self._package_frame_item = None

    def _package_frame_draw(self, tx: int, ty: int):
        self._package_frame_path()
        sx, sy = self._package_frame_start
        x0, y0 = min(sx, tx), min(sy, ty)
        x1, y1 = max(sx, tx), max(sy, ty)
        r = QGraphicsRectItem(x0 * SCENE_TILE, y0 * SCENE_TILE,
                              (x1 - x0 + 1) * SCENE_TILE, (y1 - y0 + 1) * SCENE_TILE)
        pen = QPen(QColor(137, 180, 250), 2, Qt.DashLine)
        pen.setCosmetic(True)
        r.setPen(pen)
        r.setBrush(QBrush(QColor(137, 180, 250, 40)))
        r.setZValue(1001)
        self.scene.addItem(r)
        self._package_frame_item = r

    def _package_frame_done(self, tx: int, ty: int):
        """Details im Rahmen einsammeln, nach dem Namen fragen, speichern."""
        import packages
        from PySide6.QtWidgets import QInputDialog
        sx, sy = self._package_frame_start
        self._package_frame_start = None
        self._package_frame_path()
        x0, y0 = max(0, min(sx, tx)), max(0, min(sy, ty))
        x1 = min(self.map.width - 1, max(sx, tx))
        y1 = min(self.map.height - 1, max(sy, ty))
        tile_list = np.array([[self.map.tile_mapping_index(x, y) for x in range(x0, x1 + 1)]
                            for y in range(y0, y1 + 1)], dtype=np.int32)
        tm = grounds()

        def family_from(k):
            name = tm.family_(int(k))
            return "roc" if name == "lav" else name
        package = packages.from_area(tile_list, family_from, source_name=f"{self.map_name} ({x0},{y0})")
        if package is None:
            QMessageBox.information(self, tr("tiles.dlg_package_title"), tr("tiles.no_details"))
            return
        suggestion = f"{tr('tiles.fam_' + package.ground)} – {tr('tiles.paket_art_' + package.kind_name)}"
        name, ok = QInputDialog.getText(
            self, tr("tiles.dlg_package_title"),
            tr("tiles.dlg_package_text", n=len(package.parts), w=package.width_, h=package.height_),
            text=suggestion)
        if not ok or not name.strip():
            return
        package.name = name.strip()
        file_path = packages.own_save(package)
        self.terrain_panel.palette.package_btn.setChecked(False)
        self.terrain_panel.palette.new_load(choose=package.name)
        self.statusBar().showMessage(tr("tiles.status_package_saved", name=package.name, file_path=file_path.name))

    def _tile_set(self, tx: int, ty: int):
        """Gewaehlte Kachel/Gruppe an (tx, ty) setzen -- beim Ziehen fortlaufend,
        Gruppen ohne sich selbst zu ueberlappen.

        Place the chosen tile/group at (tx, ty); while dragging, keep placing,
        groups without overlapping themselves."""
        import celltypes as _ct
        s = self.terrain_panel.tile_stamp()
        if s is None or self.map is None:
            if s is None:
                self.statusBar().showMessage(tr("tiles.status_choose_first"))
            return
        x0, y0 = self._tile_anchor(s, tx, ty)
        new_value = (x0, y0, x0 + s.width_, y0 + s.height_)
        last = getattr(self, "_tile_last", None) if self._stroke_open else None
        if last is not None:
            if last[:2] == new_value[:2]:
                return
            # Ueberlappt der neue Abdruck den vorigen? Dann noch nicht setzen.
            if s.width_ * s.height_ > 1 and not (new_value[2] <= last[0] or last[2] <= new_value[0]
                                               or new_value[3] <= last[1] or last[3] <= new_value[1]):
                return
        self._tile_last = new_value
        foreign = self._package_foreign_ground(s, x0, y0)
        back = []
        coords = []
        layers = self._layers
        for dy in range(s.height_):
            for dx in range(s.width_):
                x, y = x0 + dx, y0 + dy
                if not (0 <= x < self.map.width and 0 <= y < self.map.height):
                    continue
                tile = int(s.tile(dx, dy))
                if tile < 0:
                    continue                # Paket: hier bleibt der Boden
                cell_type = _ct.default_cell_type(tile)
                i = self.map.tile_index(x, y)
                old_value = self.map.tiles[i]
                self.map.set_tile(x, y, tile, cell_type)
                if self.map.tiles[i] != old_value:
                    back.append((i, old_value, self.map.tiles[i]))
                    coords.append((x, y))
                    # Malebene mitfuehren, damit ein spaeterer Pinselstrich
                    # daneben den richtigen Untergrund sieht.
                    if layers is not None:
                        f = int(layers.tm.family_of[tile]) if tile < len(layers.tm.family_of) else -1
                        if 0 <= f < len(layers.tm.families):
                            layers.family_[y, x] = f
        if not back:
            return
        self._repaint_tiles(coords)
        self._patch_cells(coords)
        self._mark_map_edited()
        if self._stroke_open:
            self._stroke_back = self._stroke_back + back
        else:
            was = s.name if not s.single else tr("tiles.undo_single")
            self._push_undo("terrain", TerrainEdit(back, was))
        self._refresh_terrain_overlay()
        if foreign:
            self.statusBar().showMessage(tr("tiles.status_wrong_ground", name=s.name,
                                            ground=tr("tiles.fam_" + next(iter(s.family_list)))))
        else:
            self.statusBar().showMessage(tr("tiles.status_placed", name=s.display_name,
                                            x=x0, y=y0))

    # ------------------------------------------------------------------
    # Rueckgaengig / undo

    def _apply_terrain_changes(self, edit: "TerrainEdit", forward: bool):
        for i, old, new in edit.changes:
            self.map.tiles[i] = new if forward else old
        self._redraw_terrain_cells(edit)
        self._mark_map_edited()
        self._refresh_terrain_overlay()

    def _redraw_terrain_cells(self, edit: "TerrainEdit"):
        """Betroffene Kacheln neu zeichnen (Index -> x/y zurueckrechnen)."""
        height = self.map.height
        coords = []
        for i, _old, _new in edit.changes:
            lower_x = i % 32
            rest = i // 32
            y = rest % height
            upper_x = rest // height
            coords.append((upper_x * 32 + lower_x, y))
        self._repaint_tiles(coords)
        self._patch_cells(coords)

    def _terrain_brush_step(self, delta: int):
        self._terrain_brush = max(1, min(15, self._terrain_brush + delta))
        if hasattr(self, "terrain_panel"):
            self.terrain_panel.set_brush_size(self._terrain_brush)
        self.statusBar().showMessage(tr("terrain.status_brush", n=self._terrain_brush))

    # ------------------------------------------------------------------
    # Speichern / saving

    # ------------------------------------------------------------------
    # Neue Karte erzeugen / generate a new map

    def _tile_average_colors(self, indices) -> np.ndarray:
        """Durchschnittsfarbe je Kachelgrafik -- fuer die schnelle Vorschau.

        Average colour per tile graphic -- for the fast preview."""
        tsets = self._tilesets()
        out = np.zeros((len(indices), 3), dtype=np.uint8)
        for row, idx in enumerate(indices):
            try:
                mapping = self.map.tile_mappings[int(idx)]
            except IndexError:
                continue
            ts = tsets.get(mapping.tileset_index)
            if ts is None or mapping.tile_graphic_index >= ts.num_tiles:
                continue
            block = ts.pixels[mapping.tile_graphic_index * TILE:
                              (mapping.tile_graphic_index + 1) * TILE, :]
            out[row] = ts.palette[block][:, :, :3].reshape(-1, 3).mean(axis=0)
        return out

    # ------------------------------------------------------------------
    # Lavafelder / lava fields

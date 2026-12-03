"""Erzeugte Karten uebernehmen: neue Karte, Lavafelder, Startpunkte, Vulkane.

Aus `window_terrain.py` herausgeloest.

Generated maps: new map, lava fields, spawn points, volcanoes.
"""
from __future__ import annotations
from .common import *
from PySide6.QtWidgets import QGraphicsEllipseItem


class _NeueKarteMixin:
    """Erzeugte Karten uebernehmen: neue Karte, Lavafelder, Startpunkte, Vulkane."""

    def new_generated_map(self):
        """Panel "Neue Karte" in der Seitenleiste oeffnen.

        Kein Dialog: die erzeugte Karte landet direkt in der grossen Ansicht,
        damit man sie in voller Groesse beurteilen kann. Das Panel gibt es nur
        so lange, wie man es braucht.

        Open the "new map" panel in the sidebar. No dialog: the generated map
        goes straight into the main view so it can be judged at full size.
        """
        if self.map is None:
            return
        if getattr(self, "newmap_panel", None) is not None:
            self._modus_setzen("map")
            return
        from .panels.newmap_panel import NewMapPanel
        panel = NewMapPanel(self)
        self.newmap_panel = panel
        self._sidebar_tabs.addTab(panel, tr("window.tab_newmap"), "karte")
        self._modus_setzen("map")          # zeigt das Karten-Panel links
        panel.start()

    def close_newmap_panel(self, keep: bool):
        """Panel schliessen -- Karte behalten oder alten Zustand zuruecksetzen."""
        panel = getattr(self, "newmap_panel", None)
        if panel is None:
            return
        if not keep:
            panel.restore_backup()
            self.statusBar().showMessage(tr("newmap.status_discarded"))
        index = self._sidebar_tabs.indexOf(panel)
        self.newmap_panel = None
        if index >= 0:
            self._sidebar_tabs.removeTab(index)
        # Ohne Eltern bliebe das Panel als verwaistes Widget liegen; PySide
        # stuerzte dann beim Beenden ab (nach einer gelernten Karte).
        # Without a parent the panel lingered as an orphan widget and PySide
        # crashed on exit (after a learned map).
        panel.deleteLater()
        if self._modus == "map":
            self._sidebar_tabs.setCurrentWidget(self.terrain_panel)
        self._refresh_overview()

    # ------------------------------------------------------------------
    # Grobe Karte (editor#19): Skizze des gelernten Generators als Ebene in der
    # grossen Ansicht, solange die fertige Karte im Hintergrund entsteht. Die
    # Karte selbst (self.map), Startpunkte, Lavafelder und der Rueckgaengig-
    # Verlauf bleiben dabei unberuehrt; die Ebene verdeckt nur die alte Karte.
    # Rough map (editor#19): the learned generator's sketch as a layer in the
    # main view while the finished map is computed in the background. The map
    # itself, spawns, lava fields and the undo history stay untouched.

    def grobe_karte_zeigen(self, bild, breite: int, hoehe: int):
        """Grobe Karte zeigen (ersetzt eine aeltere). `bild`: RGB (hoehe/2,
        breite/2, 3) aus maplib.skizzenbild; `breite`, `hoehe` in Kacheln.
        Hat die neue Karte eine andere Groesse als die gezeigte, wird die
        Ansicht eingepasst, sonst bleibt sie, wie sie ist.

        Show the rough map (replacing an older one); the view is only refitted
        when the size differs from what is shown."""
        import numpy as np
        from PySide6.QtWidgets import QGraphicsPixmapItem
        bild = np.ascontiguousarray(bild, dtype=np.uint8)
        h, w = bild.shape[:2]
        pix = QPixmap.fromImage(QImage(bild.data, w, h, w * 3, QImage.Format_RGB888).copy())
        rect = QRectF(0, 0, breite * SCENE_TILE, hoehe * SCENE_TILE)
        alt = self.scene.sceneRect()
        self.grobe_karte_weg(ansicht=False)
        item = QGraphicsPixmapItem(pix)
        # Eine Skizzenzelle = 2 x 2 Kacheln; ohne Glaettung, damit Waende scharf bleiben.
        # One sketch cell = 2 x 2 tiles; no smoothing so walls stay crisp.
        item.setScale(rect.width() / max(1, w))
        item.setTransformationMode(Qt.FastTransformation)
        item.setZValue(-0.5)                 # ueber der Karte, unter allem anderen
        self.scene.addItem(item)
        # Was zur alten Karte gehoert, ausblenden (Karte, Startpunkte, Vulkane, Lava).
        # Hide what belongs to the old map.
        versteckt = []
        alte = [getattr(self, "_map_item", None)]
        for name in ("_spawn_items", "_volcano_items", "_lava_field_items"):
            alte += list(getattr(self, name, None) or [])
        for alt_item in alte:
            try:
                if alt_item is not None and alt_item.isVisible():
                    alt_item.setVisible(False)
                    versteckt.append(alt_item)
            except RuntimeError:
                pass
        self._grobe_karte = {"item": item, "versteckt": versteckt, "rect": alt,
                             "groesse": (breite, hoehe)}
        if rect != alt:
            self.scene.setSceneRect(rect)
            self.view.zoom_fit()

    def grobe_karte_aktiv(self) -> bool:
        """Wird gerade eine grobe Karte statt der Karte gezeigt?"""
        return getattr(self, "_grobe_karte", None) is not None

    def grobe_karte_weg(self, ansicht: bool = True):
        """Grobe Karte entfernen und die verdeckte Karte wieder zeigen
        (Abbruch, neue Rechnung). `ansicht`: Szenengroesse und Ausschnitt
        der Karte wiederherstellen, falls die grobe Karte sie geaendert hatte.

        Remove the rough map and show the hidden map again."""
        gk = getattr(self, "_grobe_karte", None)
        self._grobe_karte = None
        if gk is None:
            return
        for item in [gk["item"]] + gk["versteckt"]:
            try:
                if item is gk["item"]:
                    if item.scene() is self.scene:
                        self.scene.removeItem(item)
                else:
                    item.setVisible(True)
            except RuntimeError:
                pass               # schon mit der Szene geloescht / already gone
        if ansicht and self.scene.sceneRect() != gk["rect"]:
            self.scene.setSceneRect(gk["rect"])
            self.view.zoom_fit()

    def apply_generated_map(self, generated, params):
        """Erzeugtes Gelaende als aktuelle Karte setzen. Lag eine grobe Karte
        derselben Groesse davor, bleibt der Ausschnitt der Ansicht erhalten
        (man hat sie vielleicht schon angesehen).

        Take the generated terrain as the current map. If a rough map of the
        same size was shown, the view keeps its zoom and position."""
        import mapgen
        gk = getattr(self, "_grobe_karte", None)
        ansicht = None
        if gk is not None and gk["groesse"] == (params.width, params.height):
            ansicht = (self.view.transform(),
                       self.view.mapToScene(self.view.viewport().rect().center()))
        self.grobe_karte_weg(ansicht=False)
        mapgen.apply_to_map(self.map, generated)
        self.map_name = self._custom_map_name()
        self.mapgen_params = {
            "seed": params.seed, "width": params.width, "height": params.height,
            "mix": params.mix, "roughness": params.roughness,
            "symmetry": params.symmetry, "spawns": params.spawns,
        }
        self.spawn_points = [list(p) for p in generated.spawns]
        self.volcano_points = [list(p) for p in generated.volcanoes]
        self._collect_lava_fields(generated)
        self._rebuild_scene_from_map(einpassen=ansicht is None)
        if ansicht is not None:
            self.view.setTransform(ansicht[0])
            self.view.centerOn(ansicht[1])
        self.map_edited = True
        self._refresh_overview()
        self.statusBar().showMessage(tr(
            "newmap.status_created", seed=params.seed,
            w=params.width, h=params.height, n=len(generated.spawns)))

    def _collect_lava_fields(self, generated):
        """Lavafelder aus den erzeugten Zonen uebernehmen.

        Bewusst OHNE Trigger: die Karte legt nur fest, WO Lava fliessen kann
        (SetLavaPossible im InitProc). WANN ein Vulkan ausbricht, entscheidet
        die Mission mit eigenen Triggern.

        Take the lava fields from the generated zones -- deliberately WITHOUT
        a trigger: the map only defines WHERE lava can flow; WHEN a volcano
        erupts is up to the mission's own triggers.
        """
        tiles: set[tuple[int, int]] = set()
        for zone in generated.lava_zones:
            tiles.update((int(x), int(y)) for x, y in zone)
        self.lava_fields = [list(t) for t in sorted(tiles)]

    def _rebuild_scene_from_map(self, einpassen: bool = True):
        """Szene nach einem Kartenwechsel neu aufbauen (Objekte bleiben).
        `einpassen`: danach die ganze Karte zeigen. Rebuild the scene."""
        # scene.clear() loescht auch eine grobe Karte. Also drops a rough map.
        self._grobe_karte = None
        self.scene.clear()
        self._tile_pixmaps = {}
        self._tilesets_cache = None
        self._terrain_overlay_item = None
        self._terrain_preview_item = None
        self._tile_index_grid = None
        self._cell_cache = None
        self._karte_anzeigen()
        self._placement_preview_items = []
        self._planned_items = []
        self._lava_paint_items = []
        for obj in self.objects:
            self._draw(obj)
        self._draw_spawn_points()
        self._draw_volcano_points()
        self._draw_lava_fields()
        if hasattr(self, "terrain_panel"):
            self.terrain_panel.load()
        if self._terrain_active:
            self._refresh_terrain_overlay()
        if einpassen:
            self.view.zoom_fit()

    def _draw_spawn_points(self):
        """Startpunkte als Ringe auf der Karte markieren."""
        self._spawn_items = []
        for i, (x, y) in enumerate(getattr(self, "spawn_points", []), start=1):
            r = 3 * SCENE_TILE
            ring = QGraphicsEllipseItem(x * SCENE_TILE - r, y * SCENE_TILE - r, 2 * r, 2 * r)
            ring.setPen(QPen(QColor(255, 255, 255), 3))
            ring.setZValue(1150)
            self.scene.addItem(ring)
            label = QGraphicsSimpleTextItem(f"S{i}")
            label.setBrush(QBrush(QColor(255, 255, 255)))
            label.setPos(x * SCENE_TILE + 4, y * SCENE_TILE - r)
            label.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
            label.setZValue(1151)
            self.scene.addItem(label)
            self._spawn_items += [ring, label]

    def edit_lava_fields(self):
        """Malmodus fuer die Lavafelder der Karte starten.

        Die Felder gehoeren zur Karte, nicht zu einem Trigger: sie legen fest,
        WO Lava ueberhaupt fliessen kann (SetLavaPossible im InitProc).

        Start the paint mode for the map's lava fields. They belong to the
        map, not to a trigger: they define WHERE lava can flow at all."""
        if self.map is None:
            return
        self._clear_lava_field_items()
        self._begin_lava_paint({"kind": "lava_paint", "target": "mission"})

    def _draw_lava_fields(self):
        """Lavafelder auf der Karte zeigen (ausserhalb des Malmodus)."""
        self._clear_lava_field_items()
        items = []
        for x, y in getattr(self, "lava_fields", []):
            rect = QGraphicsRectItem(x * SCENE_TILE, y * SCENE_TILE,
                                     SCENE_TILE, SCENE_TILE)
            rect.setPen(QPen(Qt.NoPen))
            rect.setBrush(QBrush(QColor(255, 90, 30, 90)))
            rect.setZValue(880)
            self.scene.addItem(rect)
            items.append(rect)
        self._lava_field_items = items

    def _clear_lava_field_items(self):
        for item in self._lava_field_items:
            try:
                self.scene.removeItem(item)
            except RuntimeError:
                pass
        self._lava_field_items = []

    def _draw_volcano_points(self):
        """Vulkane markieren -- der Krater selbst steckt schon im Gelaende."""
        self._volcano_items = []
        for i, (x, y) in enumerate(getattr(self, "volcano_points", []), start=1):
            r = 4 * SCENE_TILE
            ring = QGraphicsEllipseItem(x * SCENE_TILE - r, y * SCENE_TILE - r, 2 * r, 2 * r)
            ring.setPen(QPen(QColor(255, 140, 40), 3))
            ring.setZValue(1150)
            self.scene.addItem(ring)
            label = QGraphicsSimpleTextItem(f"V{i}")
            label.setBrush(QBrush(QColor(255, 170, 80)))
            label.setPos(x * SCENE_TILE + 4, y * SCENE_TILE - r)
            label.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
            label.setZValue(1151)
            self.scene.addItem(label)
            self._volcano_items += [ring, label]

    def terrain_map_bytes(self) -> bytes | None:
        """Bearbeitete Karte als Bytes (None, wenn unveraendert).

        The edited map as bytes (None when unchanged)."""
        if not getattr(self, "map_edited", False) or self.map is None:
            return None
        return self.map.to_bytes()

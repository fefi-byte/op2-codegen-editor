"""Erzeugte Karten uebernehmen: neue Karte, Lavafelder, Startpunkte, Vulkane.

Aus `window_terrain.py` herausgeloest.

Generated maps: new map, lava fields, spawn points, volcanoes.
"""
from __future__ import annotations
from .common import *
from PySide6.QtWidgets import QGraphicsEllipseItem


class _NewMapMixin:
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
            self._mode_set("map")
            return
        from .panels.newmap_panel import NewMapPanel
        panel = NewMapPanel(self)
        self.newmap_panel = panel
        self._sidebar_tabs.addTab(panel, tr("window.tab_newmap"), "karte")
        self._mode_set("map")          # zeigt das Karten-Panel links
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
        if self._mode == "map":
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

    def coarse_map_show(self, img_, width_: int, height_: int):
        """Grobe Karte zeigen (ersetzt eine aeltere). `bild`: RGB (hoehe/2,
        breite/2, 3) aus maplib.skizzenbild; `breite`, `hoehe` in Kacheln.
        Hat die neue Karte eine andere Groesse als die gezeigte, wird die
        Ansicht eingepasst, sonst bleibt sie, wie sie ist.

        Show the rough map (replacing an older one); the view is only refitted
        when the size differs from what is shown."""
        import numpy as np
        from PySide6.QtWidgets import QGraphicsPixmapItem
        img_ = np.ascontiguousarray(img_, dtype=np.uint8)
        h, w = img_.shape[:2]
        pix = QPixmap.fromImage(QImage(img_.data, w, h, w * 3, QImage.Format_RGB888).copy())
        rect = QRectF(0, 0, width_ * SCENE_TILE, height_ * SCENE_TILE)
        old_value = self.scene.sceneRect()
        self.coarse_map_path(view=False)
        item = QGraphicsPixmapItem(pix)
        # Eine Skizzenzelle = 2 x 2 Kacheln; ohne Glaettung, damit Waende scharf bleiben.
        # One sketch cell = 2 x 2 tiles; no smoothing so walls stay crisp.
        item.setScale(rect.width() / max(1, w))
        item.setTransformationMode(Qt.FastTransformation)
        item.setZValue(-0.5)                 # ueber der Karte, unter allem anderen
        self.scene.addItem(item)
        # Was zur alten Karte gehoert, ausblenden (Karte, Startpunkte, Vulkane, Lava).
        # Hide what belongs to the old map.
        hidden = []
        previous = [getattr(self, "_map_item", None)]
        for name in ("_spawn_items", "_volcano_items", "_lava_field_items"):
            previous += list(getattr(self, name, None) or [])
        for old_item in previous:
            try:
                if old_item is not None and old_item.isVisible():
                    old_item.setVisible(False)
                    hidden.append(old_item)
            except RuntimeError:
                pass
        self._coarse_map = {"item": item, "versteckt": hidden, "rect": old_value,
                             "groesse": (width_, height_)}
        if rect != old_value:
            self.scene.setSceneRect(rect)
            self.view.zoom_fit()

    def coarse_map_active(self) -> bool:
        """Wird gerade eine grobe Karte statt der Karte gezeigt?"""
        return getattr(self, "_coarse_map", None) is not None

    def coarse_map_path(self, view: bool = True):
        """Grobe Karte entfernen und die verdeckte Karte wieder zeigen
        (Abbruch, neue Rechnung). `ansicht`: Szenengroesse und Ausschnitt
        der Karte wiederherstellen, falls die grobe Karte sie geaendert hatte.

        Remove the rough map and show the hidden map again."""
        gk = getattr(self, "_coarse_map", None)
        self._coarse_map = None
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
        if view and self.scene.sceneRect() != gk["rect"]:
            self.scene.setSceneRect(gk["rect"])
            self.view.zoom_fit()

    def apply_generated_map(self, generated, params):
        """Erzeugtes Gelaende als aktuelle Karte setzen. Lag eine grobe Karte
        derselben Groesse davor, bleibt der Ausschnitt der Ansicht erhalten
        (man hat sie vielleicht schon angesehen).

        Take the generated terrain as the current map. If a rough map of the
        same size was shown, the view keeps its zoom and position."""
        import mapgen
        gk = getattr(self, "_coarse_map", None)
        view = None
        if gk is not None and gk["groesse"] == (params.width, params.height):
            view = (self.view.transform(),
                       self.view.mapToScene(self.view.viewport().rect().center()))
        self.coarse_map_path(view=False)
        mapgen.apply_to_map(self.map, generated)
        self.map_name = self._custom_map_name()
        self._map_file = None            # noch nirgends gespeichert (editor#32)
        self._map_name_pinned = False
        self.mapgen_params = {
            "seed": params.seed, "width": params.width, "height": params.height,
            "mix": params.mix, "roughness": params.roughness,
            "symmetry": params.symmetry, "spawns": params.spawns,
        }
        self.spawn_points = [list(p) for p in generated.spawns]
        self.volcano_points = [list(p) for p in generated.volcanoes]
        self._collect_lava_fields(generated, getattr(params, "volcano_lava_fields", False))
        self._rebuild_scene_from_map(fit=view is None)
        if view is not None:
            self.view.setTransform(view[0])
            self.view.centerOn(view[1])
        self.map_edited = True
        self._refresh_overview()
        self.statusBar().showMessage(tr(
            "newmap.status_created", seed=params.seed,
            w=params.width, h=params.height, n=len(generated.spawns)))

    def _collect_lava_fields(self, generated, take: bool = False):
        """Lavafelder aus den erzeugten Zonen uebernehmen -- nur mit `take`
        (Schalter 'Lava-Zone um Vulkane anlegen', Standard aus, editor#50).
        Sonst bekommt die neue Karte keine Lavafelder; der Nutzer setzt sie
        selbst (Menue 'Lavafelder bearbeiten...'). Die Vulkane bleiben.

        Bewusst OHNE Trigger: die Karte legt nur fest, WO Lava fliessen kann
        (SetLavaPossible im InitProc). WANN ein Vulkan ausbricht, entscheidet
        die Mission mit eigenen Triggern.

        Take the lava fields from the generated zones -- deliberately WITHOUT
        a trigger: the map only defines WHERE lava can flow; WHEN a volcano
        erupts is up to the mission's own triggers. Only with `take` (off by
        default, editor#50); otherwise the new map gets no lava fields.
        """
        tiles: set[tuple[int, int]] = set()
        for zone in (generated.lava_zones if take else []):
            tiles.update((int(x), int(y)) for x, y in zone)
        self.lava_fields = [list(t) for t in sorted(tiles)]

    def _rebuild_scene_from_map(self, fit: bool = True):
        """Szene nach einem Kartenwechsel neu aufbauen (Objekte bleiben).
        `einpassen`: danach die ganze Karte zeigen. Rebuild the scene."""
        # scene.clear() loescht auch eine grobe Karte. Also drops a rough map.
        self._coarse_map = None
        self.scene.clear()
        self._tile_pixmaps = {}
        self._tilesets_cache = None
        self._terrain_overlay_item = None
        self._terrain_preview_item = None
        self._tile_index_grid = None
        self._cell_cache = None
        self._map_show()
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
        if fit:
            self.view.zoom_fit()

    def _draw_spawn_points(self):
        """Startpunkte als Ringe auf der Karte markieren. Ist ein Startpunkt
        Spielern zugewiesen (editor#60), traegt er deren Farbe und Namen
        ("S1 → Spieler 0"); zugewiesene Punkte ohne Startpunkt der Karte
        bekommen einen eigenen Ring.

        Mark start points as rings; assigned ones carry the player's colour
        and name, assigned points without a map start get their own ring."""
        for old in getattr(self, "_spawn_items", None) or []:
            try:
                if old.scene() is self.scene:
                    self.scene.removeItem(old)
            except RuntimeError:
                pass                       # mit der Szene geloescht / already gone
        self._spawn_items = []
        owners: dict = {}
        for i, p in enumerate(getattr(self, "players", []) or []):
            sx, sy = getattr(p, "start_x", -1), getattr(p, "start_y", -1)
            if sx is not None and sy is not None and sx >= 0 and sy >= 0:
                owners.setdefault((int(sx), int(sy)), []).append(i)
        r = 3 * SCENE_TILE
        points = [(f"S{n}", int(p[0]), int(p[1]))
                  for n, p in enumerate(getattr(self, "spawn_points", []), start=1)]
        known = {(x, y) for _n, x, y in points}
        points += [("", x, y) for (x, y) in owners if (x, y) not in known]
        for name, x, y in points:
            who = owners.get((x, y), [])
            color = PLAYER_COLORS[who[0] % len(PLAYER_COLORS)] if who else QColor(255, 255, 255)
            ring = QGraphicsEllipseItem(x * SCENE_TILE - r, y * SCENE_TILE - r, 2 * r, 2 * r)
            ring.setPen(QPen(color, 3))
            ring.setZValue(1150)
            self.scene.addItem(ring)
            text = name
            if who:
                players = ", ".join(tr("players.map_player", i=i) for i in who)
                text = f"{name} → {players}" if name else players
            label = QGraphicsSimpleTextItem(text)
            label.setBrush(QBrush(color))
            label.setPos(x * SCENE_TILE + 4, y * SCENE_TILE - r)
            label.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
            label.setZValue(1151)
            if who:
                ring.setToolTip(text)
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

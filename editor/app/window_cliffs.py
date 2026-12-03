"""Klippenpinsel im Editor: Punkte setzen, Anker, Live-Vorschau, Setzen.

Aus `window_terrain.py` herausgeloest.

Cliff brush: points, anchors, live preview, set.
"""
from __future__ import annotations
import numpy as np
from .common import *
from PySide6.QtWidgets import QGraphicsLineItem, QGraphicsEllipseItem
from tileset import TILE
from . import maplib
from .paint_layers import B_CLIFF, CLIFFS_REPLACEMENT
from .window_terrain import (  # noqa: F401
    CLIFFS_LIVE_OPACITY,
    CLIFFS_LIVE_DELAY,
    TerrainEdit,
)


class _CliffsMixin:
    """Klippenpinsel im Editor: Punkte setzen, Anker, Live-Vorschau, Setzen."""

    def _cliff_point(self, tx: int, ty: int):
        """Einen Stuetzpunkt der Klippenlinie setzen.

        Beim Klippenpinsel wird nicht gemalt, sondern die Kante gezeichnet:
        jeder Klick setzt einen Punkt, der Knopf "Setzen" legt die Bloecke.
        Waehrend des Ziehens darf nur der erste Aufruf zaehlen -- sonst
        entstuenden bei jeder Mausbewegung neue Punkte.

        A cliff brush click sets a point of the edge instead of painting. Only
        the first call of a drag counts, otherwise every mouse move would add
        another point.
        """
        if not self._click_new:
            return
        self._click_new = False
        if not (0 <= tx < self.map.width and 0 <= ty < self.map.height):
            return
        points = self._cliffs_points
        if points is None:
            points = self._cliffs_points = []
        # Auf ein offenes Klippenende einrasten. Damit muss man beim
        # Weiterzeichnen nicht kachelgenau treffen -- und die Fortsetzung
        # setzt garantiert am richtigen Block an.
        #
        # Fuer JEDEN Punkt, nicht nur den ersten: eine Linie kann genauso gut auf
        # eine vorhandene Klippe zulaufen wie von einer wegfuehren, und dann muss
        # ihr Ende einrasten. Schon gesetzte Punkte sind ausgenommen, sonst
        # zoege es einen kurzen zweiten Klick auf den ersten zurueck.
        # For EVERY point, not only the first: a line can run into an existing
        # cliff as well as away from one, and then its end has to snap. Points
        # already placed are excluded, otherwise a short second click would be
        # pulled back onto the first.
        layers = self._paint_layers()
        if layers is not None:
            anchor = layers.cliffs_anchor(tx, ty, except_=points)
            if anchor is not None:
                tx, ty = anchor
                self.statusBar().showMessage(tr("terrain.klippe_eingerastet"))
        # Ab dem zweiten Punkt auf eine erlaubte Baurichtung rasten. Gemessen
        # kommen in den Originalkarten nur Neigungen bis vier Spalten je Zeile
        # vor, ueber die Haelfte der Kantenschritte ist senkrecht -- eine frei
        # gezogene Schraege gibt es dort nicht. Gerastet wird mit OP2MappingLib
        # (`snap_cliff_point`: waagrecht, senkrecht, 45 Grad, 2:1, 3:1, 4:1).
        # From the second point on, snap to a permitted build direction: the
        # originals only use slopes up to four columns per row.
        if points:
            ax, ay = points[-1]
            if (tx, ty) != (ax, ay):
                tx, ty = maplib.module().snap_cliff_point(ax, ay, tx, ty)
                tx = max(0, min(self.map.width - 1, tx))
                ty = max(0, min(self.map.height - 1, ty))
        # Auf denselben Punkt noch einmal zu klicken schliesst die Figur.
        # Clicking the same point again closes the figure.
        points.append((int(tx), int(ty)))
        self._cliffs_preview()
        self.terrain_panel.cliffs_points_changed(len(points))

    def cliffs_anchor_refresh(self):
        """Die Ankerringe neu zeichnen -- nach jeder Kartenaenderung.

        Sie kommen aus den Zelltypen der Karte, also stimmen sie nach einem
        Rueckgaengig von selbst wieder; sie muessen nur neu gezeichnet werden.
        Redraw the anchor rings after any map change: they come from the map's
        cell types, so an undo fixes them by itself -- they only need redrawing.
        """
        if self._terrain_active and hasattr(self, "terrain_panel"):
            self._cliffs_preview()

    def _cliffs_discard(self):
        """Gesetzte Stuetzpunkte wegwerfen, ohne etwas zu zeichnen."""
        self._cliffs_points = []
        self._cliffs_preview()
        self.terrain_panel.cliffs_points_changed(0)
        self.statusBar().showMessage(tr("terrain.klippe_verworfen"))

    def _cliff_set(self):
        """Aus den Stuetzpunkten eine Klippe machen."""
        layers = self._paint_layers()
        if layers is None:
            return                  # Meldung kam von `_paint_layers`
        points = self._cliffs_points or []
        if len(points) < 2:
            self.statusBar().showMessage(tr("terrain.klippe_zu_kurz"))
            return
        side = self.terrain_panel.cliffs_side()
        change_list = layers.cliff_draw(
            points, side, self.terrain_panel.cliffs_height())
        self._cliffs_points = []
        self.terrain_panel.cliffs_points_changed(0)
        if not change_list:
            self._cliffs_preview()
            self.statusBar().showMessage(tr("terrain.klippe_leer"))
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
        # Die Vorschau ERST jetzt neu zeichnen, mit der fertig geschriebenen
        # Karte. Sie fragt `offene_enden`, und das wirft gemerkte Enden weg, an
        # denen keine Klippe steht -- lief sie vor dem Schreiben, verwarf sie
        # genau die Enden, die dieser Zug eben erst gemerkt hatte.
        # Redraw the preview only now, with the map fully written: it asks
        # `offene_enden`, which discards remembered ends with no cliff at them --
        # run before the write it discarded exactly the ends this stroke had just
        # remembered.
        if layers.last_cliff_replacement:
            back = self._replacement_edge_place(layers, change_list, back)
        self._cliffs_preview()
        if not back:
            return
        self._mark_map_edited()
        self._push_undo("terrain", TerrainEdit(back, tr("terrain.brush_klippe")))
        self._refresh_terrain_overlay()
        self.statusBar().showMessage(tr("terrain.klippe_gesetzt", n=len(back)))

    def _replacement_edge_place(self, layers, change_list, back):
        """Erdrand um eine Klippe auf Boden ohne eigene Klippenkacheln.

        Die Wand besteht dann aus mud-Kacheln, deren Raender Erde zeigen.
        Ohne Rand stiesse diese Erde hart an Fels oder Schnee; mit einem zwei
        Zellen breiten Erdstreifen rechnet der normale Malweg die Uebergaenge.
        Lay a two-cell mud rim around a cliff placed on ground without its
        own cliff tiles, so the regular painting path computes the transitions.
        """
        h, w = self.map.height, self.map.width
        cliff = np.zeros((h, w), dtype=bool)
        for x, y, _k, _z in change_list:
            cliff[y, x] = True
        edge_ = cliff.copy()
        for _ in range(2):
            p = np.pad(edge_, 1)
            edge_ = edge_ | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
        cell_list = [(int(x), int(y)) for y, x in zip(*np.nonzero(edge_ & ~cliff))]
        layers.stroke_begin()
        rect_ = layers.male(CLIFFS_REPLACEMENT, cell_list)
        if rect_ is not None:
            back = self._changes_write(layers.synth_region(rect_),
                                                back)
        return self._edge_follow_up(layers, back)

    def _cliffs_preview(self):
        """Die gesetzten Stuetzpunkte als Linie in der Szene zeigen."""
        for item in self._cliffs_items:
            if item.scene() is self.scene:
                self.scene.removeItem(item)
        self._cliffs_items = []
        # Offene Enden als Anker zeigen, auch wenn gerade nichts gezeichnet
        # wird -- man muss sehen, wo man ansetzen kann.
        # Show open ends as anchors even when nothing is being drawn.
        layers = self._paint_layers()
        if layers is not None and self.terrain_panel.selected_brush() == B_CLIFF:
            for ax, ay in layers.open_ends():
                ring = QGraphicsEllipseItem((ax - 0.6) * SCENE_TILE,
                                            (ay - 0.6) * SCENE_TILE,
                                            2.2 * SCENE_TILE, 2.2 * SCENE_TILE)
                ring.setPen(QPen(QColor(120, 220, 255), 2))
                ring.setZValue(1000)
                self.scene.addItem(ring)
                self._cliffs_items.append(ring)
        points = self._cliffs_points or []
        if not points or self.terrain_panel.selected_brush() != B_CLIFF:
            self._cliffs_live_path()
            return
        if len(points) >= 2 and self._cliffs_live_target is None:
            self._cliffs_live_plan(None)
        color_ = QColor(255, 210, 90)
        for i, (x, y) in enumerate(points):
            mark = QGraphicsRectItem((x - 0.5) * SCENE_TILE,
                                      (y - 0.5) * SCENE_TILE,
                                      2 * SCENE_TILE, 2 * SCENE_TILE)
            mark.setPen(QPen(color_, 3))
            mark.setZValue(1002)
            self.scene.addItem(mark)
            self._cliffs_items.append(mark)
            if i:
                x0, y0 = points[i - 1]
                stroke = QGraphicsLineItem(
                    (x0 + 0.5) * SCENE_TILE, (y0 + 0.5) * SCENE_TILE,
                    (x + 0.5) * SCENE_TILE, (y + 0.5) * SCENE_TILE)
                stroke.setPen(QPen(color_, 4))
                stroke.setZValue(1001)
                self.scene.addItem(stroke)
                self._cliffs_items.append(stroke)

    def _cliffs_live_plan(self, target_, new_value: bool = False):
        """Die Wand fuer die Punkte plus `ziel` (den Zeiger) bald zeigen.

        `ziel` None heisst: nur die gesetzten Punkte. Gerechnet wird erst,
        wenn die Maus kurz stillsteht (`KLIPPEN_LIVE_VERZOEGERUNG`).
        Schedule the preview of the placed points plus `ziel` (the cursor).
        """
        # Derselbe Zielpunkt wie eben: nicht neu aufziehen. Sonst haelt ein
        # Strom von Hover-Ereignissen auf derselben Kachel den Zeitgeber
        # endlos zurueck, und die Vorschau kommt nie.
        # Same target as before: don't restart, or a stream of hover events on
        # one tile keeps the timer from ever firing.
        if (not new_value and target_ == self._cliffs_live_target
                and (self._cliffs_live_timer.isActive()
                     or self._cliffs_live_key is not None)):
            return
        self._cliffs_live_target = target_
        self._cliffs_live_timer.start()

    def _cliffs_live_compute(self):
        """Die Wand ausrechnen und als Bild ueber die Karte legen.

        Geschrieben wird nichts: `klippe_berechnen` arbeitet auf einer Kopie
        des Kachelgitters. Die Kacheln kommen als ein einziges Pixmap ueber
        die Karte, unter die Punktmarken.
        Compute the wall on a copy and lay it over the map as one pixmap.
        """
        layers = self._paint_layers()
        points = list(self._cliffs_points or [])
        if (layers is None or self.map is None
                or not self._terrain_active
                or self.terrain_panel.selected_brush() != B_CLIFF):
            self._cliffs_live_path()
            return
        target_ = self._cliffs_live_target
        if target_ is not None and (not points or tuple(target_) != tuple(points[-1])):
            points.append((int(target_[0]), int(target_[1])))
        side = self.terrain_panel.cliffs_side()
        height_ = self.terrain_panel.cliffs_height()
        key_ = (tuple(points), side, height_)
        if key_ == self._cliffs_live_key:
            return
        self._cliffs_live_image_path()
        self._cliffs_live_key = key_
        if len(points) < 2:
            return
        try:
            change_list, _, _ = layers.cliff_compute(points, side, height_)
        except Exception as e:          # Vorschau darf den Editor nie stoeren
            print("Klippenvorschau:", e)
            return
        if height_ is None:
            self.terrain_panel.cliffs_height_measured(
                getattr(layers, "last_wall_height", None))
        if not change_list:
            return
        xs = [a[0] for a in change_list]
        ys = [a[1] for a in change_list]
        x0, y0 = min(xs), min(ys)
        img_ = QPixmap((max(xs) - x0 + 1) * TILE, (max(ys) - y0 + 1) * TILE)
        img_.fill(Qt.transparent)
        painter = QPainter(img_)
        for x, y, tile, _zt in change_list:
            kp = self._tile_pixmap(tile)
            if kp is not None:
                painter.drawPixmap((x - x0) * TILE, (y - y0) * TILE, kp)
        painter.end()
        item = self.scene.addPixmap(img_)
        item.setPos(x0 * SCENE_TILE, y0 * SCENE_TILE)
        if SCENE_TILE != TILE:
            item.setScale(SCENE_TILE / TILE)
        item.setOpacity(CLIFFS_LIVE_OPACITY)
        item.setZValue(999)             # ueber der Karte, unter den Marken
        self._cliffs_live_items.append(item)

    def _cliffs_live_path(self):
        """Die Live-Vorschau entfernen und vergessen."""
        timer = self._cliffs_live_timer
        if timer is not None:
            timer.stop()
        self._cliffs_live_image_path()
        self._cliffs_live_key = None
        self._cliffs_live_target = None

    def _cliffs_live_image_path(self):
        for item in self._cliffs_live_items:
            if item.scene() is self.scene:
                self.scene.removeItem(item)
        self._cliffs_live_items = []

    def _cliffs_target_ring(self, tx: int, ty: int):
        """Ein Ring unter dem Zeiger: dorthin wuerde der Klick einrasten.

        Die offenen Enden tragen ihren eigenen, dauerhaften Ring. Fuer die
        Wandmitte geht das nicht -- ein Ring je Wandstueck waeren auf `cm04`
        1017 statt 51 und auf `cm02` 804 statt 34, Faktor 16 bis 24. Also einer,
        der mitgeht, und nur dort, wo wirklich eingerastet wird.

        One ring under the cursor showing where the click would snap. Open ends
        carry their own permanent ring; for the middle of a wall that does not
        scale -- one ring per wall segment would be 1017 instead of 51 on `cm04`.
        So one that follows along, and only where snapping really happens.
        """
        layers = self._paint_layers()
        if layers is None or self.map is None:
            return
        if not (0 <= tx < self.map.width and 0 <= ty < self.map.height):
            return
        points = self._cliffs_points or []
        # Steht schon ein Punkt, zeigt eine Linie, wohin gebaut wuerde. Sie
        # rastet auf dieselbe Richtung wie der Klick -- so sieht man die
        # Baurichtung, bevor man sie setzt.
        # With a point already placed, a line shows where building would go; it
        # snaps to the same direction as the click would.
        if points:
            ax, ay = points[-1]
            if (tx, ty) != (ax, ay):
                bx, by = maplib.module().snap_cliff_point(ax, ay, tx, ty)
                bx = max(0, min(self.map.width - 1, bx))
                by = max(0, min(self.map.height - 1, by))
                anchor = layers.cliffs_anchor(bx, by, except_=points)
                self._cliffs_live_plan(anchor if anchor is not None
                                          else (bx, by))
                line = QGraphicsLineItem((ax + 0.5) * SCENE_TILE,
                                          (ay + 0.5) * SCENE_TILE,
                                          (bx + 0.5) * SCENE_TILE,
                                          (by + 0.5) * SCENE_TILE)
                line.setPen(QPen(QColor(120, 220, 255), 3, Qt.DashLine))
                line.setZValue(1000)
                self.scene.addItem(line)
                self._terrain_preview_item = line
                return
        target_ = layers.cliffs_anchor(tx, ty, except_=points)
        if target_ is None or target_ in layers.open_ends():
            return          # dort steht schon ein dauerhafter Ring
        ring = QGraphicsEllipseItem((target_[0] - 0.6) * SCENE_TILE,
                                    (target_[1] - 0.6) * SCENE_TILE,
                                    2.2 * SCENE_TILE, 2.2 * SCENE_TILE)
        ring.setPen(QPen(QColor(120, 220, 255), 2, Qt.DashLine))
        ring.setZValue(1000)
        self.scene.addItem(ring)
        self._terrain_preview_item = ring

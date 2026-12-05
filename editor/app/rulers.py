"""Kachelkoordinaten-Lineale am oberen und linken Rand der Kartenansicht
(editor#46).

Die Lineale sitzen in den Randstreifen der ``MapView`` (setViewportMargins),
nicht in der Szene: Kartenbild, Speichern und die Szenen-Koordinaten bleiben
unberuehrt. Beschriftet werden Editor-Kacheln, 0-basiert wie in der
Statusleiste, in Aktionen und bei Startplaetzen (Szene x // SCENE_TILE).

Tile coordinate rulers along the top and left edge of the map view
(editor#46). They live in the view's margins, not in the scene, so the map
image, saving and scene coordinates are untouched. Labels are editor tiles,
0-based as in the status bar, actions and start locations.
"""
from __future__ import annotations

import math

from .common import *

# Waehlbare Beschriftungsabstaende im Menue Ansicht (0 = automatisch je Zoom).
# Label spacings offered in the View menu (0 = automatic per zoom).
RULER_SPACINGS = (0, 4, 8, 16, 32, 64, 128)

# Abstand der kleinen Striche in Bildschirmpixeln (mindestens).
# Minimum screen distance between minor ticks.
MINOR_MIN_PX = 6


def label_step(tile_px: float, label_px: float, wanted: int = 0) -> int:
    """Kachelabstand der Beschriftungen.

    ``wanted`` > 0 ist der eingestellte Abstand; liegen die Zahlen bei diesem
    Zoom so dicht, dass sie sich ueberdecken, wird er verdoppelt, bis sie
    passen. ``wanted`` = 0 (automatisch): der kleinste Abstand aus 1, 2, 4,
    8 ... Kacheln, bei dem die Zahlen nicht ueberlappen.

    Tile spacing of the labels. ``wanted`` > 0 is the configured spacing,
    doubled while labels would overlap at this zoom; 0 = automatic, the
    smallest power-of-two spacing whose labels do not overlap."""
    step = max(1, int(wanted)) if wanted and wanted > 0 else 1
    if tile_px <= 0:
        return step
    while step * tile_px < label_px and step < 1 << 16:
        step *= 2
    return step


def minor_step(step: int, tile_px: float) -> int:
    """Kachelabstand der kleinen Striche: Teiler von ``step`` (Zweierpotenz-
    Teilung), aber mindestens MINOR_MIN_PX Bildschirmpixel auseinander.

    Tile spacing of the minor ticks: halves of ``step`` while they stay at
    least MINOR_MIN_PX screen pixels apart."""
    minor = step
    while minor % 2 == 0 and (minor // 2) * tile_px >= MINOR_MIN_PX:
        minor //= 2
    return minor


class MapRuler(QWidget):
    """Ein Lineal (waagrecht = x oben, senkrecht = y links).

    One ruler (horizontal = x on top, vertical = y on the left)."""

    BG = QColor(38, 40, 46)
    BG_OUTSIDE = QColor(24, 25, 29)
    FG = QColor(200, 204, 212)
    TICK = QColor(140, 145, 155)
    MARK = QColor(255, 196, 64, 170)

    def __init__(self, view, horizontal: bool):
        super().__init__(view)
        self.view = view
        self.horizontal = horizontal
        f = QFont(self.font())
        f.setPointSizeF(max(6.5, f.pointSizeF() * 0.8))
        self.setFont(f)
        # Zuletzt gezeichneter Zustand (fuer Tests). Last drawn state (tests).
        self.last_step = 0
        self.last_labels: list[int] = []

    # -- Geometrie / geometry ------------------------------------------------
    def thickness(self) -> int:
        fm = self.fontMetrics()
        if self.horizontal:
            return fm.height() + 8
        return fm.horizontalAdvance("0000") + 10

    def _map_tiles(self) -> int:
        r = self.view.sceneRect()
        size = r.width() if self.horizontal else r.height()
        return max(0, int(round(size / SCENE_TILE)))

    def _to_px(self, tile: float) -> float:
        """Kachelkante -> Pixel im Lineal (= Pixel im Viewport).

        Tile edge -> pixel in the ruler (= viewport pixel)."""
        s = tile * SCENE_TILE
        t = self.view.viewportTransform()
        if self.horizontal:
            return t.map(QPointF(s, 0)).x()
        return t.map(QPointF(0, s)).y()

    def visible_tiles(self) -> tuple[float, float]:
        """Sichtbarer Bereich in Kacheln (Anfang, Ende), nicht begrenzt.

        Visible range in tiles (start, end), not clamped."""
        vp = self.view.viewport().rect()
        a = self.view.mapToScene(vp.topLeft())
        b = self.view.mapToScene(vp.bottomRight())
        if self.horizontal:
            return a.x() / SCENE_TILE, (b.x() + 1) / SCENE_TILE
        return a.y() / SCENE_TILE, (b.y() + 1) / SCENE_TILE

    def current_step(self) -> int:
        tile_px = self.view.tile_screen_px()
        fm = self.fontMetrics()
        n = self._map_tiles()
        if self.horizontal:
            need = fm.horizontalAdvance(str(max(0, n - 1))) + 8
        else:
            need = fm.height() + 4
        return label_step(tile_px, need, self.view.ruler_spacing)

    # -- Zeichnen / painting ---------------------------------------------------
    def paintEvent(self, event):
        p = QPainter(self)
        w, h = self.width(), self.height()
        length = w if self.horizontal else h
        depth = h if self.horizontal else w
        p.fillRect(self.rect(), self.BG_OUTSIDE)
        n = self._map_tiles()
        tile_px = self.view.tile_screen_px()
        if n <= 0 or tile_px <= 0:
            self.last_step, self.last_labels = 0, []
            p.end()
            return
        # Kartenbereich heller hinterlegen. Map area gets the lighter background.
        a = max(0.0, self._to_px(0))
        b = min(float(length), self._to_px(n))
        if b > a:
            if self.horizontal:
                p.fillRect(QRectF(a, 0, b - a, h), self.BG)
            else:
                p.fillRect(QRectF(0, a, w, b - a), self.BG)

        # Mausmarke: die Kachel unter dem Zeiger als Band.
        # Mouse marker: the tile under the pointer as a band.
        hover = self.view.hover_tile
        if hover is not None:
            t = hover[0] if self.horizontal else hover[1]
            if 0 <= t < n:
                m0, m1 = self._to_px(t), self._to_px(t + 1)
                if m1 - m0 < 3:
                    c = (m0 + m1) / 2
                    m0, m1 = c - 1.5, c + 1.5
                if self.horizontal:
                    p.fillRect(QRectF(m0, 0, m1 - m0, h), self.MARK)
                else:
                    p.fillRect(QRectF(0, m0, w, m1 - m0), self.MARK)

        step = self.current_step()
        minor = minor_step(step, tile_px)
        lo, hi = self.visible_tiles()
        first = max(0, int(math.floor(lo / minor)) * minor)
        last = min(n, int(math.ceil(hi)))
        p.setPen(QPen(self.TICK, 0))
        fm = self.fontMetrics()
        labels: list[int] = []
        lines = []
        t = first
        while t <= last:
            x = round(self._to_px(t)) + 0.5
            if t % step == 0:
                tick = depth
            elif (step % 2 == 0) and t % (step // 2) == 0:
                tick = depth * 0.45
            else:
                tick = depth * 0.25
            if self.horizontal:
                lines.append(QLineF(x, h, x, h - tick))
            else:
                lines.append(QLineF(w, x, w - tick, x))
            if t % step == 0 and t < n:
                labels.append(t)
            t += minor
        p.drawLines(lines)
        # Untere/rechte Kante zur Karte. Edge towards the map.
        if self.horizontal:
            p.drawLine(QLineF(0, h - 0.5, w, h - 0.5))
        else:
            p.drawLine(QLineF(w - 0.5, 0, w - 0.5, h))
        p.setPen(self.FG)
        asc = fm.ascent()
        for t in labels:
            x = self._to_px(t)
            text = str(t)
            if self.horizontal:
                p.drawText(QPointF(x + 3, 2 + asc), text)
            else:
                tw = fm.horizontalAdvance(text)
                p.drawText(QPointF(w - 4 - tw, x + 2 + asc), text)
        self.last_step, self.last_labels = step, labels
        p.end()


class RulerCorner(QWidget):
    """Eckfeld zwischen den Linealen. Corner square between the rulers."""

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), MapRuler.BG_OUTSIDE)
        p.end()

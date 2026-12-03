"""Zeitleiste der Zeit-Trigger, schwebend oben auf der Karte.

Zeigt alle Trigger mit Ausloeser "Zeit (Marks)" auf einer Achse. Gefuellte
Punkte: beim Missionsstart aktiv (absolute Zeit). Hohle Punkte: werden erst
von einem anderen Trigger gestartet -- ihre Zeit zaehlt ab diesem Moment,
die Position ist also nur ein Anhalt. Wiederholende Trigger zeigen ihre
weiteren Ausloesungen als feine Striche. Liegen Punkte dicht beieinander,
werden sie in Reihen gestapelt -- so fallen Haeufungen sofort auf.

Klick waehlt den Trigger, Doppelklick oeffnet ihn.

Timeline of time triggers, floating at the top of the map. Filled dots:
active at mission start (absolute time). Hollow dots: started by another
trigger, so their time counts from then. Repeating triggers show further
firings as faint ticks; close dots stack into rows.
"""
from __future__ import annotations

from PySide6.QtWidgets import QToolTip

from .common import *
from .style import TRIGGER_COLORS

SEC_PER_MARK = 25            # wie der Marks-Hinweis im Bedingungsformular
_EDGE = 14
_ROW = 11
_STANDARD = QColor(137, 180, 250)
_LATER = QColor(250, 179, 135)


def _time_text(marks: int) -> str:
    s = int(marks) * SEC_PER_MARK
    h, rest = divmod(s, 3600)
    m, _s = divmod(rest, 60)
    return f"{h}h {m:02d}min" if h else f"{m}min"


class Timeline(QWidget):
    chosen = Signal(int)
    opened = Signal(int)

    def __init__(self, parent, window):
        super().__init__(parent)
        self._w = window
        self._points: list[tuple[QPointF, int, str]] = []   # Position, Index, Tooltip
        self._end = 100
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setObjectName("zeitleiste")
        self.setStyleSheet("QWidget#zeitleiste { background: rgba(17,17,27,225);"
                           " border: 1px solid #313244; border-radius: 6px; }")
        self.setFixedHeight(58)

    # ------------------------------------------------------------------
    @staticmethod
    def _marks(t) -> int | None:
        try:
            return int(t.marks)
        except (TypeError, ValueError):
            return None        # Ausdruck (z.B. abhaengig vom Schwierigkeitsgrad)

    def entries(self):
        """[(index, trigger, marks)] aller Zeit-Trigger mit festem Wert."""
        out = []
        for i, t in enumerate(self._w.triggers):
            if t.condition != "time":
                continue
            m = self._marks(t)
            if m is not None:
                out.append((i, t, m))
        return out

    def reload_view(self):
        e = self.entries()
        self.setVisible(bool(e) and getattr(self, "_enabled", True))
        highest = max([m for _i, _t, m in e] or [100])
        # Etwas Luft rechts und eine runde Endmarke.
        raw = highest * 1.15
        step = 10 ** max(1, len(str(int(raw))) - 1)
        self._end = max(100, int((raw + step - 1) // step * step))
        self.update()

    def set_enabled(self, on_: bool):
        self._enabled = on_
        self.reload_view()

    def _x(self, marks: float) -> float:
        width_ = self.width() - 2 * _EDGE
        return _EDGE + width_ * min(1.0, marks / max(1, self._end))

    # ------------------------------------------------------------------
    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        axis_y = self.height() - 16
        p.setPen(QPen(QColor(88, 91, 112), 1))
        p.drawLine(QPointF(_EDGE, axis_y), QPointF(self.width() - _EDGE, axis_y))
        # Skala: 5 Abschnitte / scale
        f = p.font()
        f.setPointSizeF(7.5)
        p.setFont(f)
        for k in range(6):
            m = self._end * k / 5
            x = self._x(m)
            p.setPen(QPen(QColor(88, 91, 112), 1))
            p.drawLine(QPointF(x, axis_y), QPointF(x, axis_y + 3))
            p.setPen(QColor(127, 132, 156))
            text = f"M {int(m)}"
            p.drawText(QRectF(x - 30, axis_y + 3, 60, 12), Qt.AlignHCenter, text)

        # Punkte in Reihen stapeln, wenn sie sich ueberdecken.
        occupied: list[list[float]] = [[], [], []]
        self._points = []
        for i, t, m in sorted(self.entries(), key=lambda e: e[2]):
            x = self._x(m)
            row = 0
            while row < len(occupied) - 1 and any(abs(x - bx) < 9 for bx in occupied[row]):
                row += 1
            occupied[row].append(x)
            y = axis_y - 8 - row * _ROW
            color_ = QColor(TRIGGER_COLORS.get(getattr(t, "color", "") or "", "")) \
                if getattr(t, "color", "") else (_STANDARD if t.enabled_at_start else _LATER)
            # Wiederholungen als feine Striche / repeats as faint ticks
            if not t.one_shot and m > 0:
                p.setPen(QPen(QColor(color_.red(), color_.green(), color_.blue(), 110), 1))
                n = m * 2
                while n <= self._end:
                    xx = self._x(n)
                    p.drawLine(QPointF(xx, axis_y - 3), QPointF(xx, axis_y + 1))
                    n += m
            p.setPen(QPen(color_, 2))
            p.setBrush(QBrush(color_) if t.enabled_at_start else Qt.NoBrush)
            p.drawEllipse(QPointF(x, y), 4, 4)
            tip = f"{t.name}\nM {m}  (≈ {_time_text(m)})"
            if not t.enabled_at_start:
                tip += "\n" + tr("timeline.relative")
            if not t.one_shot:
                tip += "\n" + tr("timeline.repeats", m=m)
            self._points.append((QPointF(x, y), i, tip))
        if self._w.triggers and not self._points:
            p.setPen(QColor(127, 132, 156))
            p.drawText(self.rect(), Qt.AlignCenter, tr("timeline.empty"))
        p.end()

    def _hits(self, pos) -> list[tuple[QPointF, int, str]]:
        return [e for e in self._points
                if abs(e[0].x() - pos.x()) <= 6 and abs(e[0].y() - pos.y()) <= 6]

    def mouseMoveEvent(self, e):
        t = self._hits(e.position())
        if t:
            QToolTip.showText(e.globalPosition().toPoint(), "\n\n".join(x[2] for x in t), self)
            self.setCursor(Qt.PointingHandCursor)
        else:
            QToolTip.hideText()
            self.setCursor(Qt.ArrowCursor)

    def mousePressEvent(self, e):
        t = self._hits(e.position())
        if t:
            self.chosen.emit(t[0][1])

    def mouseDoubleClickEvent(self, e):
        t = self._hits(e.position())
        if t:
            self.opened.emit(t[0][1])

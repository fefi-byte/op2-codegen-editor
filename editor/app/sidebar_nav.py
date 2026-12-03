"""Seitenleisten-Navigation als Schalterraster statt einreihiger Tab-Leiste.

Sechs Bereiche passen in einer Reihe nicht mehr nebeneinander -- Qt schiebt
dann Pfeiltasten ein und blendet Tabs aus. Stattdessen: ein Raster aus
Umschaltknoepfen (voreingestellt drei je Reihe) ueber einem QStackedWidget.

Die Schnittstelle ist absichtlich die eines QTabWidget (addTab,
setCurrentIndex, currentIndex, count, tabText, currentChanged), damit der
restliche Code und die Tests unveraendert bleiben.

Die Bereiche sind in Gruppen geordnet ("Mission", "Karte"), jede mit
eigener Ueberschrift und eigenem Raster -- vorher standen alle sechs in zwei
Reihen ohne erkennbare Ordnung.

Sidebar navigation as a button grid instead of a single-row tab bar. Six
sections no longer fit side by side -- Qt would add scroll arrows and hide
tabs. Instead: a grid of toggle buttons (three per row by default) above a
QStackedWidget. The interface deliberately mirrors QTabWidget's.
"""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QButtonGroup, QGridLayout, QLabel, QPushButton, QStackedWidget, QVBoxLayout,
    QWidget,
)

from .style import apply_role


class SidebarNav(QWidget):
    currentChanged = Signal(int)

    def __init__(self, columns: int = 3, parent=None):
        super().__init__(parent)
        self._columns = columns
        self._buttons: list[QPushButton] = []
        self._group_from: list[str] = []          # je Knopf seine Gruppe
        self._groups: dict[str, QGridLayout] = {}
        self._title: dict[str, str] = {}

        self._head_widget = QWidget()
        self._head = QVBoxLayout(self._head_widget)
        self._head.setContentsMargins(0, 0, 0, 0)
        self._head.setSpacing(2)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._group.idClicked.connect(self.setCurrentIndex)

        self._stack = QStackedWidget()

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        lay.addWidget(self._head_widget)
        lay.addWidget(self._stack, 1)

    def buttons_show(self, on_: bool) -> None:
        """Die Umschaltknoepfe ein-/ausblenden (das neue Layout navigiert
        ueber die Missionsgliederung und den Moduswechsel oben)."""
        self._head_widget.setVisible(on_)

    def group_create(self, key_: str, title_: str) -> None:
        """Eine Gruppe mit Ueberschrift; Reihenfolge = Reihenfolge des Anlegens."""
        if key_ in self._groups:
            return
        label = QLabel(title_)
        label.setProperty("secondary", "true")
        apply_role(label, "navgruppe")
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(2)
        self._head.addWidget(label)
        self._head.addLayout(grid)
        self._groups[key_] = grid
        self._title[key_] = title_

    def _raster_new(self) -> None:
        for grid in self._groups.values():
            while grid.count():
                grid.takeAt(0)
        counter: dict[str, int] = {}
        for i, (btn, g) in enumerate(zip(self._buttons, self._group_from)):
            self._group.setId(btn, i)
            n = counter.get(g, 0)
            self._groups[g].addWidget(btn, n // self._columns, n % self._columns)
            counter[g] = n + 1

    # --- QTabWidget-kompatible Schnittstelle / QTabWidget-like interface ---

    def addTab(self, widget: QWidget, text: str, group_: str = "") -> int:
        if group_ not in self._groups:
            self.group_create(group_, "")
        index = self._stack.count()
        button = QPushButton(text)
        button.setCheckable(True)
        button.setChecked(index == 0)
        apply_role(button, "navtab")
        self._group.addButton(button, index)
        self._buttons.append(button)
        self._group_from.append(group_)
        self._stack.addWidget(widget)
        self._raster_new()
        return index

    def removeTab(self, index: int) -> None:
        """Bereich wieder entfernen (fuer Panels, die nur zeitweise da sind).

        Remove a section again (for panels that are only there temporarily)."""
        if not (0 <= index < self._stack.count()):
            return
        widget = self._stack.widget(index)
        self._stack.removeWidget(widget)
        widget.setParent(None)
        button = self._buttons.pop(index)
        self._group_from.pop(index)
        self._group.removeButton(button)
        button.setParent(None)
        button.deleteLater()
        self._raster_new()
        new_index = min(index, self._stack.count() - 1)
        if new_index >= 0:
            self._stack.setCurrentIndex(new_index)
            self._buttons[new_index].setChecked(True)
            self.currentChanged.emit(new_index)

    def indexOf(self, widget: QWidget) -> int:
        return self._stack.indexOf(widget)

    def setCurrentWidget(self, widget: QWidget) -> None:
        i = self.indexOf(widget)
        if i >= 0:
            self.setCurrentIndex(i)

    def setCurrentIndex(self, index: int) -> None:
        if not (0 <= index < self._stack.count()) or index == self._stack.currentIndex():
            # Auch ohne Wechsel den Knopf richtig setzen (Klick auf den
            # bereits aktiven Bereich).
            # Keep the button in sync even without a change (click on the
            # already active section).
            if 0 <= index < len(self._buttons):
                self._buttons[index].setChecked(True)
            return
        self._stack.setCurrentIndex(index)
        self._buttons[index].setChecked(True)
        self.currentChanged.emit(index)

    def currentIndex(self) -> int:
        return self._stack.currentIndex()

    def count(self) -> int:
        return self._stack.count()

    def tabText(self, index: int) -> str:
        return self._buttons[index].text() if 0 <= index < len(self._buttons) else ""

    def widget(self, index: int) -> QWidget | None:
        return self._stack.widget(index)

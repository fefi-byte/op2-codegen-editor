"""Sichtbarer Rueckgaengig-Verlauf: was zurueckgenommen wuerde, auf einen Blick.

Beim Malen war schwer zu sehen, was ein Strg+Z gerade zuruecknimmt. Das Dock
"Verlauf" listet die Schritte (der neueste oben), die wiederherstellbaren
grau darunter. Ein Klick springt dorthin: alles darueber wird
zurueckgenommen bzw. wiederhergestellt.

Visible undo history: lists the steps (newest on top), redoable ones greyed
below; clicking an entry undoes or redoes up to that point.
"""
from __future__ import annotations

from .common import *


class _HistoryMixin:
    def _build_history(self):
        dock = QDockWidget(tr("window.dock_verlauf"), self)
        dock.setObjectName("dock_verlauf")
        dock.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.history_list = QListWidget()
        self.history_list.itemClicked.connect(self._history_jump)
        dock.setWidget(self.history_list)
        self.history_dock = dock
        self.addDockWidget(Qt.RightDockWidgetArea, dock)
        # Als Reiter neben der Uebersicht -- kein zusaetzlicher Platz.
        self.tabifyDockWidget(self.overview_dock, dock)
        self.overview_dock.raise_()
        if self._view_menu is not None:
            act = dock.toggleViewAction()
            act.setText(tr("window.dock_verlauf"))
            self._view_menu.addAction(act)
        self._history_refresh()

    def _history_text(self, op: str, obj) -> str:
        if op == "terrain":
            was = getattr(obj, "was", "") or tr("window.verlauf_gelaende")
            return tr("window.verlauf_terrain", was=was, n=len(obj.changes))
        if op == "bereich":
            x, y, w, h = obj["neu"]
            return tr("window.verlauf_bereich", name=obj["name"], x=x, y=y, w=w, h=h)
        if op == "ressourcen":
            return tr("window.verlauf_ressourcen", n=len(obj["neu"]))
        if op == "place":
            return tr("window.verlauf_place", display=obj.display)
        return tr("window.verlauf_remove", display=obj.display)

    def _history_refresh(self):
        item_list = self.history_list
        if item_list is None:
            return
        item_list.clear()
        # Wiederherstellbares (grau) oben, dann die Rueckgaengig-Kette, der
        # neueste Schritt direkt unter dem Strich.
        for k, (op, obj) in enumerate(self._redo_stack or []):
            item = QListWidgetItem("↷ " + self._history_text(op, obj))
            item.setForeground(QBrush(QColor(108, 112, 134)))
            item.setData(Qt.UserRole, ("redo", len(self._redo_stack) - k))
            item_list.addItem(item)
        stack_ = list(self._undo_stack or [])
        for k, (op, obj) in enumerate(reversed(stack_)):
            item = QListWidgetItem(self._history_text(op, obj))
            if k == 0:
                f = item.font()
                f.setBold(True)
                item.setFont(f)
            item.setData(Qt.UserRole, ("undo", k))
            item_list.addItem(item)
        if not stack_ and not self._redo_stack:
            empty_ = QListWidgetItem(tr("window.verlauf_leer"))
            empty_.setForeground(QBrush(QColor(108, 112, 134)))
            item_list.addItem(empty_)

    def _history_jump(self, item):
        target_ = item.data(Qt.UserRole)
        if not target_:
            return
        kind_name, n = target_
        # "undo", k: die k neueren Schritte zuruecknehmen (der angeklickte
        # bleibt stehen). "redo", n: n Schritte wiederherstellen.
        for _ in range(n):
            if kind_name == "undo":
                self.undo()
            else:
                self.redo()

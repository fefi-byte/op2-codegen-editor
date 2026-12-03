"""Karten-Ansicht: Bedingungslisten, Aktionslisten und die Aktionskarte.

Aus `action_editor.py` herausgeloest; `action_editor` reicht die oeffentlichen
Klassen weiter.

Card view: condition lists, action lists and the action card.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QAbstractSpinBox

from ..common import *
from ..summary import action_kind_label, action_params_summary
from ..style import (ACTION_CATEGORY_COLOR, ACTION_SECTION_COLOR, CONDITION_SECTION_COLOR,
                     IF_LOOP_COLOR, SURFACE1, apply_role, tint_button_stylesheet, tint_stylesheet)
from .action_data import (
    _NoWheelFilter,
    loops_ref_name,
    loops_var,
    counter_var,
)
from .condition_dialog import ConditionEditDialog
from .action_form import ActionInlineForm


import copy as _copy

from PySide6.QtCore import QMimeData
from PySide6.QtGui import QDrag

# Zwischenablage fuer Aktionen -- im ganzen Fenster gueltig, also auch von
# einem Trigger in einen anderen. Immer Kopien, nie die Originale.
# Action clipboard, valid window-wide (also across triggers); always copies.
_STORAGE: dict = {"aktionen": []}
_MIME = "application/x-op2-aktion"
_DRAG: dict = {}          # laufender Zug: {"aktion", "liste"}


def storage_set(act_list) -> None:
    _STORAGE["aktionen"] = [_copy.deepcopy(a) for a in act_list]


def storage_fetch() -> list:
    return [_copy.deepcopy(a) for a in _STORAGE["aktionen"]]


def storage_count() -> int:
    return len(_STORAGE["aktionen"])


# Aktionen mit Unterlisten (einklappbare Bloecke) und ohne Formular.
# Actions with sub-lists (collapsible blocks) and without an inline form.
_BLOCKS = ("if", "byDifficulty")
_WITHOUT_FORM = ("if", "noop", "byDifficulty")


def _contains_list(act, item_list) -> bool:
    """Liegt `liste` (als Objekt) irgendwo in `aktion`? Verhindert, dass ein
    Wenn-Block in sich selbst gezogen wird."""
    for sub_ in [getattr(act, k, None) for k in SUB_ACTION_LISTS]:
        if sub_ is None:
            continue
        if sub_ is item_list:
            return True
        if any(_contains_list(k, item_list) for k in sub_):
            return True
    return False


class _Handle(QLabel):
    """Anfasser einer Aktionskarte zum Verschieben per Ziehen."""
    def __init__(self, map_):
        super().__init__("⠿")
        self._map = map_
        self._start = None
        self.setCursor(Qt.OpenHandCursor)
        self.setToolTip(tr("action_editor.tip_drag"))
        self.setFixedWidth(16)
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet("color: #7f849c; font-size: 13pt;")

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._start = e.position().toPoint()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._start is None or not (e.buttons() & Qt.LeftButton):
            return
        if (e.position().toPoint() - self._start).manhattanLength() < QApplication.startDragDistance():
            return
        self._start = None
        k = self._map
        _DRAG.clear()
        _DRAG.update({"aktion": k.a, "liste": k.parent_list.actions})
        mime = QMimeData()
        mime.setData(_MIME, b"1")
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.setPixmap(k.grab().scaledToWidth(min(320, k.width()), Qt.SmoothTransformation))
        drag.exec(Qt.MoveAction)
        _DRAG.clear()


def _layout_clear(lay):
    while lay.count():
        item = lay.takeAt(0)
        if item.widget():
            item.widget().deleteLater()
        elif item.layout():
            _layout_clear(item.layout())


def _small_button(text, color_=None) -> QPushButton:
    """Flacher, niedriger Hinzufuegen-Knopf -- die vollen Knoepfe machten
    verschachtelte Bloecke unnoetig hoch. / Low add button."""
    b = QPushButton(text)
    b.setCursor(Qt.PointingHandCursor)
    b.setMaximumHeight(24)
    if color_:
        b.setStyleSheet(tint_button_stylesheet(color_) + "QPushButton { padding: 1px 6px; }")
    return b


class ConditionListWidget(QWidget):
    """Wenn-Block: Liste von Bedingungen + Verknuepfung.

    When-block: list of conditions plus their AND/OR logic link.
    """
    def __init__(self, if_action, ctx=None, button_color: str | None = None):
        super().__init__()
        self.a = if_action
        self.ctx = ctx or {}
        self._button_color = button_color
        self._wheel_filter = _NoWheelFilter(self)
        # Die Verknuepfung steht im Kopf des Wenn-Abschnitts (siehe ActionCard)
        # statt in einer eigenen Zeile. / The AND/OR link sits in the section
        # header instead of its own row.
        self.logic = QComboBox()
        self.logic.addItems([tr("action_editor.logic_and"), tr("action_editor.logic_or")])
        self.logic.setCurrentIndex(1 if self.a.condition_logic == "or" else 0)
        self.logic.currentIndexChanged.connect(self._set_logic)
        self.logic.setFocusPolicy(Qt.StrongFocus)
        self.logic.installEventFilter(self._wheel_filter)
        self.logic.setToolTip(tr("action_editor.lbl_logic"))
        self.box = QVBoxLayout(self); self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(2)
        self.rebuild()

    def rebuild(self):
        while self.box.count():
            item = self.box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                _layout_clear(item.layout())
        self.logic.setVisible(len(self.a.conditions) > 1)
        depth = self.ctx.get("foreach_tiefe") if isinstance(self.ctx, dict) else None
        for c in list(self.a.conditions):
            row = QHBoxLayout()
            text = ((tr("action_editor.not_prefix") + " ") if c.negate else "") + action_condition_summary(c)
            if c.kind.startswith("loopUnit") and depth is not None:
                ref = "<loop:outer>" if getattr(c, "loop_level", "current") == "outer" else "<loop>"
                name = loops_ref_name(ref, depth)
                if name:
                    # "unit.damage" -> "unit2.damage": der Name, der hier gilt.
                    text = text.replace("unit.", f"{name}.", 1)
                else:
                    text += "  ⚠ " + tr("action_editor.loop_none_here")
            row.addWidget(QLabel(text), 1)
            edit = QPushButton("✎"); edit.setFixedWidth(28); edit.clicked.connect(lambda _, cc=c: self._edit(cc))
            rm = QPushButton("✕"); rm.setFixedWidth(28); rm.clicked.connect(lambda _, cc=c: self._remove(cc))
            row.addWidget(edit); row.addWidget(rm)
            self.box.addLayout(row)
        add = _small_button(tr("action_editor.btn_add_condition"), self._button_color)
        add.clicked.connect(self._add)
        self.box.addWidget(add)

    def _set_logic(self, idx):
        self.a.condition_logic = "or" if idx == 1 else "and"
        map_ = self.parent()
        while map_ is not None and not isinstance(map_, ActionCard):
            map_ = map_.parent()
        if map_ is not None:
            map_._if_summary_refresh()

    def _pick_cb(self):
        cb = self.ctx.get("on_punkt_pick") if isinstance(self.ctx, dict) else None
        return cb if callable(cb) else None

    def _after_dialog(self, dlg, new_value):
        self.rebuild()
        cb = self._pick_cb()
        if dlg.pick_wanted and cb is not None:
            def after():
                try:
                    self.rebuild()
                    map_ = self.parent()
                    while map_ is not None and not isinstance(map_, ActionCard):
                        map_ = map_.parent()
                    if map_ is not None:
                        map_._if_summary_refresh()
                except RuntimeError:          # Widget inzwischen geloescht
                    pass
            cb(new_value, "point", after)

    def _add(self):
        dlg = ConditionEditDialog(self,
                                  variables=self.ctx.get("variables"),
                                  diff_values=self.ctx.get("diff_values"),
                                  loop_depth=self.ctx.get("foreach_tiefe"),
                                  can_pick=self._pick_cb() is not None)
        if dlg.exec() == QDialog.Accepted:
            new_value = dlg.result()
            self.a.conditions.append(new_value)
            self._after_dialog(dlg, new_value)

    def _edit(self, c):
        dlg = ConditionEditDialog(self, c,
                                  variables=self.ctx.get("variables"),
                                  diff_values=self.ctx.get("diff_values"),
                                  loop_depth=self.ctx.get("foreach_tiefe"),
                                  can_pick=self._pick_cb() is not None)
        if dlg.exec() == QDialog.Accepted:
            new_value = dlg.result()
            self.a.conditions[self.a.conditions.index(c)] = new_value
            self._after_dialog(dlg, new_value)

    def _remove(self, c):
        self.a.conditions.remove(c)
        self.rebuild()


class ActionListWidget(QWidget):
    """Liste von Aktionen als Karten + '+ Aktion hinzufügen'.

    List of actions rendered as cards plus an '+ Add action' button;
    the recursive container of the card-based nested action editor.
    """
    def __init__(self, actions, ctx, button_color: str | None = None):
        super().__init__()
        self.actions = actions
        self.ctx = ctx
        self._button_color = button_color
        self.box = QVBoxLayout(self); self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(4)
        self.setAcceptDrops(True)
        # Einfuege-Strich waehrend des Ziehens / drop indicator
        self._stroke = QFrame(self)
        self._stroke.setFixedHeight(3)
        self._stroke.setStyleSheet("background-color: #89b4fa; border-radius: 1px;")
        self._stroke.hide()
        self.rebuild()

    # --- Struktur geaendert / structure changed -------------------------
    def _reported(self):
        cb = self.ctx.get("on_struktur") if isinstance(self.ctx, dict) else None
        if callable(cb):
            cb()

    def _all_new(self):
        """Ganzen Aktionsbaum neu aufbauen (Verschieben zwischen Listen)."""
        cb = self.ctx.get("neu_aufbauen") if isinstance(self.ctx, dict) else None
        if callable(cb):
            QTimer.singleShot(0, cb)
        else:
            self.rebuild()

    # --- Ziehen und Ablegen / drag and drop -----------------------------
    def _maps(self):
        return [self.box.itemAt(i).widget() for i in range(self.box.count())
                if isinstance(self.box.itemAt(i).widget(), ActionCard)]

    def _index_at(self, y: int) -> int:
        for n, k in enumerate(self._maps()):
            if y < k.geometry().center().y():
                return n
        return len(self._maps())

    def _may(self) -> bool:
        a = _DRAG.get("aktion")
        return a is not None and not (a is not None and _contains_list(a, self.actions))

    def dragEnterEvent(self, e):
        if e.mimeData().hasFormat(_MIME) and self._may():
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragMoveEvent(self, e):
        if not (e.mimeData().hasFormat(_MIME) and self._may()):
            e.ignore()
            return
        e.acceptProposedAction()
        n = self._index_at(int(e.position().y()))
        maps = self._maps()
        if n < len(maps):
            y = maps[n].geometry().top() - 3
        elif maps:
            y = maps[-1].geometry().bottom() + 1
        else:
            y = 0
        self._stroke.setGeometry(0, max(0, y), self.width(), 3)
        self._stroke.show()
        self._stroke.raise_()

    def dragLeaveEvent(self, e):
        self._stroke.hide()

    def dropEvent(self, e):
        self._stroke.hide()
        if not (e.mimeData().hasFormat(_MIME) and self._may()):
            e.ignore()
            return
        e.acceptProposedAction()
        self.move_(_DRAG["aktion"], _DRAG["liste"],
                         self._index_at(int(e.position().y())))

    def move_(self, act, source_name: list, index: int):
        """Aktion aus `quelle` an Position `index` dieser Liste setzen."""
        if _contains_list(act, self.actions):
            return
        old_value = next(i for i, x in enumerate(source_name) if x is act)
        if source_name is self.actions and old_value < index:
            index -= 1
        del source_name[old_value]
        self.actions.insert(max(0, min(index, len(self.actions))), act)
        self._all_new()
        self._reported()

    def insert_item(self, index: int | None = None):
        new_value = storage_fetch()
        if not new_value:
            return
        if index is None:
            index = len(self.actions)
        self.actions[index:index] = new_value
        self.rebuild()
        self._reported()

    def rebuild(self, expand_last=False):
        while self.box.count():
            item = self.box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for a in list(self.actions):
            self.box.addWidget(ActionCard(a, self, self.ctx))
        add = _small_button(tr("action_editor.btn_add_action"), self._button_color)
        add.clicked.connect(self._add)
        self.box.addWidget(add)
        # Restplatz unten aufsaugen: Karten behalten ihre natuerliche Hoehe,
        # statt auf die volle Panelhoehe auseinandergezogen zu werden.
        # Soak up leftover space below: cards keep their natural height
        # instead of being stretched across the full panel height.
        self.box.addStretch(1)
        if expand_last:
            self._expand_last()

    def _expand_last(self):
        for i in range(self.box.count() - 1, -1, -1):
            w = self.box.itemAt(i).widget()
            if isinstance(w, ActionCard):
                w.expand()
                break

    def expand_index(self, idx: int):
        card_idx = 0
        for i in range(self.box.count()):
            w = self.box.itemAt(i).widget()
            if isinstance(w, ActionCard):
                if card_idx == idx:
                    w.expand()
                    return
                card_idx += 1

    def _collapse_all(self):
        for i in range(self.box.count()):
            item = self.box.itemAt(i)
            if item:
                w = item.widget()
                if isinstance(w, ActionCard):
                    w.collapse()

    def _add(self):
        menu = QMenu(self)
        if storage_count():
            ins = menu.addAction(tr("action_editor.menu_paste", n=storage_count()))
            ins.setData("__einfuegen__")
            menu.addSeparator()
        for gkey, kinds in ACTION_MENU_GROUPS.items():
            sub = menu.addMenu(tr(f"action_groups.{gkey}"))
            for k in kinds:
                sub.addAction(tr(f"action_kinds.{k}")).setData(k)
        # Designer-Aktionen als eigenes Untermenue (dynamisch aus dem Kontext)
        # Designer actions as their own submenu (dynamic from the context)
        custom_defs = (self.ctx.get("custom_actions") or []
                       if isinstance(self.ctx, dict) else [])
        if custom_defs:
            sub = menu.addMenu(tr("action_groups.custom"))
            for d in custom_defs:
                if d.get("name"):
                    sub.addAction(d["name"]).setData(("custom", d["name"]))
        picked = menu.exec(QCursor.pos())
        if picked is None:
            return
        k = picked.data()
        if k == "__einfuegen__":
            self.insert_item()
            return
        if isinstance(k, tuple):
            self.actions.append(TriggerAction(kind="custom", custom_name=k[1]))
            self.rebuild(expand_last=True)
            return
        new_value = TriggerAction(kind=k)
        if k == "if":
            new_value.unit_type = "mapAny"     # Schleifen-Filter: alle Typen
        self.actions.append(new_value)
        self.rebuild(expand_last=(k not in ("noop", "if", "byDifficulty")))
        self._reported()

    def _pos(self, a) -> int:
        # Ueber die Identitaet suchen: Aktionen sind Datenklassen mit ==,
        # zwei gleiche Kopien wuerden sonst verwechselt.
        return next(i for i, x in enumerate(self.actions) if x is a)

    def _remove(self, a):
        del self.actions[self._pos(a)]
        self.rebuild()
        self._reported()

    def _move(self, a, delta):
        i = self._pos(a)
        j = i + delta
        if 0 <= j < len(self.actions):
            self.actions[i], self.actions[j] = self.actions[j], self.actions[i]
            self.rebuild()
            self._reported()

    def _menu(self, a, button):
        """Menue einer Aktionskarte: verschieben, kopieren, einfuegen ..."""
        i = self._pos(a)
        m = QMenu(self)
        high = m.addAction(tr("action_editor.menu_up"))
        high.setEnabled(i > 0)
        down = m.addAction(tr("action_editor.menu_down"))
        down.setEnabled(i < len(self.actions) - 1)
        m.addSeparator()
        copy_ = m.addAction(tr("action_editor.menu_copy"))
        cut = m.addAction(tr("action_editor.menu_cut"))
        duplicate = m.addAction(tr("action_editor.menu_duplicate"))
        insert_item = m.addAction(tr("action_editor.menu_paste_below", n=storage_count()))
        insert_item.setEnabled(storage_count() > 0)
        m.addSeparator()
        pack = m.addAction(tr("action_editor.menu_wrap_if"))
        unpack = None
        if a.kind == "if" and not a.else_actions:
            unpack = m.addAction(tr("action_editor.menu_unwrap_if"))
        m.addSeparator()
        delete = m.addAction(tr("action_editor.menu_delete"))
        chosen = m.exec(button.mapToGlobal(button.rect().bottomLeft()))
        if chosen is None:
            return
        if chosen is high:
            self._move(a, -1)
        elif chosen is down:
            self._move(a, 1)
        elif chosen is copy_:
            storage_set([a])
        elif chosen is cut:
            storage_set([a])
            self._remove(a)
        elif chosen is duplicate:
            self.actions.insert(i + 1, _copy.deepcopy(a))
            self.rebuild()
            self._reported()
        elif chosen is insert_item:
            self.insert_item(i + 1)
        elif chosen is pack:
            # Aktion in einen neuen Wenn-Block stecken (Bedingung danach setzen).
            block = TriggerAction(kind="if", unit_type="mapAny", then_actions=[a])
            self.actions[i] = block
            self.rebuild()
            self._reported()
        elif unpack is not None and chosen is unpack:
            # Wenn-Block aufloesen: die Dann-Aktionen ruecken an seine Stelle.
            self.actions[i:i + 1] = list(a.then_actions)
            self.rebuild()
            self._reported()
        elif chosen is delete:
            self._remove(a)


def _count(act_list) -> int:
    """Aktionen inkl. verschachtelter Wenn-Zweige zaehlen."""
    n = 0
    for a in act_list:
        n += 1
        for k in SUB_ACTION_LISTS:
            n += _count(getattr(a, k, None) or [])
    return n


class ActionCard(QFrame):
    """Eine einzelne Aktions-Karte (Kopfzeile + Inline-Formular; bei 'if' Wenn/Dann/Sonst).

    A single action card with a toggle button that expands an inline edit form.
    For 'if' actions the When/Then/Else blocks are shown directly.
    """
    def __init__(self, action, parent_list, ctx):
        super().__init__()
        self.a = action
        self.parent_list = parent_list
        self.ctx = ctx
        self._expanded = False
        self.setFrameShape(QFrame.StyledPanel)
        self.setObjectName("aktionskarte")
        self._apply_card_style(action)
        lay = QVBoxLayout(self)
        lay.setSpacing(1)
        lay.setContentsMargins(6, 4, 4, 4)

        self._title_lbl = QLabel(f"<b>{action_kind_label(action.kind)}</b>")
        header = QHBoxLayout()
        header.setSpacing(3)
        self._block_btn = None
        if action.kind in _BLOCKS:
            # Wenn-Block einklappbar: zugeklappt bleibt eine Zeile mit der
            # Zusammenfassung. Der Zustand haengt an der Aktion, damit er einen
            # Neuaufbau der Liste (z.B. nach einem Karten-Pick) uebersteht.
            # Collapsible if block; the state lives on the action so it
            # survives list rebuilds.
            self._block_btn = QPushButton()
            self._block_btn.setFixedWidth(24)
            self._block_btn.setToolTip(tr("action_editor.tip_block_toggle"))
            self._block_btn.clicked.connect(self._block_toggle)
            header.addWidget(self._block_btn)
        header.addWidget(self._title_lbl, 1)
        # Verschieben per Ziehen am Griff; Pfeile, Kopieren & Co. im Menue.
        # Drag by the handle; arrows, copy & co. live in the menu.
        header.insertWidget(0, _Handle(self))
        more = QPushButton("⋯"); more.setFixedWidth(26)
        more.setToolTip(tr("action_editor.tip_more"))
        more.clicked.connect(lambda: parent_list._menu(action, more))
        header.addWidget(more)
        if action.kind not in _WITHOUT_FORM:
            self._toggle_btn = QPushButton("▼"); self._toggle_btn.setFixedWidth(24)
            self._toggle_btn.clicked.connect(self._toggle_form)
            header.addWidget(self._toggle_btn)
        else:
            self._toggle_btn = None
        rm = QPushButton("✕"); rm.setFixedWidth(26); rm.clicked.connect(lambda: parent_list._remove(action))
        apply_role(rm, "danger")
        header.addWidget(rm)
        lay.addLayout(header)

        # Autoren-Kommentar der Aktion auch auf der zugeklappten Karte zeigen.
        # Show the action's author comment on the collapsed card as well.
        self._comment_lbl = QLabel("")
        self._comment_lbl.setWordWrap(True)
        self._comment_lbl.setStyleSheet(
            "color: #a6adc8; font-style: italic; font-size: 10pt; padding: 0 2px 0 6px;")
        lay.addWidget(self._comment_lbl)
        self._refresh_comment()

        if action.kind not in _WITHOUT_FORM:
            params = self._with_loop_names(action_params_summary(action))
            self._det = QLabel(params if params else "")
            self._det.setWordWrap(True)
            self._det.setStyleSheet("color: #6c7086; font-size: 10pt; padding: 0 2px 2px 6px;")
            lay.addWidget(self._det)

            self._form = ActionInlineForm(action, ctx)
            self._form.setVisible(False)
            self._form.changed.connect(self._on_form_changed)
            self._form.pick_requested.connect(self._on_pick)
            lay.addWidget(self._form)
        else:
            self._det = None
            self._form = None

        if action.kind == "if":
            # Schleifen-Ebenen: Kinder dieses Blocks (Bedingungen und Aktionen)
            # liegen eine "Fuer jede Einheit"-Ebene tiefer, wenn der Block eine
            # solche Schleife ist. Die Ebene reist im Kontext mit.
            # Children of a forEach block sit one loop level deeper.
            base = ctx if isinstance(ctx, dict) else {}
            outer = int(base.get("foreach_tiefe", 0) or 0)
            mode = getattr(action, "loop_mode", "none") or "none"
            inner = outer + (1 if mode == "forEach" else 0)
            z_outer = int(base.get("zaehler_tiefe", 0) or 0)
            z_inner = z_outer + (1 if mode == "count" else 0)
            self._depth_outer = outer
            self._counter_outer = z_outer
            kind_ctx = dict(base, foreach_tiefe=inner, zaehler_tiefe=z_inner,
                            block_depth=int(base.get("block_tiefe", 0) or 0) + 1)
            ctx = kind_ctx
            loop_box = self._build_loop_row(action, ctx)
            # Schleifenart sitzt in der Kopfzeile statt in eigener Zeile.
            header.insertWidget(header.indexOf(self._title_lbl) + 1, self._loop_mode)
            self._if_title_set()
            self._if_short = QLabel("")
            self._if_short.setWordWrap(True)
            self._if_short.setStyleSheet("color: #a6adc8; font-size: 10pt; padding: 0 2px 2px 6px;")
            lay.addWidget(self._if_short)
            self._if_body = QWidget()
            body = QVBoxLayout(self._if_body)
            body.setContentsMargins(0, 2, 0, 0)
            body.setSpacing(4)
            body.addWidget(loop_box)
            # Welche Schleifen-Einheit gilt hier? Nur innerhalb von Schleifen.
            parts = []
            if mode == "forEach" or (mode != "count" and inner >= 1):
                parts.append(tr("action_editor.loop_here", var=loops_var(inner)))
                if inner >= 2:
                    parts.append(tr("action_editor.loop_outer_var",
                                    var=loops_var(inner - 1)))
            if mode == "count":
                parts.append(tr("action_editor.loop_here", var=counter_var(z_inner)))
                if z_inner >= 2:
                    parts.append(tr("action_editor.loop_outer_var",
                                    var=", ".join(counter_var(k) for k in range(z_inner - 1, 0, -1))))
                if inner >= 1:
                    parts.append(tr("action_editor.loop_unit_var", var=loops_var(inner)))
            if parts:
                hint = QLabel("   ·   ".join(parts))
                hint.setStyleSheet("color: #a6adc8; font-size: 10pt; padding-left: 2px;")
                hint.setToolTip(tr("action_editor.loop_here_tip"))
                body.addWidget(hint)
            self._cond_list = ConditionListWidget(action, ctx=ctx, button_color=CONDITION_SECTION_COLOR)
            body.addWidget(self._section(tr("action_editor.lbl_if"), self._cond_list,
                                         CONDITION_SECTION_COLOR, head_extra=self._cond_list.logic))
            body.addWidget(self._section(
                tr("action_editor.lbl_then"),
                ActionListWidget(action.then_actions, ctx, button_color=ACTION_SECTION_COLOR),
                ACTION_SECTION_COLOR))
            # Leerer Sonst-Zweig nur als kleiner Knopf -- ein ganzer leerer
            # Abschnitt kostete pro Block rund 70 px.
            # An empty else branch is just a small button.
            self._else_frame = self._section(
                tr("action_editor.lbl_else"),
                ActionListWidget(action.else_actions, ctx, button_color=ACTION_SECTION_COLOR),
                ACTION_SECTION_COLOR)
            self._else_btn = _small_button(tr("action_editor.btn_add_else"), ACTION_SECTION_COLOR)
            self._else_btn.clicked.connect(self._otherwise_show)
            body.addWidget(self._else_frame)
            body.addWidget(self._else_btn)
            has_otherwise = bool(action.else_actions)
            self._else_frame.setVisible(has_otherwise)
            self._else_btn.setVisible(not has_otherwise)
            lay.addWidget(self._if_body)
            self._block_show()

        if action.kind == "byDifficulty":
            # Nach Schwierigkeitsgrad: drei Zweige, leere nur als Knopf.
            # By difficulty: three branches, empty ones are just a button.
            self._if_short = QLabel("")
            self._if_short.setWordWrap(True)
            self._if_short.setStyleSheet("color: #a6adc8; font-size: 10pt; padding: 0 2px 2px 6px;")
            lay.addWidget(self._if_short)
            self._if_body = QWidget()
            body = QVBoxLayout(self._if_body)
            body.setContentsMargins(0, 2, 0, 0)
            body.setSpacing(4)
            hint = QLabel(tr("action_editor.diff_hint"))
            hint.setWordWrap(True)
            hint.setStyleSheet("color: #a6adc8; font-size: 10pt; padding-left: 2px;")
            body.addWidget(hint)
            for field_, key in (("hard_actions", "lbl_diff_hard"), ("normal_actions", "lbl_diff_normal"),
                              ("easy_actions", "lbl_diff_easy")):
                item_list = getattr(action, field_)
                frame_ = self._section(tr(f"action_editor.{key}"),
                                       ActionListWidget(item_list, ctx, button_color=ACTION_SECTION_COLOR),
                                       ACTION_SECTION_COLOR)
                button = _small_button("+ " + tr(f"action_editor.{key}").rstrip(":"), ACTION_SECTION_COLOR)
                def show_(_=False, r=frame_, k=button):
                    r.setVisible(True)
                    k.setVisible(False)
                button.clicked.connect(show_)
                body.addWidget(frame_)
                body.addWidget(button)
                frame_.setVisible(bool(item_list))
                button.setVisible(not item_list)
            lay.addWidget(self._if_body)
            self._block_show()

    def _with_loop_names(self, text: str) -> str:
        """"<loop>"/"<loop:outer>" in Zusammenfassungen durch den Namen
        ersetzen, der an dieser Stelle gilt (unit, unit2, ...)."""
        if not text or "<loop" not in text:
            return text
        depth = self.ctx.get("foreach_tiefe", 0) if isinstance(self.ctx, dict) else 0
        for ref in ("<loop:outer>", "<loop>"):
            name = loops_ref_name(ref, depth) or ("⚠ " + tr("action_editor.loop_none_here"))
            text = text.replace(f"'{ref}'", name).replace(ref, name)
        return text

    def _if_title_set(self):
        """Titel nach Schleifenart; verschachtelte Schleifen tragen ihre Ebene
        und den Variablennamen, damit innen und aussen unterscheidbar sind.
        Title by loop mode; nested loops show level and variable name."""
        mode = getattr(self.a, "loop_mode", "none") or "none"
        outer = getattr(self, "_depth_outer", 0)
        if mode == "forEach":
            layer = outer + 1
            title_ = tr("action_editor.block_foreach", var=loops_var(layer))
            if layer >= 2:
                title_ += "  ·  " + tr("action_editor.block_level", n=layer)
        elif mode == "count":
            layer = getattr(self, "_counter_outer", 0) + 1
            title_ = tr("action_editor.block_count_var", var=counter_var(layer))
            if layer >= 2:
                title_ += "  ·  " + tr("action_editor.block_level", n=layer)
        else:
            title_ = tr("action_editor.block_if")
        self._title_lbl.setText(f"<b>{title_}</b>")
        # Auswahl-Text der Schleifenart mit dem Namen, den sie bekaeme.
        j = self._loop_mode.findData("count")
        if j >= 0:
            self._loop_mode.setItemText(j, tr("action_editor.loop_kopf_count_var",
                                              var=counter_var(getattr(self, "_counter_outer", 0) + 1)))
        i = self._loop_mode.findData("forEach")
        if i >= 0:
            self._loop_mode.setItemText(i, tr("action_editor.loop_kopf_foreach_var",
                                              var=loops_var(outer + 1)))

    # --- Wenn-Block ein-/ausklappen / collapse an if block ---------------

    def _block_to(self) -> bool:
        return bool(getattr(self.a, "_ui_to", False))

    def _block_toggle(self):
        self.a._ui_to = not self._block_to()
        self._block_show()

    def set_block(self, to: bool):
        if self.a.kind in _BLOCKS:
            self.a._ui_to = to
            self._block_show()

    def _block_show(self):
        to = self._block_to()
        self._if_body.setVisible(not to)
        self._block_btn.setText("▶" if to else "▼")
        self._if_summary_refresh()

    def _if_summary_refresh(self):
        if self.a.kind not in _BLOCKS:
            return
        to = self._block_to()
        self._if_short.setVisible(to)
        if not to:
            return
        a = self.a
        if a.kind == "byDifficulty":
            self._if_short.setText(tr("action_editor.kurz_diff", s=_count(a.hard_actions),
                                     n=_count(a.normal_actions), l=_count(a.easy_actions)))
            return
        verb = " " + (tr("action_editor.kurz_oder") if a.condition_logic == "or"
                      else tr("action_editor.kurz_und")) + " "
        parts = [((tr("action_editor.not_prefix") + " ") if c.negate else "")
                 + action_condition_summary(c) for c in a.conditions[:2]]
        if_part = verb.join(parts) + (" …" if len(a.conditions) > 2 else "")
        text = tr("action_editor.kurz_if", if_part=if_part or "–", n=_count(a.then_actions))
        if a.else_actions:
            text += "  ·  " + tr("action_editor.kurz_else", n=_count(a.else_actions))
        self._if_short.setText(text)

    def _otherwise_show(self):
        self._else_frame.setVisible(True)
        self._else_btn.setVisible(False)

    def _section(self, title: str, body: QWidget, color: str, head_extra=None) -> QWidget:
        """Bedingungen-/Aktionen-Unterbereich eines if/for-Blocks, farblich abgehoben.

        Conditions/actions sub-section of an if/for block, visually tinted."""
        frame = QFrame()
        frame.setObjectName("abschnitt")
        frame.setStyleSheet(tint_stylesheet(color, border_px=1, alpha=100, obj="abschnitt"))
        flay = QVBoxLayout(frame)
        flay.setContentsMargins(6, 3, 3, 3)
        flay.setSpacing(3)
        head_ = QHBoxLayout()
        head_.addWidget(QLabel(f"<b>{title}</b>"))
        if head_extra is not None:
            head_.addWidget(head_extra)
        head_.addStretch(1)
        flay.addLayout(head_)
        flay.addWidget(body)
        return frame

    def _build_loop_row(self, action, ctx) -> QWidget:
        """Schleifen-Steuerung des Logik-Blocks (Keine / N-mal / Für jede Einheit).

        Loop controls of the logic block (none / N times / for each unit)."""
        diff_values = ctx.get("diff_values") if isinstance(ctx, dict) else None
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)

        # Die Auswahl selbst setzt der Aufrufer in die Kopfzeile.
        # The caller puts the mode combo into the card header.
        self._loop_mode = QComboBox()
        self._loop_mode.setToolTip(tr("action_editor.lbl_loop"))
        self._loop_mode.addItem(tr("action_editor.loop_kopf_none"), "none")
        self._loop_mode.addItem(tr("action_editor.loop_kopf_count"), "count")
        self._loop_mode.addItem(tr("action_editor.loop_kopf_foreach"), "forEach")

        # count: Anzahl (Ausdruck erlaubt)
        self._loop_count = ExprEdit(diff_values=diff_values)
        self._loop_count.setPlaceholderText(tr("action_editor.ph_loop_count"))
        count_row = QHBoxLayout()
        count_row.setContentsMargins(0, 0, 0, 0)
        count_row.addWidget(QLabel(tr("action_editor.lbl_loop_count")))
        count_row.addWidget(self._loop_count, 1)
        self._loop_count_row = QWidget(); self._loop_count_row.setLayout(count_row)
        lay.addWidget(self._loop_count_row)

        # forEach: Enumerator-Quelle + Einheitentyp-Filter + Spieler + Bereich
        # forEach: enumerator source + unit-type filter + player + rect
        src_row = QHBoxLayout()
        src_row.setContentsMargins(0, 0, 0, 0)
        src_row.addWidget(QLabel(tr("action_editor.lbl_enum_source")))
        self._loop_source = QComboBox()
        self._loop_source.addItem(tr("action_editor.enum_rect"), "rect")
        self._loop_source.addItem(tr("action_editor.enum_all"), "all")
        self._loop_source.addItem(tr("action_editor.enum_player"), "player")
        self._loop_source.addItem(tr("action_editor.enum_player_vehicles"), "playerVehicles")
        self._loop_source.addItem(tr("action_editor.enum_player_buildings"), "playerBuildings")
        self._loop_source.addItem(tr("action_editor.enum_type"), "type")
        src_row.addWidget(self._loop_source, 1)
        self._loop_src_row = QWidget(); self._loop_src_row.setLayout(src_row)
        lay.addWidget(self._loop_src_row)

        fe_row = QHBoxLayout()
        fe_row.setContentsMargins(0, 0, 0, 0)
        self._loop_unit = QComboBox()
        self._loop_unit.addItem(tr("action_editor.enum_all"), "mapAny")
        for d, m in ALL_UNITS:
            self._loop_unit.addItem(d, m)
        self._loop_unit.setToolTip(tr("action_editor.ph_enum_type"))
        fe_row.addWidget(QLabel(tr("action_editor.lbl_enum_filter_type")))
        fe_row.addWidget(self._loop_unit, 2)
        fe_row.addWidget(QLabel(tr("action_editor.lbl_enum_filter_player")))
        self._loop_player = QSpinBox()
        self._loop_player.setRange(-1, 5)
        self._loop_player.setSpecialValueText(tr("action_editor.player_all"))
        self._loop_player.setToolTip(tr("action_editor.ph_enum_player"))
        fe_row.addWidget(self._loop_player, 1)
        self._loop_fe_row1 = QWidget(); self._loop_fe_row1.setLayout(fe_row)
        lay.addWidget(self._loop_fe_row1)

        rect_row = QHBoxLayout()
        rect_row.setContentsMargins(0, 0, 0, 0)
        rect_row.addWidget(QLabel(tr("action_editor.lbl_enum_rect")))
        self._loop_rect_spins = []
        for _ in range(4):
            s = QSpinBox(); s.setRange(0, 1023)
            # Keine sichtbaren Pfeile -- ueber das Stylesheet (flach), NICHT mit
            # NoButtons: das laesst unter dem Stylesheet das Eingabefeld auf 1 px
            # schrumpfen, die Zahl war dann unsichtbar.
            s.setProperty("flach", "true")
            s.setMinimumWidth(36)
            rect_row.addWidget(s, 1)
            self._loop_rect_spins.append(s)
        pick = QPushButton("📍")
        pick.setFixedWidth(28)
        pick.setToolTip(tr("action_editor.tooltip_pick_enum_rect"))
        pick.clicked.connect(lambda: self._on_pick("area_rect"))
        rect_row.addWidget(pick)
        self._loop_fe_row2 = QWidget(); self._loop_fe_row2.setLayout(rect_row)
        lay.addWidget(self._loop_fe_row2)

        # Mausrad soll nur bei fokussierten Feldern Werte aendern -- sonst
        # verstellt Scrollen ueber der Karte (z.B. "Quelle") versehentlich
        # den Eintrag.
        # Wheel should only change values on focused widgets -- otherwise
        # scrolling over the card (e.g. "Quelle"/source) accidentally
        # changes the selection.
        self._loop_wheel_filter = _NoWheelFilter(box)
        for w in (self._loop_mode, self._loop_source, self._loop_unit, self._loop_player,
                  *self._loop_rect_spins):
            w.setFocusPolicy(Qt.StrongFocus)
            w.installEventFilter(self._loop_wheel_filter)

        # Werte laden / load values
        i = self._loop_mode.findData(getattr(action, "loop_mode", "none") or "none")
        if i >= 0:
            self._loop_mode.setCurrentIndex(i)
        s = self._loop_source.findData(getattr(action, "enum_source", "rect") or "rect")
        if s >= 0:
            self._loop_source.setCurrentIndex(s)
        self._loop_count.setValue(getattr(action, "loop_count", 1))
        j = self._loop_unit.findData(getattr(action, "unit_type", "mapAny") or "mapAny")
        if j >= 0:
            self._loop_unit.setCurrentIndex(j)
        self._loop_player.setValue(int(getattr(action, "player", -1)))
        for s, v in zip(self._loop_rect_spins,
                        (action.x, action.y, action.x2, action.y2)):
            s.setValue(int(v))

        def save(*_a):
            new_mode = self._loop_mode.currentData() or "none"
            # Der Typ-Filter stand unsichtbar auf dem Datenklassen-Standard
            # "mapScout": eine frisch auf "je Einheit" gestellte Schleife lief
            # dann nur ueber Scouts. Beim Umschalten auf "Alle" setzen -- vorher
            # konnte niemand Scout bewusst gewaehlt haben (Feld war verborgen).
            # The type filter silently defaulted to mapScout; reset on switch.
            if new_mode == "forEach" and action.loop_mode != "forEach" \
                    and (self._loop_unit.currentData() or "") == "mapScout":
                k = self._loop_unit.findData("mapAny")
                if k >= 0:
                    self._loop_unit.blockSignals(True)
                    self._loop_unit.setCurrentIndex(k)
                    self._loop_unit.blockSignals(False)
            action.loop_mode = new_mode
            action.enum_source = self._loop_source.currentData() or "rect"
            action.loop_count = self._loop_count.value()
            action.unit_type = self._loop_unit.currentData() or "mapAny"
            action.player = self._loop_player.value()
            action.x, action.y, action.x2, action.y2 = (
                s.value() for s in self._loop_rect_spins)
            update_vis()
            self._apply_card_style(action)
            # Schleifenart geaendert -> Ebenen und Namen der Kinder stimmen
            # nicht mehr: Liste neu aufbauen (Klappzustand bleibt erhalten).
            # Loop mode changed -> rebuild so child levels/names update.
            if getattr(self, "_last_mode", None) != action.loop_mode:
                self._last_mode = action.loop_mode
                QTimer.singleShot(0, self.parent_list.rebuild)

        def update_vis():
            mode = self._loop_mode.currentData() or "none"
            self._loop_count_row.setVisible(mode == "count")
            self._loop_src_row.setVisible(mode == "forEach")
            self._loop_fe_row1.setVisible(mode == "forEach")
            self._loop_fe_row2.setVisible(mode == "forEach")

        self._last_mode = getattr(action, "loop_mode", "none") or "none"
        self._loop_mode.currentIndexChanged.connect(save)
        self._loop_source.currentIndexChanged.connect(save)
        self._loop_unit.currentIndexChanged.connect(save)
        self._loop_player.valueChanged.connect(save)
        self._loop_count.valueChanged.connect(save)
        for s in self._loop_rect_spins:
            s.valueChanged.connect(save)
        update_vis()
        return box

    def _apply_card_style(self, action):
        kind = getattr(action, "kind", "noop")
        if kind == "byDifficulty":
            self.setStyleSheet(tint_stylesheet(ACTION_CATEGORY_COLOR.get(kind, SURFACE1),
                                               border_px=2, obj="aktionskarte"))
        elif kind == "if":
            # If-/For-Bloecke: der GANZE Block bekommt eine Umrandung (kein
            # Flaechenhintergrund, keine Einfaerbung der Beschriftungen) --
            # macht Wenn/Zaehlschleife/Enumerator-Schleife auf einen Blick
            # sichtbar, ohne grell zu wirken.
            # If/for blocks: the WHOLE block gets an outline (no background
            # fill, no tinted text) -- makes plain-if/count-loop/enumerator-
            # loop visible at a glance without looking garish.
            loop_mode = getattr(action, "loop_mode", "none") or "none"
            accent = IF_LOOP_COLOR.get(loop_mode, IF_LOOP_COLOR["none"])
            self.setStyleSheet(tint_stylesheet(accent, border_px=2, obj="aktionskarte"))
        else:
            accent = ACTION_CATEGORY_COLOR.get(kind, SURFACE1)
            self.setStyleSheet(
                "QFrame#aktionskarte {"
                " border: 1px solid #3a3a5c;"
                f" border-left: 3px solid {accent};"
                " border-radius: 4px;"
                " background-color: #252535;"
                "}"
            )

    def _notify_area_preview(self, action_or_none):
        cb = self.ctx.get("on_area_preview") if isinstance(self.ctx, dict) else None
        if callable(cb):
            cb(action_or_none)

    def _refresh_comment(self):
        c = (getattr(self.a, "comment", "") or "").strip()
        self._comment_lbl.setText(f"💬 {c}" if c else "")
        self._comment_lbl.setVisible(bool(c))

    def _on_form_changed(self):
        if self._det is not None:
            self._det.setText(self._with_loop_names(action_params_summary(self.a)))
        self._refresh_comment()
        if self.a.kind == "if":
            self._if_title_set()
        else:
            self._title_lbl.setText(f"<b>{action_kind_label(self.a.kind)}</b>")
        self._apply_card_style(self.a)
        # Live-Update der Bereichs-Vorschau waehrend die Karte offen ist
        # Live-update the area preview while the card is open
        if self._expanded:
            self._notify_area_preview(self.a)
        # Gestrichelte Trigger-Objekte auf der Karte nachziehen (editor#34).
        # Redraw the dashed trigger objects on the map (editor#34).
        cb = self.ctx.get("on_action_changed") if isinstance(self.ctx, dict) else None
        if callable(cb):
            cb()

    def _on_pick(self, field: str):
        cb = self.ctx.get("on_map_pick") if isinstance(self.ctx, dict) else None
        if callable(cb):
            cb(self.a, field)

    def _toggle_form(self):
        if self._form is None:
            return
        if self._expanded:
            self.collapse()
        else:
            self.parent_list._collapse_all()
            self.expand()

    def expand(self):
        if self._form is not None:
            self._expanded = True
            self._form.setVisible(True)
            if self._toggle_btn is not None:
                self._toggle_btn.setText("▲")
            self._notify_area_preview(self.a)

    def collapse(self):
        if self._form is not None:
            was_expanded = self._expanded
            self._expanded = False
            self._form.setVisible(False)
            if self._toggle_btn is not None:
                self._toggle_btn.setText("▼")
            if was_expanded:
                self._notify_area_preview(None)

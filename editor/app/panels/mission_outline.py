"""Missionsgliederung: die linke Liste des neuen Layouts.

Statt sechs Reitern (Platzieren, Trigger, Gruppen, Objekte, Sieg &
Niederlage, Gelaende) steht links EINE durchsuchbare Gliederung der Mission:
Einstellungen, Spieler, Objekte, Gruppen (nach Ordnern), Ablauf (nach Zeit /
bei Ereignis) und Sieg & Niederlage. Ein Klick zeigt das Element auf der
Karte, ein Doppelklick oeffnet es zum Bearbeiten. Befunde der Validierung
stehen als Markierung direkt am Eintrag.

Mission outline -- the left list of the new layout: one searchable outline
instead of six tabs. Click shows on the map, double-click edits; validation
findings are marked on the entry itself.
"""
from __future__ import annotations

from collections import defaultdict

from ..common import *
from ..style import apply_role

# Farben der Markierungen / marker colours
_WARN = QColor(249, 226, 175)
_ERROR = QColor(243, 139, 168)
_DIMMED = QColor(166, 173, 200)

_TYPE_COLOR = {
    "BuildingGroupSpec": QColor(250, 179, 135),
    "ReinforceGroupSpec": QColor(137, 220, 235),
    "FightGroupSpec": QColor(243, 139, 168),
    "MiningGroupSpec": QColor(249, 226, 175),
}


def _search_text(t) -> str:
    """Alles Durchsuchbare eines Triggers in Kleinbuchstaben: Kommentar,
    Ordner und je Aktion die Zusammenfassung plus Namensfelder."""
    from ..summary import action_summary
    parts = [getattr(t, "comment", "") or "", getattr(t, "folder", "") or "",
             getattr(t, "group_name", "") or "", getattr(t, "target_unit", "") or ""]

    def run_(act_list):
        for a in act_list or []:
            try:
                parts.append(action_summary(a))
            except Exception:
                pass
            for field_ in ("group_name", "source_group_name", "target", "unit_ref",
                         "text", "var_name", "comment", "custom_name"):
                parts.append(str(getattr(a, field_, "") or ""))
            run_(getattr(a, "then_actions", None))
            run_(getattr(a, "else_actions", None))
            run_(getattr(a, "easy_actions", None))
            run_(getattr(a, "normal_actions", None))
            run_(getattr(a, "hard_actions", None))
    run_(t.actions)
    return " ".join(parts).lower()


def _point(color_: QColor, size: int = 10, round_: bool = False) -> QIcon:
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QBrush(color_))
    p.setPen(Qt.NoPen)
    if round_:
        p.drawEllipse(1, 1, size - 2, size - 2)
    else:
        p.drawRoundedRect(1, 1, size - 2, size - 2, 2, 2)
    p.end()
    return QIcon(pix)


class MissionOutline(QWidget):
    """Gliederung der Mission. Signale tragen (Art, Bezug):

    art: "setup" | "player" | "object" | "group" | "trigger" | "win" | "lose"
    bezug: Index (player/object/trigger/win/lose) oder Gruppenname
    """
    selected = Signal(str, object)
    edit_item = Signal(str, object)
    new_value = Signal(str)
    ctx = Signal(str, object, object)     # Art, Bezug, globale Position

    def __init__(self, window):
        super().__init__()
        self._window = window
        self._open: dict[str, bool] = {"objekte": False, "spieler": False}
        self._load = False

        self.search_ = QLineEdit()
        self.search_.setPlaceholderText(tr("outline.search"))
        self.search_.setClearButtonEnabled(True)
        self.search_.textChanged.connect(self._filter)

        self.new_menu = QMenu(self)
        groups = self.new_menu.addMenu(tr("outline.new_group"))
        for key_, kind_name in (("groups.add_building", "group_building"),
                                ("groups.add_reinforce", "group_reinforce"),
                                ("groups.add_fight", "group_fight"),
                                ("groups.add_mining", "group_mining")):
            act = QAction(tr(key_), self)
            act.triggered.connect(lambda _=False, a=kind_name: self.new_value.emit(a))
            groups.addAction(act)
        for key_, kind_name in (("outline.new_trigger", "trigger"),
                                ("outline.new_win", "win"),
                                ("outline.new_lose", "lose")):
            act = QAction(tr(key_), self)
            act.triggered.connect(lambda _=False, a=kind_name: self.new_value.emit(a))
            self.new_menu.addAction(act)
        new_button = QPushButton(tr("outline.new"))
        new_button.setMenu(self.new_menu)
        apply_role(new_button, "primary")

        head_ = QHBoxLayout()
        head_.setContentsMargins(0, 0, 0, 0)
        head_.addWidget(self.search_, 1)
        head_.addWidget(new_button)

        self.tree_view = QTreeWidget()
        self.tree_view.setHeaderHidden(True)
        self.tree_view.setIndentation(14)
        self.tree_view.setUniformRowHeights(True)
        self.tree_view.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.tree_view.currentItemChanged.connect(self._changed)
        self.tree_view.itemDoubleClicked.connect(self._double_click)
        self.tree_view.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree_view.customContextMenuRequested.connect(self._right_click)
        self.tree_view.itemExpanded.connect(lambda it: self._remember(it, True))
        self.tree_view.itemCollapsed.connect(lambda it: self._remember(it, False))

        hint = QLabel(tr("outline.hint"))
        hint.setProperty("secondary", "true")
        hint.setWordWrap(True)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)
        lay.addLayout(head_)
        lay.addWidget(self.tree_view, 1)
        lay.addWidget(hint)

    # ------------------------------------------------------------------
    def _remember(self, item, open_):
        item_key = item.data(0, Qt.UserRole + 1)
        if item_key:
            self._open[item_key] = open_

    def _section(self, item_key: str, title_: str, num: int | str) -> QTreeWidgetItem:
        it = QTreeWidgetItem([f"{title_}  ·  {num}"])
        it.setData(0, Qt.UserRole + 1, item_key)
        it.setFlags(Qt.ItemIsEnabled)
        f = it.font(0)
        f.setBold(True)
        it.setFont(0, f)
        it.setForeground(0, QBrush(_DIMMED))
        self.tree_view.addTopLevelItem(it)
        it.setExpanded(self._open.get(item_key, True))
        return it

    def _between(self, parent, item_key: str, title_: str) -> QTreeWidgetItem:
        it = QTreeWidgetItem([title_])
        it.setData(0, Qt.UserRole + 1, item_key)
        it.setFlags(Qt.ItemIsEnabled)
        it.setForeground(0, QBrush(_DIMMED))
        parent.addChild(it)
        it.setExpanded(self._open.get(item_key, True))
        return it

    def _entry(self, parent, text, kind_name, ref, findings=None, icon=None):
        it = QTreeWidgetItem([text])
        it.setData(0, Qt.UserRole, (kind_name, ref))
        if icon is not None:
            it.setIcon(0, icon)
        if findings:
            error = any(s == "error" for s, _ in findings)
            it.setForeground(0, QBrush(_ERROR if error else _WARN))
            it.setToolTip(0, "\n".join(t for _s, t in findings))
            it.setText(0, f"{text}   ⚠")
        parent.addChild(it)
        return it

    def _trigger_entry(self, parent, text, i, t, findings):
        """Trigger-Zeile: Farbmarke, Kommentar als Tooltip, inaktive gedimmt,
        und ein Suchtext aus allen Aktionen (Gruppen, Ziele, Texte ...)."""
        from ..style import TRIGGER_COLORS
        color_ = TRIGGER_COLORS.get(getattr(t, "color", "") or "")
        icon = _point(QColor(color_), 10, round_=True) if color_ else None
        if not t.enabled_at_start:
            text = "⏸ " + text
        it = self._entry(parent, text, "trigger", i, findings, icon=icon)
        if not t.enabled_at_start and not findings:
            it.setForeground(0, QBrush(_DIMMED))
        comment = (getattr(t, "comment", "") or "").strip()
        if comment:
            old_value = it.toolTip(0)
            it.setToolTip(0, comment + (("\n\n" + old_value) if old_value else ""))
        it.setData(0, Qt.UserRole + 3, _search_text(t))
        return it

    # ------------------------------------------------------------------
    def refresh_view(self) -> None:
        """Gliederung neu aufbauen; Auswahl und Aufklappzustand bleiben."""
        w = self._window
        old_value = self.sel()
        self._load = True
        self.tree_view.clear()
        try:
            from ..validation import validate_mission
            findings_list = validate_mission(w)
        except Exception as e:                       # Gliederung geht trotzdem
            print(f"Gliederung: Validierung fehlgeschlagen ({e})")
            findings_list = []
        findings: dict = defaultdict(list)
        for weight, text, target_ in findings_list:
            # Hinweise nur in der Pruefliste, nicht als Warnsymbol am Eintrag.
            if target_ and weight != "info":
                findings[tuple(target_)].append((weight, text))

        # Einstellungen
        top = QTreeWidgetItem([tr("outline.setup")])
        top.setData(0, Qt.UserRole, ("setup", None))
        self.tree_view.addTopLevelItem(top)

        # Spieler
        sp = self._section("spieler", tr("outline.players"), len(w.players))
        for i, p in enumerate(w.players):
            human = tr("outline.human") if getattr(p, "is_human", False) else tr("outline.ai")
            color_ = PLAYER_COLORS[i % len(PLAYER_COLORS)]
            self._entry(sp, f"P{i} · {human}", "player", i,
                          findings.get(("player", i)), _point(color_))

        # Objekte, je Spieler
        obj_item = self._section("objekte", tr("outline.objects"), len(w.objects))
        per_player: dict = defaultdict(list)
        for i, o in enumerate(w.objects):
            per_player[o.player if o.kind in ("structure", "vehicle") else -1].append(i)
        for sp_no in sorted(per_player):
            title_ = f"P{sp_no}" if sp_no >= 0 else tr("outline.neutral")
            zw = self._between(obj_item, f"objekte_{sp_no}",
                                f"{title_} · {len(per_player[sp_no])}")
            color_ = PLAYER_COLORS[sp_no % len(PLAYER_COLORS)] if sp_no >= 0 else _DIMMED
            for i in per_player[sp_no]:
                o = w.objects[i]
                name = o.unit_name or o.display
                self._entry(zw, f"{name}  ({o.tile_x},{o.tile_y})", "object", i,
                              findings.get(("object", i)), _point(color_, round_=True))

        # Gruppen, nach Ordnern
        all_items = ([*w.building_groups] + [*w.reinforce_groups]
                + [*w.fight_groups] + [*w.mining_groups])
        gr = self._section("gruppen", tr("outline.groups"), len(all_items))
        folder_: dict = defaultdict(list)
        for g in all_items:
            folder_[getattr(g, "folder", "") or ""].append(g)
        for name in sorted(folder_, key=lambda n: (n == "", n.lower())):
            parent = gr if not name else self._between(gr, f"gordner_{name}", name)
            for g in folder_[name]:
                color_ = _TYPE_COLOR.get(type(g).__name__, _DIMMED)
                self._entry(parent, g.name, "group", g.name,
                              findings.get(("group", g.name)), _point(color_))

        # Ablauf: nach Zeit / bei Ereignis
        time = [(i, t) for i, t in enumerate(w.triggers) if t.condition == "time"]
        rest = [(i, t) for i, t in enumerate(w.triggers) if t.condition != "time"]
        flow_item = self._section("ablauf", tr("outline.flow"),
                             tr("outline.n_triggers", n=len(w.triggers)))
        if time:
            zw = self._between(flow_item, "ablauf_zeit",
                                tr("outline.by_time", n=len(time)))

            def mark(t):
                try:
                    return int(t.marks)
                except (TypeError, ValueError):
                    return 10 ** 9
            for i, t in sorted(time, key=lambda it: mark(it[1])):
                wdh = "1×" if t.one_shot else "↻"
                self._trigger_entry(zw, f"M {t.marks}  {t.name}   {wdh}", i, t,
                                      findings.get(("trigger", i)))
        if rest:
            zw = self._between(flow_item, "ablauf_ereignis",
                                tr("outline.by_event", n=len(rest)))
            for i, t in rest:
                wdh = "1×" if t.one_shot else "↻"
                kind_name = tr(f"trigger_conditions.{t.condition}")
                self._trigger_entry(zw, f"{t.name}  ·  {kind_name}   {wdh}", i, t,
                                      findings.get(("trigger", i)))

        # Sieg & Niederlage
        sn = self._section("sieg", tr("outline.conditions"),
                             f"{len(w.victories)} / {len(w.defeats)}")
        for i, c in enumerate(w.victories):
            self._entry(sn, tr("outline.win_prefix") + " " + condition_summary(c), "win", i,
                          findings.get(("conditions", None)) if i == 0 else None)
        for i, c in enumerate(w.defeats):
            self._entry(sn, tr("outline.lose_prefix") + " " + condition_summary(c), "lose", i)

        self._load = False
        if old_value is not None:
            self.choose(*old_value, signal=False)
        self._filter(self.search_.text())

    # ------------------------------------------------------------------
    def sel(self):
        it = self.tree_view.currentItem()
        return it.data(0, Qt.UserRole) if it is not None else None

    def choose(self, kind_name: str, ref, signal: bool = True) -> None:
        """Eintrag (art, bezug) markieren, z.B. nach einem Klick auf der Karte."""
        def do_search(it):
            if it.data(0, Qt.UserRole) == (kind_name, ref):
                return it
            for k in range(it.childCount()):
                r = do_search(it.child(k))
                if r is not None:
                    return r
            return None
        for k in range(self.tree_view.topLevelItemCount()):
            hits = do_search(self.tree_view.topLevelItem(k))
            if hits is not None:
                parent = hits.parent()
                while parent is not None:
                    parent.setExpanded(True)
                    parent = parent.parent()
                self.tree_view.blockSignals(not signal)
                self.tree_view.setCurrentItem(hits)
                self.tree_view.blockSignals(False)
                self.tree_view.scrollToItem(hits)
                return
        if not signal:
            self.tree_view.blockSignals(True)
            self.tree_view.setCurrentItem(None)
            self.tree_view.blockSignals(False)

    def _changed(self, current, _before):
        if self._load or current is None:
            return
        data_ = current.data(0, Qt.UserRole)
        if data_:
            self.selected.emit(data_[0], data_[1])

    def _right_click(self, pos):
        it = self.tree_view.itemAt(pos)
        data_ = it.data(0, Qt.UserRole) if it is not None else None
        if not data_:
            item_key = it.data(0, Qt.UserRole + 1) if it is not None else None
            data_ = ("abschnitt", item_key)
        self.ctx.emit(data_[0], data_[1], self.tree_view.viewport().mapToGlobal(pos))

    def _double_click(self, item, _column):
        data_ = item.data(0, Qt.UserRole)
        if data_:
            self.edit_item.emit(data_[0], data_[1])

    def _filter(self, text: str) -> None:
        text = (text or "").strip().lower()

        def show_(it) -> bool:
            extra = it.data(0, Qt.UserRole + 3) or ""
            own_ = not text or text in it.text(0).lower() or text in extra
            has_children = False
            for k in range(it.childCount()):
                if show_(it.child(k)):
                    has_children = True
            visible = own_ or has_children
            it.setHidden(not visible)
            if text and has_children:
                it.setExpanded(True)
            return visible
        for k in range(self.tree_view.topLevelItemCount()):
            show_(self.tree_view.topLevelItem(k))

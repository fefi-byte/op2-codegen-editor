from __future__ import annotations
from ..common import *


class PlayersDialog(QDialog):
    """Spieler verwalten: Kolonie, Mensch/KI, Tech-Level, Kolonisten, Forschungen,
    Startpunkt (editor#60).

    EN: Manage players: colony, human/AI, tech level, colonists, researches,
    start point.

    `spawn_points`: Startpunkte S1..Sn der Karte ([x, y] in Editor-Kacheln).
    "📍 auf Karte" beendet den Dialog mit PICK_START; `pick_player` nennt dann
    den Spieler, dessen Startpunkt auf der Karte gesetzt werden soll.
    EN: map start points; "pick on map" ends the dialog with PICK_START.
    """
    PICK_START = 2

    def __init__(self, parent, players, diff_setup=None, spawn_points=None, start_index=0):
        super().__init__(parent)
        self.spawn_points = [tuple(int(v) for v in p[:2]) for p in (spawn_points or [])]
        self.pick_player = -1
        self.setWindowTitle(tr("players.title"))
        self.resize(640, 480)
        self.players = [PlayerSpec(**asdict(p)) for p in players] or [PlayerSpec()]
        self._diff_values = (
            (diff_setup.hard, diff_setup.normal, diff_setup.easy)
            if diff_setup else None
        )
        self._idx = 0
        self._loading = False
        self.all_techs = load_techs(TECHS_DIR / "multitek.txt")  # (id, name), sortiert
        # EN: (id, name), sorted
        self.tech_names = {tid: name for tid, name in self.all_techs}

        self.plist = QListWidget()
        add = QPushButton(tr("players.add_player")); add.clicked.connect(self._add)
        rm = QPushButton(tr("players.remove")); rm.clicked.connect(self._remove)
        left = QVBoxLayout()
        left.addWidget(self.plist, 1); left.addWidget(add); left.addWidget(rm)

        self.colony = QComboBox(); self.colony.addItems(["Eden", "Plymouth"])
        self.ptype = QComboBox(); self.ptype.addItems([tr("players.human"), tr("players.ai")])
        self.tech = QSpinBox(); self.tech.setRange(0, 12)
        self.init_res = QCheckBox(tr("players.init_resources"))
        self.set_pop = QCheckBox(tr("players.set_population"))
        self.workers = QSpinBox(); self.workers.setRange(0, 5000)
        self.scientists = QSpinBox(); self.scientists.setRange(0, 5000)
        self.kids = QSpinBox(); self.kids.setRange(0, 5000)
        self.set_res = QCheckBox(tr("players.set_resources"))
        self.common = ExprEdit(diff_values=self._diff_values)
        self.common.setPlaceholderText("z.B. 2500 oder 2500 * diff / 10")
        self.rare = ExprEdit(diff_values=self._diff_values)
        self.rare.setPlaceholderText("z.B. 1000 oder ceil(1000 * diff / 10)")
        self.food = ExprEdit(diff_values=self._diff_values)
        # Startpunkt (editor#60): einer der Startpunkte der Karte oder ein eigener.
        # EN: start point: one of the map's start points or an own one.
        self.start = QComboBox()
        self.start.setToolTip(tr("players.start_tip"))
        start_pick = QPushButton(tr("players.start_pick"))
        start_pick.setToolTip(tr("players.start_pick_tip"))
        start_pick.clicked.connect(self._pick_start)
        self.start_pick = start_pick
        start_row = QWidget(); sr = QHBoxLayout(start_row); sr.setContentsMargins(0, 0, 0, 0)
        sr.addWidget(self.start, 1); sr.addWidget(start_pick)
        # op2-ki (eigenes Projekt): nur fuer KI-Spieler, nur wenn config.ini sie kennt
        # EN: op2-ki (separate project): AI players only, only when config.ini knows it
        self._op2ki_present = appconfig.op2ki_files() is not None
        self.op2ki = QCheckBox(tr("players.op2ki"))
        self.op2ki.setToolTip(tr("players.op2ki_tip") if self._op2ki_present else tr("players.op2ki_aus"))
        self.op2ki_rolle = QComboBox()
        self.op2ki_rolle.addItems([tr(f"players.op2ki_rolle_{i}") for i in range(4)])
        self.op2ki_x = QSpinBox(); self.op2ki_x.setRange(-1, 1023); self.op2ki_x.setSpecialValueText(tr("players.op2ki_mitte"))
        self.op2ki_y = QSpinBox(); self.op2ki_y.setRange(-1, 1023); self.op2ki_y.setSpecialValueText(tr("players.op2ki_mitte"))
        op2ki_place = QWidget(); kr = QHBoxLayout(op2ki_place); kr.setContentsMargins(0, 0, 0, 0)
        kr.addWidget(QLabel("X")); kr.addWidget(self.op2ki_x); kr.addWidget(QLabel("Y")); kr.addWidget(self.op2ki_y)
        kr.addStretch(1)
        self.op2ki_startbasis = QCheckBox(tr("players.op2ki_startbasis"))
        self.op2ki_startbasis.setToolTip(tr("players.op2ki_startbasis_tip"))
        self.op2ki_parameter = QPlainTextEdit()
        self.op2ki_parameter.setToolTip(tr("players.op2ki_parameter_tip"))
        self.op2ki_parameter.setPlaceholderText("zbWache=6")
        self.op2ki_parameter.setMaximumHeight(70)

        # Forschungen: Auswahl per Name + "Tech hinzufügen" + Liste
        # EN: Researches: selection by name + "Add tech" + list
        self.tech_avail = QComboBox()
        add_tech = QPushButton(tr("players.add_tech"))
        add_tech.clicked.connect(self._add_tech)
        tech_add_row = QWidget(); tar = QHBoxLayout(tech_add_row); tar.setContentsMargins(0, 0, 0, 0)
        tar.addWidget(self.tech_avail, 1); tar.addWidget(add_tech)
        self.research_list = QListWidget()
        self.research_list.setMaximumHeight(110)
        rm_tech = QPushButton(tr("players.remove_research"))
        rm_tech.clicked.connect(self._remove_tech)

        form = QFormLayout()
        form.addRow(tr("players.colony"), self.colony)
        form.addRow(tr("players.type"), self.ptype)
        form.addRow(tr("players.tech_level"), self.tech)
        form.addRow(tr("players.start"), start_row)
        form.addRow(self.init_res)
        form.addRow(self.set_pop)
        form.addRow(tr("players.workers"), self.workers)
        form.addRow(tr("players.scientists"), self.scientists)
        form.addRow(tr("players.kids"), self.kids)
        form.addRow(self.set_res)
        form.addRow(tr("players.common_ore"), self.common)
        form.addRow(tr("players.rare_ore"), self.rare)
        form.addRow(tr("players.food"), self.food)
        form.addRow(self.op2ki)
        form.addRow(tr("players.op2ki_rolle"), self.op2ki_rolle)
        form.addRow(tr("players.op2ki_basis"), op2ki_place)
        form.addRow(self.op2ki_startbasis)
        form.addRow(tr("players.op2ki_parameter"), self.op2ki_parameter)
        form.addRow(tr("players.research"), tech_add_row)
        form.addRow(tr("players.pre_researched"), self.research_list)
        form.addRow("", rm_tech)

        # bei jeder Aenderung in den aktuellen Spieler schreiben
        # EN: on every change, write into the current player
        for w in (self.colony, self.ptype, self.op2ki_rolle, self.start):
            w.currentIndexChanged.connect(self._store_current)
        for w in (self.op2ki_x, self.op2ki_y):
            w.valueChanged.connect(self._store_current)
        self.op2ki_parameter.textChanged.connect(self._store_current)
        for w in (self.workers, self.scientists, self.kids):
            w.valueChanged.connect(self._store_current)
        for w in (self.common, self.rare, self.food):
            w.valueChanged.connect(self._store_current)
        for w in (self.init_res, self.set_pop, self.set_res, self.op2ki, self.op2ki_startbasis):
            w.toggled.connect(self._store_current)
        # Tech-Level beeinflusst auch die verfuegbaren Forschungen
        # EN: the tech level also affects the available researches
        self.tech.valueChanged.connect(self._on_tech_level_changed)

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(self.accept); btns.rejected.connect(self.reject)

        body = QHBoxLayout(); body.addLayout(left, 1); body.addLayout(form, 2)
        root = QVBoxLayout(self); root.addLayout(body); root.addWidget(btns)

        self.plist.currentRowChanged.connect(self._on_select)
        self._refresh_list()
        first = max(0, min(int(start_index or 0), len(self.players) - 1))
        self._idx = first
        self.plist.setCurrentRow(first)
        # setCurrentRow(0) is a no-op if Qt already auto-selected row 0 while
        # refreshing the list, so currentRowChanged never fires -- load
        # explicitly to make sure the form always reflects player 0.
        self._load(first)

    def _fill_start(self, p):
        """Auswahl des Startpunkts fuer Spieler `p` fuellen: keiner, S1..Sn
        (mit Hinweis, welcher andere Spieler ihn schon hat) und ggf. ein
        eigener Punkt, der zu keinem Startpunkt der Karte passt.

        EN: fill the start point choice: none, S1..Sn (noting which other
        player already has it) and an own point matching no map start."""
        own = None
        if getattr(p, "start_x", -1) >= 0 and getattr(p, "start_y", -1) >= 0:
            own = (int(p.start_x), int(p.start_y))
        self.start.blockSignals(True)
        self.start.clear()
        self.start.addItem(tr("players.start_none"), "")
        for n, (x, y) in enumerate(self.spawn_points, start=1):
            text = tr("players.start_spawn", n=n, x=x, y=y)
            others = [str(i) for i, q in enumerate(self.players)
                      if q is not p and (getattr(q, "start_x", -1), getattr(q, "start_y", -1)) == (x, y)]
            if others:
                text += "  " + tr("players.start_used", players=", ".join(others))
            self.start.addItem(text, f"{x},{y}")
        if own is not None and own not in self.spawn_points:
            self.start.addItem(tr("players.start_own", x=own[0], y=own[1]), f"{own[0]},{own[1]}")
        idx = self.start.findData(f"{own[0]},{own[1]}") if own is not None else 0
        self.start.setCurrentIndex(max(0, idx))
        self.start.blockSignals(False)

    def _start_value(self):
        """Gewaehlter Startpunkt (x, y) oder None. EN: chosen start point or None."""
        s = self.start.currentData() or ""
        if "," not in s:
            return None
        x, y = s.split(",", 1)
        return int(x), int(y)

    def _pick_start(self):
        """Startpunkt auf der Karte setzen: Dialog schliessen, das Fenster
        uebernimmt die Spieler, laesst einen Punkt anklicken und oeffnet den
        Dialog danach wieder.

        EN: set the start point on the map: close the dialog; the window takes
        the players, lets you click a point and reopens the dialog."""
        self._store_current()
        self.pick_player = self._idx
        self.done(self.PICK_START)

    def _label(self, i, p):
        return tr("players.list_label",
                  i=i,
                  colony=("Eden" if p.colony == Colony.Eden else "Plymouth"),
                  type=(tr("players.human") if p.is_human else tr("players.ai")),
                  tech=p.tech_level)

    def _refresh_list(self):
        self.plist.blockSignals(True)
        cur = self.plist.currentRow()
        self.plist.clear()
        for i, p in enumerate(self.players):
            self.plist.addItem(self._label(i, p))
        self.plist.setCurrentRow(min(max(cur, 0), len(self.players) - 1))
        self.plist.blockSignals(False)

    def _on_select(self, row):
        if row < 0:
            return
        self._idx = row
        self._load(row)

    def _load(self, i):
        p = self.players[i]
        self._loading = True
        self.colony.setCurrentText("Eden" if p.colony == Colony.Eden else "Plymouth")
        self.ptype.setCurrentIndex(0 if p.is_human else 1)
        self.tech.setValue(p.tech_level)
        self._fill_start(p)
        self.init_res.setChecked(p.init_resources)
        self.set_pop.setChecked(p.workers is not None or p.scientists is not None or p.kids is not None)
        self.workers.setValue(p.workers or 0)
        self.scientists.setValue(p.scientists or 0)
        self.kids.setValue(p.kids or 0)
        self.set_res.setChecked(p.common_ore is not None or p.rare_ore is not None or p.food is not None)
        self.common.setValue(p.common_ore if p.common_ore is not None else 0)
        self.rare.setValue(p.rare_ore if p.rare_ore is not None else 0)
        self.food.setValue(p.food if p.food is not None else 0)
        self.op2ki.setChecked(bool(getattr(p, "op2ki", False)))
        self.op2ki_rolle.setCurrentIndex(max(0, min(3, int(getattr(p, "op2ki_rolle", 2)))))
        self.op2ki_x.setValue(int(getattr(p, "op2ki_x", -1)))
        self.op2ki_y.setValue(int(getattr(p, "op2ki_y", -1)))
        self.op2ki_startbasis.setChecked(bool(getattr(p, "op2ki_startbasis", True)))
        self.op2ki_parameter.setPlainText(getattr(p, "op2ki_parameter", "") or "")
        self._op2ki_release()
        self._loading = False
        self._refresh_tech_avail(p.tech_level)
        self._refresh_research_list()

    def _store_current(self):
        if self._loading or not (0 <= self._idx < len(self.players)):
            return
        # Forschungen werden separat (Hinzufügen/Entfernen) verwaltet -> uebernehmen.
        # EN: researches are managed separately (add/remove) -> carry them over.
        researches = list(self.players[self._idx].researches)
        start = self._start_value()
        p = PlayerSpec(
            colony=Colony.Eden if self.colony.currentText() == "Eden" else Colony.Plymouth,
            is_human=(self.ptype.currentIndex() == 0),
            tech_level=self.tech.value(),
            init_resources=self.init_res.isChecked(),
            workers=self.workers.value() if self.set_pop.isChecked() else None,
            scientists=self.scientists.value() if self.set_pop.isChecked() else None,
            kids=self.kids.value() if self.set_pop.isChecked() else None,
            common_ore=self.common.value() if self.set_res.isChecked() else None,  # int | str
            rare_ore=self.rare.value() if self.set_res.isChecked() else None,
            food=self.food.value() if self.set_res.isChecked() else None,
            researches=researches,
            op2ki=self.op2ki.isChecked() and self.ptype.currentIndex() == 1,
            op2ki_rolle=self.op2ki_rolle.currentIndex(),
            op2ki_x=self.op2ki_x.value(),
            op2ki_y=self.op2ki_y.value(),
            op2ki_startbasis=self.op2ki_startbasis.isChecked(),
            op2ki_parameter=self.op2ki_parameter.toPlainText(),
            start_x=int(start[0]) if start else -1,
            start_y=int(start[1]) if start else -1,
        )
        self.players[self._idx] = p
        self._op2ki_release()
        item = self.plist.item(self._idx)
        if item:
            item.setText(self._label(self._idx, p))

    def _op2ki_release(self):
        """op2-ki nur fuer KI-Spieler und nur, wenn ihr Ordner eingerichtet ist (ein
        schon gesetzter Haken bleibt sichtbar); ihre Felder nur mit Haken.

        EN: op2-ki only for AI players and only when its folder is set up (an
        already set tick stays visible); its fields only when ticked."""
        ai = self.ptype.currentIndex() == 1
        self.op2ki.setEnabled(ai and (self._op2ki_present or self.op2ki.isChecked()))
        on_ = ai and self.op2ki.isChecked()
        for w in (self.op2ki_rolle, self.op2ki_startbasis, self.op2ki_parameter):
            w.setEnabled(on_)
        # Mit Startpunkt ist er der Startplatz der KI; X/Y gelten dann nicht.
        # EN: with a start point it is the AI's start place; X/Y do not apply.
        has_start = self._start_value() is not None
        for w in (self.op2ki_x, self.op2ki_y):
            w.setEnabled(on_ and not has_start)
            w.setToolTip(tr("players.op2ki_basis_start") if has_start else "")

    def _on_tech_level_changed(self):
        if self._loading or not (0 <= self._idx < len(self.players)):
            return
        self._store_current()  # uebernimmt neues Tech-Level
        # EN: applies the new tech level
        lvl = self.players[self._idx].tech_level
        # Bereits durch das Tech-Level abgedeckte Forschungen entfernen.
        # EN: Remove researches that are already covered by the tech level.
        self.players[self._idx].researches = [
            t for t in self.players[self._idx].researches if t > lvl * 1000]
        self._refresh_tech_avail(lvl)
        self._refresh_research_list()

    def _refresh_tech_avail(self, tech_level: int):
        """Verfuegbare Techs = die NICHT schon durch das Tech-Level vergeben sind.

        EN: Available techs = those NOT already granted by the tech level.
        """
        self.tech_avail.clear()
        threshold = tech_level * 1000
        already = set(self.players[self._idx].researches) if 0 <= self._idx < len(self.players) else set()
        for tid, name in self.all_techs:
            if tid <= threshold or tid in already or name == "NOT AVAILABLE":
                continue
            self.tech_avail.addItem(f"{name}  ({tid})", tid)

    def _refresh_research_list(self):
        self.research_list.clear()
        if not (0 <= self._idx < len(self.players)):
            return
        for tid in self.players[self._idx].researches:
            name = self.tech_names.get(tid, "?")
            it = QListWidgetItem(f"{name}  ({tid})")
            it.setData(Qt.UserRole, tid)
            self.research_list.addItem(it)

    def _add_tech(self):
        tid = self.tech_avail.currentData()
        if tid is None or not (0 <= self._idx < len(self.players)):
            return
        p = self.players[self._idx]
        if tid not in p.researches:
            p.researches.append(tid)
            p.researches.sort()
        self._refresh_tech_avail(p.tech_level)
        self._refresh_research_list()

    def _remove_tech(self):
        it = self.research_list.currentItem()
        if it is None or not (0 <= self._idx < len(self.players)):
            return
        tid = it.data(Qt.UserRole)
        p = self.players[self._idx]
        if tid in p.researches:
            p.researches.remove(tid)
        self._refresh_tech_avail(p.tech_level)
        self._refresh_research_list()

    def _add(self):
        self.players.append(PlayerSpec())
        self._refresh_list()
        self.plist.setCurrentRow(len(self.players) - 1)

    def _remove(self):
        if len(self.players) <= 1:
            return
        del self.players[self._idx]
        self._idx = max(0, self._idx - 1)
        self._refresh_list()
        self.plist.setCurrentRow(self._idx)



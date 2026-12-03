"""Unterformular der Aktion "op2-ki-Befehl": Drehbuch-Phase, Angriff, Verteidigung, neue Basis, Drehbuch beenden,
freier Befehl.

Die Daten liegen als dict in TriggerAction.op2ki (Aufbau: codegen/codegen_op2ki.py); daraus baut der Codegen den
Befehlstext fuer op2ki::befehl. Orte und Bereiche lassen sich auf der Karte waehlen (ctx["on_punkt_pick"]).

Sub-form of the "op2-ki command" action: script phase, attack, defence, new base, end script, free command.
"""
from __future__ import annotations

from PySide6.QtWidgets import QStackedWidget

from ..common import *
from .action_form import DictTarget

import codegen_op2ki

# Reihenfolge = Seiten im QStackedWidget
KINDS = ["phase", "angriff", "verteidigung", "basis", "drehbuchAus", "befehl"]
PURPOSES = codegen_op2ki.PURPOSES
TARGETS = ["basis", "spieler", "punkt", "schwaechste"]
ATTACK_KINDS = ["basis", "ziel", "ueberfall", "halten"]
TROOPS = ["auto", "beste", "liste", "vorhanden"]


class UnitsTable(QWidget):
    """Liste "Typ / Waffe / Anzahl" (Fahrzeuge) -- mit Hinzufuegen/Entfernen.

    List "type / weapon / count" with add/remove."""
    changed = Signal()

    def __init__(self, with_weapon=True):
        super().__init__()
        self._with_weapon = with_weapon
        self.tab = QTableWidget(0, 3 if with_weapon else 2)
        head_ = [tr("op2ki_form.col_typ")] + ([tr("op2ki_form.col_waffe")] if with_weapon else []) + [tr("op2ki_form.col_anzahl")]
        self.tab.setHorizontalHeaderLabels(head_)
        self.tab.horizontalHeader().setStretchLastSection(True)
        self.tab.verticalHeader().setVisible(False)
        self.tab.setMaximumHeight(120)
        plus = QPushButton("+"); plus.setFixedWidth(28); plus.clicked.connect(lambda: (self._line({}), self.changed.emit()))
        minus = QPushButton("−"); minus.setFixedWidth(28); minus.clicked.connect(self._path)
        button_list = QHBoxLayout(); button_list.addWidget(plus); button_list.addWidget(minus); button_list.addStretch(1)
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.addWidget(self.tab); lay.addLayout(button_list)

    def _line(self, e: dict):
        r = self.tab.rowCount(); self.tab.insertRow(r)
        type_name = QComboBox()
        for d, m in VEHICLE_UNITS:
            type_name.addItem(d, m)
        i = type_name.findData(e.get("typ", "mapLynx")); type_name.setCurrentIndex(max(i, 0))
        type_name.currentIndexChanged.connect(self.changed)
        self.tab.setCellWidget(r, 0, type_name)
        sp = 1
        if self._with_weapon:
            w = QComboBox()
            for d, m in WEAPONS:
                w.addItem(d, m)
            i = w.findData(e.get("waffe", "mapNone")); w.setCurrentIndex(max(i, 0))
            w.currentIndexChanged.connect(self.changed)
            self.tab.setCellWidget(r, 1, w); sp = 2
        n = QSpinBox(); n.setRange(1, 64); n.setValue(int(e.get("n", 1) or 1)); n.valueChanged.connect(self.changed)
        self.tab.setCellWidget(r, sp, n)

    def _path(self):
        r = self.tab.currentRow()
        if r < 0:
            r = self.tab.rowCount() - 1
        if r >= 0:
            self.tab.removeRow(r); self.changed.emit()

    def load_data(self, item_list):
        self.tab.setRowCount(0)
        for e in item_list or []:
            self._line(e)

    def data_(self) -> list:
        out = []
        for r in range(self.tab.rowCount()):
            e = {"typ": self.tab.cellWidget(r, 0).currentData()}
            if self._with_weapon:
                e["waffe"] = self.tab.cellWidget(r, 1).currentData()
            e["n"] = self.tab.cellWidget(r, 2 if self._with_weapon else 1).value()
            out.append(e)
        return out


class Op2kiActionForm(QWidget):
    """Formular fuer TriggerAction.op2ki."""
    changed = Signal()

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx if isinstance(ctx, dict) else {}
        self._cur_action = None
        self._d: dict = {}
        self._loading = False
        self.player_ = QSpinBox(); self.player_.setRange(0, 6); self.player_.setValue(1)
        self.kind_name = QComboBox()
        for a in KINDS:
            self.kind_name.addItem(tr(f"op2ki_form.art_{a}"), a)
        self.stack_ = QStackedWidget()
        self.stack_.addWidget(self._side_phase())
        self.stack_.addWidget(self._side_attack())
        self.stack_.addWidget(self._side_defense())
        self.stack_.addWidget(self._side_base())
        hint = QLabel(tr("op2ki_form.drehbuch_aus_hinweis")); hint.setWordWrap(True)
        self.stack_.addWidget(hint)
        self.stack_.addWidget(self._side_command())
        form = QFormLayout(); form.setContentsMargins(0, 0, 0, 0)
        form.addRow(tr("op2ki_form.spieler"), self.player_)
        form.addRow(tr("op2ki_form.art"), self.kind_name)
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.addLayout(form); lay.addWidget(self.stack_)
        self.player_.valueChanged.connect(self._changed)
        self.kind_name.currentIndexChanged.connect(lambda: (self.stack_.setCurrentIndex(self.kind_name.currentIndex()), self._changed()))

    # ---------------------------------------------------------------------------------------------- Seiten
    def _side_phase(self):
        w = QWidget(); f = QFormLayout(w); f.setContentsMargins(0, 0, 0, 0)
        self.ph_id = QSpinBox(); self.ph_id.setRange(1, 99); self.ph_id.valueChanged.connect(self._changed)
        self.ph_reason = QCheckBox(tr("op2ki_form.grund")); self.ph_reason.setChecked(True); self.ph_reason.setToolTip(tr("op2ki_form.grund_tip"))
        self.ph_row = QCheckBox(tr("op2ki_form.reihe")); self.ph_row.setToolTip(tr("op2ki_form.reihe_tip"))
        for c in (self.ph_reason, self.ph_row):
            c.toggled.connect(self._changed)
        # Bauliste: Typ, Anzahl, Ort (X, Y, Umkreis; X = -1 ohne Ort)
        self.construction = QTableWidget(0, 5)
        self.construction.setHorizontalHeaderLabels([tr("op2ki_form.col_typ"), tr("op2ki_form.col_anzahl"), "X", "Y", tr("op2ki_form.col_umkreis")])
        self.construction.horizontalHeader().setStretchLastSection(True); self.construction.verticalHeader().setVisible(False); self.construction.setMaximumHeight(140)
        plus = QPushButton("+"); plus.setFixedWidth(28); plus.clicked.connect(lambda: (self._build_line({}), self._changed()))
        minus = QPushButton("−"); minus.setFixedWidth(28); minus.clicked.connect(self._build_path)
        place = QPushButton(tr("op2ki_form.ort_waehlen")); place.clicked.connect(self._build_place)
        k = QHBoxLayout(); k.addWidget(plus); k.addWidget(minus); k.addWidget(place); k.addStretch(1)
        construction = QWidget(); bl = QVBoxLayout(construction); bl.setContentsMargins(0, 0, 0, 0); bl.addWidget(self.construction); bl.addLayout(k)
        # Forschung: Auswahl nach Namen + Liste
        self.techs = load_techs(TECHS_DIR / "multitek.txt")
        self.tech_choice = QComboBox()
        for tid, nm in self.techs:
            if nm != "NOT AVAILABLE":
                self.tech_choice.addItem(f"{nm}  ({tid})", tid)
        tplus = QPushButton(tr("op2ki_form.tech_dazu")); tplus.clicked.connect(self._tech_extra)
        tminus = QPushButton("−"); tminus.setFixedWidth(28); tminus.clicked.connect(self._tech_path)
        self.tech_list = QListWidget(); self.tech_list.setMaximumHeight(90)
        tk = QHBoxLayout(); tk.addWidget(self.tech_choice, 1); tk.addWidget(tplus); tk.addWidget(tminus)
        fo = QWidget(); fl = QVBoxLayout(fo); fl.setContentsMargins(0, 0, 0, 0); fl.addLayout(tk); fl.addWidget(self.tech_list)
        self.ph_fz = UnitsTable(); self.ph_fz.changed.connect(self._changed)
        f.addRow(tr("op2ki_form.phase_nr"), self.ph_id)
        f.addRow("", self.ph_reason); f.addRow("", self.ph_row)
        f.addRow(tr("op2ki_form.bauen"), construction)
        f.addRow(tr("op2ki_form.forschen"), fo)
        f.addRow(tr("op2ki_form.fahrzeuge"), self.ph_fz)
        return w

    def _side_attack(self):
        w = QWidget(); f = QFormLayout(w); f.setContentsMargins(0, 0, 0, 0)
        self.attack_target = QComboBox()
        for z in TARGETS:
            self.attack_target.addItem(tr(f"op2ki_form.ziel_{z}"), z)
        self.attack_target_player = QSpinBox(); self.attack_target_player.setRange(0, 6)
        self.attack_x = QSpinBox(); self.attack_x.setRange(0, 1023); self.attack_y = QSpinBox(); self.attack_y.setRange(0, 1023)
        pick = QPushButton(tr("op2ki_form.ort_waehlen")); pick.clicked.connect(self._attack_place)
        place = QWidget(); ol = QHBoxLayout(place); ol.setContentsMargins(0, 0, 0, 0)
        ol.addWidget(QLabel("X")); ol.addWidget(self.attack_x); ol.addWidget(QLabel("Y")); ol.addWidget(self.attack_y); ol.addWidget(pick); ol.addStretch(1)
        self.attack_kind_combo = QComboBox()
        for a in ATTACK_KINDS:
            self.attack_kind_combo.addItem(tr(f"op2ki_form.angriffsart_{a}"), a)
        self.attack_parallel = QCheckBox(tr("op2ki_form.parallel")); self.attack_parallel.setToolTip(tr("op2ki_form.parallel_tip"))
        self.attack_emp = QComboBox()
        for e in ("", "an", "aus"):
            self.attack_emp.addItem(tr(f"op2ki_form.emp_{e or 'selbst'}"), e)
        self.attack_troop = QComboBox()
        for t in TROOPS:
            self.attack_troop.addItem(tr(f"op2ki_form.truppe_{t}"), t)
        self.attack_count = QSpinBox(); self.attack_count.setRange(1, 64); self.attack_count.setValue(8)
        self.attack_units = UnitsTable(); self.attack_units.changed.connect(self._changed)
        self.attack_retreat = QSpinBox(); self.attack_retreat.setRange(0, 95); self.attack_retreat.setSuffix(" %"); self.attack_retreat.setToolTip(tr("op2ki_form.rueckzug_tip"))
        self.attack_deadline = QSpinBox(); self.attack_deadline.setRange(0, 200000); self.attack_deadline.setSingleStep(1000); self.attack_deadline.setValue(20000); self.attack_deadline.setToolTip(tr("op2ki_form.frist_tip"))
        for c in (self.attack_target, self.attack_kind_combo, self.attack_emp, self.attack_troop):
            c.currentIndexChanged.connect(self._changed)
        for s in (self.attack_target_player, self.attack_x, self.attack_y, self.attack_count, self.attack_retreat, self.attack_deadline):
            s.valueChanged.connect(self._changed)
        self.attack_parallel.toggled.connect(self._changed)
        f.addRow(tr("op2ki_form.ziel"), self.attack_target)
        f.addRow(tr("op2ki_form.zielspieler"), self.attack_target_player)
        f.addRow(tr("op2ki_form.ort"), place)
        f.addRow(tr("op2ki_form.angriffsart"), self.attack_kind_combo)
        f.addRow("", self.attack_parallel)
        f.addRow(tr("op2ki_form.emp"), self.attack_emp)
        f.addRow(tr("op2ki_form.truppe"), self.attack_troop)
        f.addRow(tr("op2ki_form.anzahl"), self.attack_count)
        f.addRow(tr("op2ki_form.einheiten"), self.attack_units)
        f.addRow(tr("op2ki_form.rueckzug"), self.attack_retreat)
        f.addRow(tr("op2ki_form.frist"), self.attack_deadline)
        self._attack_form = f
        return w

    def _side_defense(self):
        w = QWidget(); f = QFormLayout(w); f.setContentsMargins(0, 0, 0, 0)
        self.ve_troop = QComboBox()
        for t in TROOPS[:3]:
            self.ve_troop.addItem(tr(f"op2ki_form.truppe_{t}"), t)
        self.ve_count = QSpinBox(); self.ve_count.setRange(0, 64); self.ve_count.setValue(6)
        self.ve_units = UnitsTable(); self.ve_units.changed.connect(self._changed)
        self.ve_area = QLabel()
        pick = QPushButton(tr("op2ki_form.bereich_waehlen")); pick.clicked.connect(self._vert_area)
        path = QPushButton(tr("op2ki_form.bereich_weg")); path.clicked.connect(lambda: (self._d.__setitem__("bereich", {}), self._area_text(), self._changed()))
        be = QWidget(); bl = QHBoxLayout(be); bl.setContentsMargins(0, 0, 0, 0); bl.addWidget(self.ve_area, 1); bl.addWidget(pick); bl.addWidget(path)
        self.ve_tower = QComboBox(); self.ve_tower.addItem(tr("op2ki_form.turm_selbst"), "")
        for d, m in WEAPONS:
            if m != "mapNone":
                self.ve_tower.addItem(d, m)
        self.ve_patr = QComboBox()
        for e in ("", "an", "aus"):
            self.ve_patr.addItem(tr(f"op2ki_form.patr_{e or 'selbst'}"), e)
        for c in (self.ve_troop, self.ve_tower, self.ve_patr):
            c.currentIndexChanged.connect(self._changed)
        self.ve_count.valueChanged.connect(self._changed)
        f.addRow(tr("op2ki_form.truppe"), self.ve_troop)
        f.addRow(tr("op2ki_form.anzahl"), self.ve_count)
        f.addRow(tr("op2ki_form.einheiten"), self.ve_units)
        f.addRow(tr("op2ki_form.bereich"), be)
        f.addRow(tr("op2ki_form.turm"), self.ve_tower)
        f.addRow(tr("op2ki_form.patrouille"), self.ve_patr)
        return w

    def _side_base(self):
        """Neue Basis: Ort (Klick oder X/Y), optional Zweck und Erz-Bake. Ausbau entscheidet die KI."""
        w = QWidget(); f = QFormLayout(w); f.setContentsMargins(0, 0, 0, 0)
        self.ba_x = QSpinBox(); self.ba_x.setRange(0, 1023); self.ba_y = QSpinBox(); self.ba_y.setRange(0, 1023)
        pick = QPushButton(tr("op2ki_form.ort_waehlen")); pick.clicked.connect(self._base_place)
        place = QWidget(); ol = QHBoxLayout(place); ol.setContentsMargins(0, 0, 0, 0)
        ol.addWidget(QLabel("X")); ol.addWidget(self.ba_x); ol.addWidget(QLabel("Y")); ol.addWidget(self.ba_y); ol.addWidget(pick); ol.addStretch(1)
        self.ba_purpose = QComboBox()
        for z in PURPOSES:
            self.ba_purpose.addItem(tr(f"op2ki_form.zweck_{z or 'ki'}"), z)
        self.ba_purpose.setToolTip(tr("op2ki_form.zweck_tip"))
        # Bake: -1 = ohne (Sonderwert "–" wie bei der Bauliste)
        self.ba_bx = QSpinBox(); self.ba_bx.setRange(-1, 1023); self.ba_bx.setSpecialValueText("–"); self.ba_bx.setValue(-1)
        self.ba_by = QSpinBox(); self.ba_by.setRange(-1, 1023); self.ba_by.setSpecialValueText("–"); self.ba_by.setValue(-1)
        bpick = QPushButton(tr("op2ki_form.bake_waehlen")); bpick.clicked.connect(self._base_beacon)
        bweg = QPushButton(tr("op2ki_form.bereich_weg")); bweg.clicked.connect(lambda: (self.ba_bx.setValue(-1), self.ba_by.setValue(-1)))
        beacon = QWidget(); bl = QHBoxLayout(beacon); bl.setContentsMargins(0, 0, 0, 0)
        bl.addWidget(QLabel("X")); bl.addWidget(self.ba_bx); bl.addWidget(QLabel("Y")); bl.addWidget(self.ba_by)
        bl.addWidget(bpick); bl.addWidget(bweg); bl.addStretch(1)
        beacon.setToolTip(tr("op2ki_form.bake_tip"))
        for s in (self.ba_x, self.ba_y, self.ba_bx, self.ba_by):
            s.valueChanged.connect(self._changed)
        self.ba_purpose.currentIndexChanged.connect(self._changed)
        info = QLabel(tr("op2ki_form.basis_hinweis")); info.setWordWrap(True)
        f.addRow(tr("op2ki_form.ort"), place)
        f.addRow(tr("op2ki_form.zweck"), self.ba_purpose)
        f.addRow(tr("op2ki_form.bake"), beacon)
        f.addRow(info)
        return w

    def _side_command(self):
        """Freier Befehl; bei altem aussenposten= ein Hinweis mit Umstellen auf "Neue Basis"."""
        w = QWidget(); lay = QVBoxLayout(w); lay.setContentsMargins(0, 0, 0, 0)
        self.text = QPlainTextEdit(); self.text.setPlaceholderText("rolle=2\nzbWache=6\nbasis=10,20,front")
        self.text.setMaximumHeight(90); self.text.textChanged.connect(self._changed)
        self.old_hint = QLabel(); self.old_hint.setWordWrap(True)
        self.old_button = QPushButton(tr("op2ki_form.alt_umstellen")); self.old_button.clicked.connect(self._old_switch)
        self.old_box = QWidget(); al = QVBoxLayout(self.old_box); al.setContentsMargins(0, 0, 0, 0)
        al.addWidget(self.old_hint); al.addWidget(self.old_button)
        self.old_box.setVisible(False)
        lay.addWidget(self.text); lay.addWidget(self.old_box); lay.addStretch(1)
        return w

    def _old_check(self):
        """Hinweis fuer alte Missionen: aussenposten=x,y,groesse wird als "neue Basis" gelesen, Groesse ignoriert."""
        text = self.text.toPlainText()
        old_value = codegen_op2ki.has_outpost(text)
        self.old_box.setVisible(old_value)
        if old_value:
            new_value = codegen_op2ki.outpost_old(text)
            self.old_hint.setText(tr("op2ki_form.alt_hinweis") + ("" if new_value else "\n" + tr("op2ki_form.alt_nicht_allein")))
            self.old_button.setVisible(new_value is not None)

    def _old_switch(self):
        new_value = codegen_op2ki.outpost_old(self.text.toPlainText())
        if not new_value or self._cur_action is None:
            return
        new_value["spieler"] = self.player_.value()
        self._d.clear(); self._d.update(new_value)
        self.load_data(self._cur_action)
        self.changed.emit()

    # ---------------------------------------------------------------------------------------------- Bauliste/Forschung
    def _build_line(self, b: dict):
        r = self.construction.rowCount(); self.construction.insertRow(r)
        type_name = QComboBox()
        for d, m, _ in STRUCTURES:
            type_name.addItem(d, m)
        i = type_name.findData(b.get("typ", "mapTokamak")); type_name.setCurrentIndex(max(i, 0))
        type_name.currentIndexChanged.connect(self._changed)
        self.construction.setCellWidget(r, 0, type_name)
        for sp, (lo, hi, std) in enumerate([(1, 99, b.get("n", 1)), (-1, 1023, b.get("x", -1)), (-1, 1023, b.get("y", -1)), (1, 40, b.get("r", 6))], start=1):
            s = QSpinBox(); s.setRange(lo, hi); s.setValue(int(std))
            if sp in (2, 3):
                s.setSpecialValueText("–")
            s.valueChanged.connect(self._changed)
            self.construction.setCellWidget(r, sp, s)

    def _build_path(self):
        r = self.construction.currentRow()
        if r < 0:
            r = self.construction.rowCount() - 1
        if r >= 0:
            self.construction.removeRow(r); self._changed()

    def _build_data(self) -> list:
        return [{"typ": self.construction.cellWidget(r, 0).currentData(), "n": self.construction.cellWidget(r, 1).value(),
                 "x": self.construction.cellWidget(r, 2).value(), "y": self.construction.cellWidget(r, 3).value(),
                 "r": self.construction.cellWidget(r, 4).value()} for r in range(self.construction.rowCount())]

    def _tech_extra(self):
        tid = self.tech_choice.currentData()
        if tid is None or tid in self._tech_ids():
            return
        it = QListWidgetItem(self.tech_choice.currentText()); it.setData(Qt.UserRole, tid)
        self.tech_list.addItem(it); self._changed()

    def _tech_path(self):
        r = self.tech_list.currentRow()
        if r >= 0:
            self.tech_list.takeItem(r); self._changed()

    def _tech_ids(self) -> list:
        return [self.tech_list.item(i).data(Qt.UserRole) for i in range(self.tech_list.count())]

    # ---------------------------------------------------------------------------------------------- Karte
    def _pick(self, target_: dict, mode_: str):
        """ziel muss in self._d haengen (vorher _geaendert(), sonst ersetzt das naechste Speichern es)."""
        cb = self.ctx.get("on_punkt_pick")
        if callable(cb):
            # Ohne eigenes `danach`: die Aktionskarten werden neu aufgebaut und laden aktion.op2ki frisch.
            cb(DictTarget(target_), mode_, None, self._cur_action)

    def _build_place(self):
        r = self.construction.currentRow()
        if r < 0:
            return
        self._changed()
        self._pick(self._d["bauen"][r], "point")

    def _attack_place(self):
        self._changed()
        self._pick(self._d, "point")

    def _base_place(self):
        self._changed()
        self._pick(self._d, "point")

    def _base_beacon(self):
        """Bake per Klick: Pick schreibt x/y in ein Hilfs-dict, das in bake_x/bake_y umgesetzt wird."""
        self._changed()
        # leer anlegen: nur ein echter Klick setzt x/y (Abbruch laesst die Bake, wie sie war)
        self._d["bake"] = b = {}
        self._pick(b, "point")

    def _vert_area(self):
        self._changed()
        self._d["bereich"] = b = dict(self._d.get("bereich") or {})
        self._pick(b, "rect")

    def _area_text(self):
        b = self._d.get("bereich") or {}
        if int(b.get("width", 0) or 0) > 0:
            self.ve_area.setText(f"{b.get('x', 0)},{b.get('y', 0)}  {b['width']}×{b.get('height', 0)}")
        else:
            self.ve_area.setText(tr("op2ki_form.bereich_keiner"))

    # ---------------------------------------------------------------------------------------------- Laden/Speichern
    def load_data(self, act):
        self._cur_action = act
        self._d = dict(getattr(act, "op2ki", None) or {})
        act.op2ki = self._d
        d = self._d
        self._loading = True
        self.player_.setValue(int(d.get("spieler", 1) or 0))
        i = self.kind_name.findData(d.get("art", "phase")); self.kind_name.setCurrentIndex(max(i, 0)); self.stack_.setCurrentIndex(max(i, 0))
        self.ph_id.setValue(int(d.get("id", 1) or 1))
        self.ph_reason.setChecked(bool(d.get("grund", True))); self.ph_row.setChecked(bool(d.get("reihe", False)))
        self.construction.setRowCount(0)
        for b in d.get("bauen") or []:
            self._build_line(b)
        self.tech_list.clear()
        name_list = dict(self.techs)
        for tid in d.get("forschen") or []:
            it = QListWidgetItem(f"{name_list.get(int(tid), '?')}  ({tid})"); it.setData(Qt.UserRole, int(tid)); self.tech_list.addItem(it)
        self.ph_fz.load_data(d.get("fahrzeuge"))
        for combo, key, std in ((self.attack_target, "ziel", "basis"), (self.attack_kind_combo, "angriffsart", "basis"), (self.attack_emp, "emp", ""),
                                (self.attack_troop, "truppe", "auto"), (self.ve_tower, "turm", ""), (self.ve_patr, "patrouille", "")):
            j = combo.findData(d.get(key, std)); combo.setCurrentIndex(max(j, 0))
        self.attack_target_player.setValue(int(d.get("zielspieler", 0) or 0))
        self.attack_x.setValue(int(d.get("x", 0) or 0)); self.attack_y.setValue(int(d.get("y", 0) or 0))
        self.attack_parallel.setChecked(bool(d.get("parallel", False)))
        self.attack_count.setValue(int(d.get("anzahl", 8) or 8))
        self.attack_units.load_data(d.get("einheiten") if d.get("art") == "angriff" else [])
        self.attack_retreat.setValue(int(d.get("rueckzug", 0) or 0)); self.attack_deadline.setValue(int(d.get("frist", 20000) or 0))
        j = self.ve_troop.findData(d.get("truppe", "auto")); self.ve_troop.setCurrentIndex(max(j, 0))
        self.ve_count.setValue(int(d.get("anzahl", 6) or 0))
        self.ve_units.load_data(d.get("einheiten") if d.get("art") == "verteidigung" else [])
        self._area_text()
        # Neue Basis; ein Karten-Pick der Bake liegt als d["bake"] = {x, y} vor (siehe _basis_bake)
        beacon = d.pop("bake", None)
        if isinstance(beacon, dict) and "x" in beacon and "y" in beacon:
            d["bake_x"], d["bake_y"] = int(beacon["x"]), int(beacon["y"])
        if d.get("art") == "basis":
            self.ba_x.setValue(int(d.get("x", 0) or 0)); self.ba_y.setValue(int(d.get("y", 0) or 0))
        j = self.ba_purpose.findData(d.get("zweck", "") or ""); self.ba_purpose.setCurrentIndex(max(j, 0))
        self.ba_bx.setValue(int(d.get("bake_x", -1) if d.get("bake_x") is not None else -1))
        self.ba_by.setValue(int(d.get("bake_y", -1) if d.get("bake_y") is not None else -1))
        self.text.setPlainText(d.get("text", "") or "")
        self._old_check()
        self._loading = False

    def data_(self) -> dict:
        kind_name = self.kind_name.currentData()
        d: dict = {"spieler": self.player_.value(), "art": kind_name}
        if kind_name == "phase":
            d.update(id=self.ph_id.value(), grund=self.ph_reason.isChecked(), reihe=self.ph_row.isChecked(),
                     do_build=self._build_data(), forschen=self._tech_ids(), fahrzeuge=self.ph_fz.data_())
        elif kind_name == "angriff":
            d.update(ziel=self.attack_target.currentData(), zielspieler=self.attack_target_player.value(), x=self.attack_x.value(), y=self.attack_y.value(),
                     attack_kind=self.attack_kind_combo.currentData(), parallel=self.attack_parallel.isChecked(), emp=self.attack_emp.currentData(),
                     troop=self.attack_troop.currentData(), anzahl=self.attack_count.value(), einheiten=self.attack_units.data_(),
                     retreat=self.attack_retreat.value(), frist=self.attack_deadline.value())
        elif kind_name == "verteidigung":
            d.update(truppe=self.ve_troop.currentData(), anzahl=self.ve_count.value(), einheiten=self.ve_units.data_(),
                     area=dict(self._d.get("bereich") or {}), turm=self.ve_tower.currentData(), patrouille=self.ve_patr.currentData())
        elif kind_name == "basis":
            bx, by = self.ba_bx.value(), self.ba_by.value()
            if bx < 0 or by < 0:
                bx = by = -1
            d.update(x=self.ba_x.value(), y=self.ba_y.value(), zweck=self.ba_purpose.currentData() or "", bake_x=bx, bake_y=by)
        elif kind_name == "befehl":
            d["text"] = self.text.toPlainText()
        return d

    def _changed(self, *_):
        if self._loading:
            return
        if self.kind_name.currentData() == "befehl":
            self._old_check()
        if self._cur_action is not None:
            self._d.clear(); self._d.update(self.data_())
            self._cur_action.op2ki = self._d
        self.changed.emit()

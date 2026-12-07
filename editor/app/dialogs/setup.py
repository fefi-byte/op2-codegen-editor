from __future__ import annotations
from ..common import *


class MissionSetupDialog(QDialog):
    """Globale Mission-Einstellungen: Name, Typ, Techtree, Schwierigkeit, Variablen.

    Global mission settings: name, type, tech tree, difficulty, variables.
    """
    def __init__(self, parent, mission_name: str, mission_type: MissionType,
                 tech_tree: str, diff_setup: DifficultySetup,
                 variables: list[VariableDef],
                 briefing: str = "", campaign: str = "",
                 campaign_mission: int = 1, max_tech_level: int = 12,
                 custom_code: str = "", start_morale: str = ""):
        super().__init__(parent)
        self.setWindowTitle(tr("setup.title"))
        self.resize(560, 580)

        # --- Basisdaten ---
        # Kein Kartenfeld mehr (editor#32): Karten kommen nur ueber das Menue
        # Datei (Karte oeffnen/speichern). Die Auswahlliste fiel bei einer
        # eigenen Karte, die nicht im Spielordner steht, auf ihren ersten
        # Eintrag (Ashes.map) zurueck, und OK lud dann diese Karte.
        # No map field any more: maps are loaded via the File menu only. The
        # combo fell back to its first entry (Ashes.map) for an own map not in
        # the game folder, and OK then replaced the current map with it.
        self.name_edit = QLineEdit(mission_name)
        self.type_combo = QComboBox()
        for mt, label in [
            (MissionType.Colony,               "Colony (-1)"),
            (MissionType.AutoDemo,             "AutoDemo (-2)"),
            (MissionType.Tutorial,             "Tutorial (-3)"),
            (MissionType.MultiLandRush,        "Multi: Land Rush (-4)"),
            (MissionType.MultiSpaceRace,       "Multi: Space Race (-5)"),
            (MissionType.MultiResourceRace,    "Multi: Resource Race (-6)"),
            (MissionType.MultiMidas,           "Multi: Midas (-7)"),
            (MissionType.MultiLastOneStanding, "Multi: Last One Standing (-8)"),
        ]:
            self.type_combo.addItem(label, mt)
        # Kampagnen: positiver missionType, DLL-Name e##/p## (siehe
        # RequiredExports.h) -- als String-Daten neben den Enum-Werten.
        # Campaigns: positive missionType, DLL name e##/p## (see
        # RequiredExports.h) -- string data next to the enum values.
        self.type_combo.addItem(tr("setup.type_campaign_eden"), "campaign_eden")
        self.type_combo.addItem(tr("setup.type_campaign_plymouth"), "campaign_plymouth")
        if campaign:
            want = f"campaign_{campaign}"
            for i in range(self.type_combo.count()):
                if self.type_combo.itemData(i) == want:
                    self.type_combo.setCurrentIndex(i)
                    break
        else:
            for i in range(self.type_combo.count()):
                if self.type_combo.itemData(i) == mission_type:
                    self.type_combo.setCurrentIndex(i)
                    break
        self.campaign_spin = QSpinBox()
        self.campaign_spin.setRange(1, 99)
        self.campaign_spin.setValue(max(1, int(campaign_mission or 1)))
        self.campaign_spin.setToolTip(tr("setup.tooltip_campaign_no"))
        self.maxtech_spin = QSpinBox()
        self.maxtech_spin.setRange(1, 12)
        self.maxtech_spin.setValue(max(1, min(12, int(max_tech_level or 12))))
        self.maxtech_spin.setToolTip(tr("setup.tooltip_max_tech"))
        self.type_combo.currentIndexChanged.connect(self._update_campaign_rows)
        self.tech_edit = QLineEdit(tech_tree)
        # Moral am Start festlegen (editor#61): Standard aus = OP2-Moral
        # schwankt; sonst ForceMoraleX fuer alle Spieler im InitProc.
        # Fix morale at start (editor#61): default off = OP2 morale floats;
        # otherwise ForceMoraleX for all players in InitProc.
        self.morale_combo = QComboBox()
        for key in ("", "great", "good", "ok", "poor", "rotten"):
            self.morale_combo.addItem(tr(f"setup.morale_{key or 'off'}"), key)
        mi = self.morale_combo.findData(start_morale or "")
        self.morale_combo.setCurrentIndex(mi if mi >= 0 else 0)
        self.morale_combo.setToolTip(tr("setup.tooltip_start_morale"))
        # Briefing: Dialogbox kurz nach Spielstart (leer = kein Briefing).
        # Briefing: dialog box shortly after game start (empty = none).
        self.briefing_edit = QPlainTextEdit(briefing)
        self.briefing_edit.setPlaceholderText(tr("setup.briefing_placeholder"))
        self.briefing_edit.setMaximumHeight(100)
        # Handgeschriebener C++-Code auf Datei-Ebene (eigene Helfer etc.)
        # Hand-written file-scope C++ code (own helpers etc.)
        from ..code_editor import CodeEditor
        self.custom_code_edit = CodeEditor(
            context_words=[v.name for v in (variables or [])])
        self.custom_code_edit.setPlainText(custom_code)
        self.custom_code_edit.setPlaceholderText(tr("setup.custom_code_placeholder"))
        self.custom_code_edit.setMaximumHeight(120)

        form = QFormLayout()
        form.addRow(tr("setup.lbl_mission_name"), self.name_edit)
        form.addRow(tr("setup.lbl_mission_type"), self.type_combo)
        form.addRow(tr("setup.lbl_campaign_no"), self.campaign_spin)
        form.addRow(tr("setup.lbl_max_tech"), self.maxtech_spin)
        self._form = form
        form.addRow(tr("setup.lbl_tech_tree"), self.tech_edit)
        form.addRow(tr("setup.lbl_start_morale"), self.morale_combo)
        form.addRow(tr("setup.lbl_briefing"), self.briefing_edit)
        form.addRow(tr("setup.lbl_custom_code"), self.custom_code_edit)

        # --- Schwierigkeit ---
        self.hard_spin = QSpinBox(); self.hard_spin.setRange(0, 1000); self.hard_spin.setValue(diff_setup.hard)
        self.norm_spin = QSpinBox(); self.norm_spin.setRange(0, 1000); self.norm_spin.setValue(diff_setup.normal)
        self.easy_spin = QSpinBox(); self.easy_spin.setRange(0, 1000); self.easy_spin.setValue(diff_setup.easy)

        diff_group = QWidget()
        diff_form = QFormLayout(diff_group)
        diff_form.setContentsMargins(0, 0, 0, 0)
        diff_form.addRow(tr("setup.lbl_diff_hard"), self.hard_spin)
        diff_form.addRow(tr("setup.lbl_diff_normal"), self.norm_spin)
        diff_form.addRow(tr("setup.lbl_diff_easy"), self.easy_spin)

        hint = QLabel(tr("setup.lbl_diff_hint"))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: gray; font-size: 9pt;")

        # --- Variablen-Tabelle ---
        self.var_table = QTableWidget(0, 3)
        self.var_table.setHorizontalHeaderLabels([
            tr("setup.var_col_name"),
            tr("setup.var_col_type"),
            tr("setup.var_col_init"),
        ])
        self.var_table.horizontalHeader().setStretchLastSection(True)
        self.var_table.setSelectionBehavior(QTableWidget.SelectRows)
        for v in variables:
            self._add_var_row(v.name, v.var_type, v.initial_value)

        btn_add_var = QPushButton(tr("setup.btn_add_var"))
        btn_add_var.clicked.connect(self._add_variable)
        btn_rm_var = QPushButton(tr("setup.btn_remove_var"))
        btn_rm_var.clicked.connect(self._remove_variable)
        var_btns = QHBoxLayout()
        var_btns.addWidget(btn_add_var); var_btns.addWidget(btn_rm_var); var_btns.addStretch(1)

        # --- Layout zusammensetzen ---
        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)

        root = QVBoxLayout(self)
        root.addLayout(form)
        root.addSpacing(8)
        root.addWidget(QLabel(f"<b>{tr('setup.section_diff')}</b>"))
        root.addWidget(diff_group)
        root.addWidget(hint)
        root.addSpacing(8)
        root.addWidget(QLabel(f"<b>{tr('setup.section_vars')}</b>"))
        root.addWidget(self.var_table, 1)
        root.addLayout(var_btns)
        root.addWidget(btns)
        self._update_campaign_rows()

    def _update_campaign_rows(self):
        is_c = isinstance(self.type_combo.currentData(), str)
        self._form.setRowVisible(self.campaign_spin, is_c)
        # max_tech ist auch ausserhalb von Kampagnen nuetzlich, aber dort
        # selten -- nur bei Kampagnen anzeigen (Standard bleibt 12).
        # max_tech is useful outside campaigns too but rarely -- only show
        # it for campaigns (default stays 12).
        self._form.setRowVisible(self.maxtech_spin, is_c)

    # --- Variablen-Tabelle ---

    def _add_var_row(self, name: str = "", var_type: str = "int", initial_value: int = 0):
        row = self.var_table.rowCount()
        self.var_table.insertRow(row)
        count = row + 1
        self.var_table.setItem(row, 0, QTableWidgetItem(name or f"var{count}"))
        cb = QComboBox()
        cb.addItem("int", "int")
        cb.addItem("bool", "bool")
        cb.setCurrentIndex(0 if var_type != "bool" else 1)
        self.var_table.setCellWidget(row, 1, cb)
        self.var_table.setItem(row, 2, QTableWidgetItem(str(initial_value)))

    def _add_variable(self):
        self._add_var_row()

    def _remove_variable(self):
        rows = {idx.row() for idx in self.var_table.selectedIndexes()}
        for row in sorted(rows, reverse=True):
            self.var_table.removeRow(row)

    # --- Ergebnis auslesen ---

    @property
    def mission_name(self) -> str:
        return self.name_edit.text().strip() or "Editor Mission"

    @property
    def mission_type(self) -> MissionType:
        d = self.type_combo.currentData()
        # Kampagnen verhalten sich editorseitig wie Colony-Missionen.
        # Campaigns behave like colony missions inside the editor.
        if isinstance(d, str):
            return MissionType.Colony
        return d or MissionType.Colony

    @property
    def campaign(self) -> str:
        d = self.type_combo.currentData()
        return d.replace("campaign_", "") if isinstance(d, str) else ""

    @property
    def campaign_mission(self) -> int:
        return self.campaign_spin.value()

    @property
    def max_tech_level(self) -> int:
        return self.maxtech_spin.value()

    @property
    def start_morale(self) -> str:
        return self.morale_combo.currentData() or ""

    @property
    def tech_tree(self) -> str:
        return self.tech_edit.text().strip() or "MULTITEK.TXT"

    @property
    def briefing(self) -> str:
        return self.briefing_edit.toPlainText().strip()

    @property
    def custom_code(self) -> str:
        return self.custom_code_edit.toPlainText().rstrip()

    @property
    def diff_setup(self) -> DifficultySetup:
        return DifficultySetup(
            hard=self.hard_spin.value(),
            normal=self.norm_spin.value(),
            easy=self.easy_spin.value(),
        )

    @property
    def variables(self) -> list[VariableDef]:
        result = []
        for row in range(self.var_table.rowCount()):
            name_item = self.var_table.item(row, 0)
            type_cb = self.var_table.cellWidget(row, 1)
            val_item = self.var_table.item(row, 2)
            name = (name_item.text().strip() if name_item else "") or f"var{row + 1}"
            var_type = (type_cb.currentData() if type_cb else "int") or "int"
            try:
                init_val = int(val_item.text().strip() if val_item else "0")
            except (ValueError, AttributeError):
                init_val = 0
            result.append(VariableDef(name=name, var_type=var_type, initial_value=init_val))
        return result

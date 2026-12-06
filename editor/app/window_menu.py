from __future__ import annotations

from .common import *
from PySide6.QtGui import QActionGroup


class _MenuMixin:
    def _build_menu(self):
        m = self.menuBar().addMenu(tr("window.menu_file"))
        a = QAction(tr("window.new_map"), self); a.triggered.connect(self.new_generated_map); m.addAction(a)
        # Karten nur noch hier, nicht mehr im Dialog Einstellungen (editor#32).
        # Maps only here, no longer in the settings dialog.
        a = QAction(tr("window.open_map"), self); a.triggered.connect(self.open_map); m.addAction(a)
        a = QAction(tr("window.save_map"), self); a.triggered.connect(self.save_map); m.addAction(a)
        a = QAction(tr("window.save_map_as"), self); a.triggered.connect(self.save_map_as); m.addAction(a)
        m.addSeparator()
        a = QAction(tr("window.open_project"), self); a.triggered.connect(self.open_project); m.addAction(a)
        a = QAction(tr("window.save_project"), self); a.triggered.connect(self.save_project); m.addAction(a)
        a = QAction(tr("window.save_project_as"), self); a.triggered.connect(self.save_project_as); m.addAction(a)
        m.addSeparator()
        a = QAction(tr("window.choose_output"), self); a.triggered.connect(self.choose_output); m.addAction(a)
        m.addSeparator()
        a = QAction(tr("window.quit"), self); a.triggered.connect(self.close); m.addAction(a)

        # Esc bricht ab, was gerade "scharf" ist -- Platzieren, Karten-Pick
        # oder Bereichsauswahl. Modale Dialoge fangen die Taste selbst ab.
        # Esc cancels whatever is armed -- placement, map pick or rect
        # selection. Modal dialogs consume the key themselves.
        escape = QAction(self)
        escape.setShortcut("Esc")
        escape.setShortcutContext(Qt.WindowShortcut)
        escape.triggered.connect(self._escape_pressed)
        self.addAction(escape)

        edit_menu = self.menuBar().addMenu(tr("window.menu_edit"))
        undo_act = QAction(tr("window.undo"), self)
        undo_act.setShortcut("Ctrl+Z")
        undo_act.triggered.connect(self.undo)
        edit_menu.addAction(undo_act)
        redo_act = QAction(tr("window.redo"), self)
        redo_act.setShortcut("Ctrl+Y")
        redo_act.triggered.connect(self.redo)
        edit_menu.addAction(redo_act)
        edit_menu.addSeparator()
        a = QAction(tr("window.menu_custom_actions"), self)
        a.triggered.connect(self.edit_custom_actions)
        edit_menu.addAction(a)
        edit_menu.addSeparator()
        # Lavafelder gehoeren zur Karte (SetLavaPossible im InitProc), nicht
        # zu einem Trigger -- deshalb ein eigener Eintrag.
        # Lava fields belong to the map (SetLavaPossible in InitProc), not to
        # a trigger -- hence their own entry.
        a = QAction(tr("window.menu_lava_fields"), self)
        a.triggered.connect(self.edit_lava_fields)
        edit_menu.addAction(a)
        # Ressourcen der Karte neu wuerfeln (editor#51), Einstellungen wie im
        # Panel Neue Karte. Reroll the map's resources.
        a = QAction(tr("window.menu_ressourcen"), self)
        a.setObjectName("menu_ressourcen")
        a.triggered.connect(lambda: self.resources_reroll())
        edit_menu.addAction(a)
        edit_menu.addSeparator()
        # Stand frueher als "Alles loeschen" in der Werkzeugleiste, direkt neben
        # Build und Testen -- ein Fehlklick loeschte alle Objekte und Gruppen
        # samt Rueckgaengig-Verlauf. Jetzt im Menue und mit Rueckfrage.
        # Used to sit in the toolbar next to Build and Test; one misclick wiped
        # all objects and groups including the undo history.
        a = QAction(tr("window.menu_clear_objects"), self)
        a.triggered.connect(self.clear_objects_ask)
        edit_menu.addAction(a)

        view_menu = self.menuBar().addMenu(tr("window.menu_view"))
        # Die Dock-Umschalter kommen aus _build_overview (laeuft spaeter).
        # The dock toggles are added by _build_overview (runs later).
        self._view_menu = view_menu
        # Kachelgitter-Umschalter; Anfangszustand aus config.ini.
        # Tile-grid toggle; initial state from config.ini.
        grid_on = appconfig.show_grid()
        self.view.set_grid(grid_on)
        self.grid_action = QAction(tr("window.show_grid"), self)
        self.grid_action.setCheckable(True)
        self.grid_action.setChecked(grid_on)
        self.grid_action.toggled.connect(self._toggle_grid)
        view_menu.addAction(self.grid_action)
        # Kachelkoordinaten-Lineale und ihr Beschriftungsabstand (editor#46).
        # Tile coordinate rulers and their label spacing (editor#46).
        rulers_on = appconfig.show_rulers()
        self.view.set_rulers(rulers_on)
        self.rulers_action = QAction(tr("window.show_rulers"), self)
        self.rulers_action.setCheckable(True)
        self.rulers_action.setChecked(rulers_on)
        self.rulers_action.toggled.connect(self._toggle_rulers)
        view_menu.addAction(self.rulers_action)
        self._build_ruler_spacing_menu(view_menu)
        # Overlays: Trigger-Zonen und Gruppen-Bereiche auf der Karte.
        # Overlays: trigger zones and group areas on the map.
        self.trigger_overlay_action = QAction(tr("window.show_trigger_zones"), self)
        self.trigger_overlay_action.setCheckable(True)
        self.trigger_overlay_action.toggled.connect(self._toggle_trigger_overlay)
        view_menu.addAction(self.trigger_overlay_action)
        self.group_overlay_action = QAction(tr("window.show_group_areas"), self)
        self.group_overlay_action.setCheckable(True)
        self.group_overlay_action.toggled.connect(self._toggle_group_overlay)
        view_menu.addAction(self.group_overlay_action)
        # Gebaeude/Einheiten aus Trigger-Aktionen (gestrichelt, editor#34).
        # Buildings/units from trigger actions (dashed, editor#34).
        self.planned_objects_action = QAction(tr("window.show_planned_objects"), self)
        self.planned_objects_action.setCheckable(True)
        self.planned_objects_action.setChecked(True)
        self.planned_objects_action.toggled.connect(self._toggle_planned_actions)
        view_menu.addAction(self.planned_objects_action)
        # Ressourcen-Symbole und Legende (editor#57). Resource icons, legend.
        self.resource_icons_action = QAction(tr("window.show_resource_icons"), self)
        self.resource_icons_action.setObjectName("menu_ressourcen_symbole")
        self.resource_icons_action.setCheckable(True)
        self.resource_icons_action.setChecked(self._resource_icons)
        self.resource_icons_action.toggled.connect(self._toggle_resource_icons)
        view_menu.addAction(self.resource_icons_action)
        self.resource_legend_action = QAction(tr("window.show_resource_legend"), self)
        self.resource_legend_action.setObjectName("menu_ressourcen_legende")
        self.resource_legend_action.setCheckable(True)
        self.resource_legend_action.toggled.connect(self._toggle_resource_legend)
        view_menu.addAction(self.resource_legend_action)
        if appconfig.show_resource_legend():
            self.resource_legend_action.setChecked(True)
        view_menu.addSeparator()
        # Zoom-Voreinstellungen; das Mausrad zoomt weiterhin frei.
        # Zoom presets; the mouse wheel still free-zooms.
        zoom_def = QAction(tr("window.zoom_default"), self)
        zoom_def.setShortcut("Ctrl+0")
        zoom_def.triggered.connect(self.view.zoom_default)
        view_menu.addAction(zoom_def)
        zoom_fit = QAction(tr("window.zoom_fit"), self)
        zoom_fit.setShortcut("Ctrl+F")
        zoom_fit.triggered.connect(self.view.zoom_fit)
        view_menu.addAction(zoom_fit)

        lang_menu = self.menuBar().addMenu(tr("window.menu_language"))
        configured = appconfig.language().strip().lower()
        auto_act = QAction(tr("window.lang_auto"), self)
        auto_act.setCheckable(True)
        auto_act.setChecked(configured in ("", "auto"))
        auto_act.triggered.connect(lambda _checked=False: self._set_language("auto"))
        lang_menu.addAction(auto_act)
        lang_menu.addSeparator()
        for code in i18n.available():
            act = QAction(tr(f"languages.{code}"), self)
            act.setCheckable(True)
            act.setChecked(configured == code)
            act.triggered.connect(lambda _checked=False, c=code: self._set_language(c))
            lang_menu.addAction(act)

        # Mission-Menue: was frueher links in der Werkzeugleiste stand.
        # Mission menu: what used to sit on the left of the toolbar.
        mission_menu = self.menuBar().addMenu(tr("window.menu_mission"))
        for label, slot in [
            (tr("window.tb_setup"), self.edit_setup),
            (tr("window.tb_players"), self.edit_players),
            (tr("window.tb_conditions"), self.edit_conditions),
            (tr("techtree.menu"), self.open_techtree),
        ]:
            act = QAction(label, self)
            act.triggered.connect(slot)
            mission_menu.addAction(act)

        # Hilfe-Menue mit dem Ueber-Dialog. Help menu with the About dialog.
        help_menu = self.menuBar().addMenu(tr("window.menu_help"))
        a = QAction(tr("window.menu_about"), self)
        a.triggered.connect(self.show_about)
        help_menu.addAction(a)

        # Kopfleiste: Mission | Map Editor, Werkzeuge, Bauen.
        # Header bar: Mission | Map Editor, tools, Build.
        tb = QToolBar("Mission", self)
        tb.setObjectName("toolbar_mission")
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.addToolBar(tb)
        self._build_header_bar(tb)

    def _escape_pressed(self):
        """Abbruch in der Reihenfolge: Karten-Pick, Bereichsauswahl, Platzieren."""
        if self._action_pick is not None:
            self._end_action_pick()
            self.statusBar().showMessage(tr("window.status_action_canceled"))
        elif self._rect_pick_group is not None:
            self._rect_drag_cancel()
        elif self._placement_active:
            self._cancel_placement()

    def _techtree_file(self) -> Path | None:
        """Die Tech-Datei der Mission: erst im Missionsordner, dann im Spiel.

        The mission's tech file: the mission folder first, then the game."""
        name = (self.tech_tree or "MULTITEK.TXT").strip()
        folders = [Path(self.mission_folder)] if self.mission_folder else []
        folders.append(TECHS_DIR)
        for folder in folders:
            try:
                for f in folder.iterdir():
                    if f.name.lower() == name.lower() and f.is_file():
                        return f
            except OSError:
                continue
        # Projektdatei fehlt (Ordner verschoben/geloescht): Grundbaum zeigen;
        # beim Speichern legt das Projekt seine Datei daraus neu an.
        # Project file missing: show the base tree instead.
        reason = TECHS_DIR / "multitek.txt"
        return reason if reason.is_file() else None

    def open_techtree(self):
        """In den Modus Tech Tree wechseln. Switch to Tech Tree mode."""
        self._mode_set("techtree")

    def _techtree_side_fetch(self):
        """Die Forschungsbaum-Seite (beim ersten Mal anlegen und laden).

        The tech tree page, created and loaded on first use."""
        if self._techtree_side is None:
            from .techtree_window import TechTreePage
            self._techtree_side = TechTreePage(
                self, self._techtree_file(), TECHS_DIR, CONTENT_ROOT / "base" / "sheets")
            self._center.addWidget(self._techtree_side)
        else:
            self._techtree_side.load_for_mission(self._techtree_file())
        return self._techtree_side

    def show_about(self):
        from .dialogs.about import AboutDialog
        AboutDialog(self).exec()

    def _set_language(self, code):
        appconfig.set_language(code)
        QMessageBox.information(self, tr("window.lang_changed_title"), tr("window.lang_changed_text"))

    def _build_ruler_spacing_menu(self, view_menu):
        """Untermenue Lineal-Beschriftung: automatisch oder alle n Kacheln.

        Submenu ruler labels: automatic or every n tiles."""
        from .rulers import RULER_SPACINGS
        current = appconfig.ruler_spacing()
        self.view.set_ruler_spacing(current)
        values = sorted(set(RULER_SPACINGS) | {current})
        menu = view_menu.addMenu(tr("window.ruler_spacing"))
        group = QActionGroup(self)
        group.setExclusive(True)
        self.ruler_spacing_actions = {}
        for n in values:
            text = (tr("window.ruler_spacing_auto") if n == 0
                    else tr("window.ruler_spacing_n", n=n))
            act = QAction(text, self)
            act.setCheckable(True)
            act.setChecked(n == current)
            act.triggered.connect(lambda _checked=False, v=n: self._set_ruler_spacing(v))
            group.addAction(act)
            menu.addAction(act)
            self.ruler_spacing_actions[n] = act
        self.ruler_spacing_menu = menu

    def _toggle_rulers(self, on):
        # Lineale ein-/ausblenden und in config.ini sichern.
        # Show/hide the rulers and persist the setting in config.ini.
        self.view.set_rulers(on)
        appconfig.set_show_rulers(on)

    def _set_ruler_spacing(self, tiles):
        self.view.set_ruler_spacing(tiles)
        appconfig.set_ruler_spacing(tiles)

    def _toggle_grid(self, on):
        # Gitter ein-/ausblenden und Einstellung in config.ini sichern.
        # Show/hide the grid and persist the setting in config.ini.
        self.view.set_grid(on)
        appconfig.set_show_grid(on)

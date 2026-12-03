"""Sidebar-Tab "Gelaende": Absicht malen statt Kacheln stempeln.

Vorher liess dieser Tab einzelne Kacheln setzen. Das ist die falsche Ebene:
welche Kachel an einer Klippenkante richtig ist, haengt vom Umfeld ab, und wer
das von Hand macht, kaempft gegen die Kachelgrammatik statt zu gestalten.

Jetzt malt man, WAS an einer Stelle sein soll -- Hochland, Fels, Sand, ein
Vulkan -- und der Editor leitet die Kacheln daraus ab: Zelltyp aus der Form,
Kachel aus dem gelernten Umfeld der Originalkarten. Klippen entstehen von
selbst an der Grenze zwischen Hoch- und Tiefland.

Sidebar tab "Terrain": paint intent instead of stamping tiles. Previously this
tab placed individual tiles, which is the wrong level -- which tile is right on
a cliff edge depends on the surroundings. Now you paint WHAT should be at a
spot and the editor derives the tiles from it; cliffs appear by themselves on
the border between highland and lowland.
"""
from __future__ import annotations

from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QPixmap, QIcon
from PySide6.QtWidgets import QButtonGroup, QGridLayout

from ..common import *
from ..style import apply_role
from ..paint_layers import (
    B_DEEP, B_EARTH, B_ROCK, B_SAND, B_VEGETATION, B_SNOW,
    B_VOLCANO, B_LAVA, B_BUILD, B_CLIFF,
)

# Pinsel in Anzeigereihenfolge: erst der Radierer, dann die Boeden, dann die
# Sonderflaechen. Die Farbe ist nur die Knopfmarkierung.
# Brushes in display order: the eraser first, then grounds, then special areas.
# The colour is just the button marker.
BRUSH_ORDER: list[tuple[str, str]] = [
    (B_DEEP,    "#6e7a86"),
    (B_EARTH,    "#9a8358"),
    (B_ROCK,    "#6f7a72"),
    (B_SAND,    "#c8862f"),
    (B_VEGETATION, "#6f8f4a"),
    (B_SNOW,  "#cfd8e0"),
    (B_VOLCANO,  "#b4462a"),
    (B_LAVA,    "#d4622a"),
    (B_BUILD,     "#4f86c6"),
    (B_CLIFF,  "#a08050"),
]

# Pinsel, die punktuell wirken statt flaechig -- dafuer ist eine Pinselgroesse
# sinnlos.
# Brushes that act on a point rather than an area -- a brush size makes no
# sense for those.
POINT_BRUSH = (B_VOLCANO, B_CLIFF)

# Pinsel, die einen Boden malen -- ihr Knopf zeigt eine echte Kachel, und in
# der Kachel-Palette filtern sie auf diesen Boden.
# Brushes that paint a ground: their button shows a real tile, and in the
# tile palette they filter for that ground.
GROUND_BRUSH = (B_EARTH, B_ROCK, B_SAND, B_VEGETATION, B_SNOW)

MODE_PAINT = "malen"
MODE_TILES = "kacheln"


class TerrainPanel(QWidget):
    def __init__(self, window):
        super().__init__()
        self._window = window
        # Vorausgewaehlt ist ein Bodenpinsel, nicht der Radierer: der erste
        # Klick soll nichts wegnehmen.
        # A ground brush is preselected, not the eraser -- the first click
        # should not take anything away.
        self._brush = B_EARTH
        self._mode = MODE_PAINT
        self._buttons: dict[str, QPushButton] = {}

        outer = QVBoxLayout(self)

        # Umschalter: Absicht malen oder Kacheln/Gruppen einzeln setzen.
        # Switch: paint intent, or place tiles/groups one by one.
        toggler = QHBoxLayout()
        toggler.setSpacing(0)
        self._mode_buttons: dict[str, QPushButton] = {}
        self._mode_group = QButtonGroup(self)
        for i, (mode_, item_key) in enumerate(((MODE_PAINT, "terrain.mode_paint"),
                                           (MODE_TILES, "terrain.mode_tiles"))):
            b = QPushButton(tr(item_key))
            b.setCheckable(True)
            b.setToolTip(tr(item_key + "_hint"))
            b.setMinimumHeight(30)
            round_ = ("border-top-left-radius:6px;border-bottom-left-radius:6px;"
                    "border-top-right-radius:0;border-bottom-right-radius:0;" if i == 0 else
                    "border-top-right-radius:6px;border-bottom-right-radius:6px;"
                    "border-top-left-radius:0;border-bottom-left-radius:0;")
            b.setStyleSheet(
                "QPushButton{font-weight:600;" + round_ + "}"
                "QPushButton:checked{background:#f9e2af;color:#1e1e2e;border-color:#f9e2af;}")
            b.clicked.connect(lambda _=False, m=mode_: self.set_mode(m))
            self._mode_group.addButton(b)
            toggler.addWidget(b, 1)
            self._mode_buttons[mode_] = b
        outer.addLayout(toggler)

        # --- Malen ---
        self.times_box = QWidget()
        lay = QVBoxLayout(self.times_box)
        lay.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.times_box)

        lbl = QLabel(tr("terrain.lbl_brushes"))
        lbl.setProperty("role", "section")
        lay.addWidget(lbl)

        raster = QGridLayout()
        raster.setSpacing(3)
        for i, (brush, color_) in enumerate(BRUSH_ORDER):
            btn = QPushButton(tr(f"terrain.brush_{brush}"))
            btn.setCheckable(True)
            btn.setIcon(self._color_mark(color_))
            btn.setIconSize(QSize(18, 18))
            btn.setMinimumHeight(28)
            btn.setStyleSheet("QPushButton:checked{background:#45475a;border:2px solid #f9e2af;"
                              "font-weight:600;}")
            btn.setToolTip(tr(f"terrain.brush_{brush}_hint"))
            btn.clicked.connect(lambda _=False, b=brush: self.set_brush(b))
            raster.addWidget(btn, i // 2, i % 2)
            self._buttons[brush] = btn
        lay.addLayout(raster)

        form = QFormLayout()
        self.brush_size = QSpinBox()
        # Grossflaechig malen koennen: bis 61 Kacheln Durchmesser. Der Strich
        # wird gesammelt und erst beim Loslassen berechnet, deshalb kostet
        # ein grosser Pinsel keine Bildrate.
        # Paint large areas: up to 61 tiles across. The stroke is collected and
        # only computed on release, so a large brush costs no frame rate.
        self.brush_size.setRange(1, 61)
        self.brush_size.setValue(5)
        self.brush_size.valueChanged.connect(self._update_info)
        form.addRow(tr("terrain.lbl_brush"), self.brush_size)
        lay.addLayout(form)

        # Bedienfeld der Klippenlinie. Nur sichtbar, wenn der Klippenpinsel
        # gewaehlt ist -- sonst steht es nutzlos im Weg.
        # Cliff line controls. Only visible with the cliff brush selected.
        self.cliffs_box = QWidget()
        kl = QVBoxLayout(self.cliffs_box)
        kl.setContentsMargins(0, 4, 0, 4)
        kform = QFormLayout()
        self.cliffs_side_choice = QComboBox()
        for value_ in ("links", "rechts", "oben", "unten"):
            self.cliffs_side_choice.addItem(tr(f"terrain.klippe_{value_}"), value_)
        self.cliffs_side_choice.setToolTip(tr("terrain.klippe_seite_hint"))
        kform.addRow(tr("terrain.klippe_seite"), self.cliffs_side_choice)
        # Wandhoehe: "wie Karte" misst die vorhandenen Klippen.
        # Wall height: "like map" measures the cliffs already there.
        self.cliffs_height_choice = QComboBox()
        self.cliffs_height_choice.addItem(tr("terrain.klippe_hoehe_karte"), None)
        for n in (3, 4, 5, 6):
            self.cliffs_height_choice.addItem(tr("terrain.klippe_hoehe_n", n=n), n)
        self.cliffs_height_choice.setToolTip(tr("terrain.klippe_hoehe_hint"))
        kform.addRow(tr("terrain.klippe_hoehe"), self.cliffs_height_choice)
        kl.addLayout(kform)
        button_row = QHBoxLayout()
        self.btn_cliff_set = QPushButton(tr("terrain.klippe_setzen"))
        self.btn_cliff_set.setToolTip(tr("terrain.klippe_setzen_hint"))
        self.btn_cliff_set.clicked.connect(self._window._cliff_set)
        # Seite oder Hoehe gewechselt: die Live-Vorschau neu rechnen.
        for choice in (self.cliffs_side_choice, self.cliffs_height_choice):
            choice.currentIndexChanged.connect(
                lambda *_: self._window._cliffs_live_plan(
                    self._window._cliffs_live_target, new_value=True))
        apply_role(self.btn_cliff_set, "primary")
        button_row.addWidget(self.btn_cliff_set, 1)
        self.btn_cliff_path = QPushButton(tr("terrain.klippe_verwerfen"))
        self.btn_cliff_path.clicked.connect(self._window._cliffs_discard)
        button_row.addWidget(self.btn_cliff_path, 1)
        kl.addLayout(button_row)
        self.cliffs_info = QLabel(tr("terrain.klippe_punkte", n=0))
        self.cliffs_info.setWordWrap(True)
        self.cliffs_info.setProperty("secondary", "true")
        kl.addWidget(self.cliffs_info)
        lay.addWidget(self.cliffs_box)
        self.cliffs_box.setVisible(False)
        self.cliffs_points_changed(0)

        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.info.setProperty("secondary", "true")
        lay.addWidget(self.info)

        # --- Kacheln & Gruppen ---
        from .tile_palette import TilePalette
        self.palette = TilePalette(window)
        self.palette.selection_changed.connect(self._tile_chosen)
        self.palette.setVisible(False)
        outer.addWidget(self.palette, 1)
        lay = outer

        # Overlay-Schalter: das Einfaerben hilft beim Malen, verdeckt aber die
        # Kachelgrafik -- deshalb abschaltbar, ohne den Tab verlassen zu muessen.
        # Overlay toggle: the tint helps while painting but hides the tile
        # graphics -- so it can be switched off without leaving the tab.
        legend_lbl = QLabel(tr("terrain.lbl_legend"))
        legend_lbl.setProperty("role", "section")
        lay.addWidget(legend_lbl)

        overlay_row = QHBoxLayout()
        self.overlay_toggle = QPushButton(tr("terrain.btn_overlay"))
        self.overlay_toggle.setCheckable(True)
        # Standardmaessig aus: das Einfaerben verdeckt die Kacheln, und wer es
        # braucht, schaltet es mit einem Klick ein.
        # Off by default: the tint hides the tiles; one click turns it on.
        self.overlay_toggle.setChecked(False)
        self.overlay_toggle.toggled.connect(self._on_overlay_changed)
        self.overlay_toggle.setStyleSheet(
            "QPushButton:checked{background:#a6e3a1;color:#1e1e2e;border-color:#a6e3a1;}")
        overlay_row.addWidget(self.overlay_toggle, 1)
        self.overlay_mode = QComboBox()
        self.overlay_mode.addItem(tr("terrain.mode_speed"), "speed")
        self.overlay_mode.addItem(tr("terrain.mode_blocked"), "blocked")
        self.overlay_mode.addItem(tr("terrain.mode_height"), "height")
        self.overlay_mode.currentIndexChanged.connect(self._on_overlay_changed)
        overlay_row.addWidget(self.overlay_mode, 1)
        lay.addLayout(overlay_row)

        # Uebergaenge der ganzen Karte neu bestimmen. Nuetzlich nach dem
        # Laden einer fremden Karte oder nach vielen Einzelstrichen.
        # Recompute the transitions of the whole map. Useful after loading a
        # foreign map or after many individual strokes.
        self.btn_cleanup = QPushButton(tr("terrain.btn_aufraeumen"))
        self.btn_cleanup.setToolTip(tr("terrain.btn_aufraeumen_hint"))
        self.btn_cleanup.clicked.connect(self._window._transitions_cleanup)
        lay.addWidget(self.btn_cleanup)

        self.legend = self._build_legend()
        lay.addWidget(self.legend)
        self.legend.setVisible(False)
        self.overlay_mode.setEnabled(False)
        self._stretch = QWidget()
        lay.addWidget(self._stretch, 1)

        self.hint = QLabel(tr("terrain.hint"))
        self.hint.setWordWrap(True)
        self.hint.setProperty("secondary", "true")
        lay.addWidget(self.hint)

        self._mode_buttons[MODE_PAINT].setChecked(True)
        self.set_brush(B_EARTH)

    # ------------------------------------------------------------------
    @staticmethod
    def _color_mark(color_: str) -> QIcon:
        pix = QPixmap(14, 14)
        pix.fill(QColor(color_))
        return QIcon(pix)

    def _build_legend(self) -> QWidget:
        from ..window_terrain import SPEED_COLORS
        box = QWidget()
        grid = QGridLayout(box)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(2)
        for i, (category, color_) in enumerate(SPEED_COLORS.items()):
            mark = QLabel()
            mark.setFixedSize(14, 14)
            mark.setStyleSheet(f"background:{QColor(*color_).name()};border:1px solid #333;")
            grid.addWidget(mark, i // 2, (i % 2) * 2)
            grid.addWidget(QLabel(tr(f"terrain.speed_{category}")), i // 2, (i % 2) * 2 + 1)
        return box

    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # Modus / mode

    def mode_(self) -> str:
        return self._mode

    def set_mode(self, mode_: str) -> None:
        self._mode = mode_
        self._mode_buttons[mode_].setChecked(True)
        tile_list = mode_ == MODE_TILES
        if not tile_list and self.palette.package_btn.isChecked():
            self.palette.package_btn.setChecked(False)
        self.times_box.setVisible(not tile_list)
        self.palette.setVisible(tile_list)
        self._stretch.setVisible(not tile_list)
        self.hint.setVisible(not tile_list)
        if tile_list:
            self.palette.load_data()
            # Der gewaehlte Boden filtert die Palette: Erde -> alles mit Erde.
            # The chosen ground filters the palette: mud -> everything with mud.
            if self._brush in GROUND_BRUSH:
                self.palette.set_family(self._brush)
        w = self._window
        if hasattr(w, "_cliffs_discard") and tile_list and getattr(w, "_cliffs_points", None):
            w._cliffs_discard()
        if hasattr(w, "_terrain_mode_switched"):
            w._terrain_mode_switched()

    def tile_stamp(self):
        """Gewaehlter Stempel der Palette (nur im Kachelmodus)."""
        return self.palette.stamp() if self._mode == MODE_TILES else None

    def _tile_chosen(self, _stamp):
        if hasattr(self._window, "_terrain_banner_update"):
            self._window._terrain_banner_update()

    def _tile_symbols(self):
        """Bodenpinsel mit echter Kachel statt Farbfleck."""
        if getattr(self._window, "map", None) is None:
            return
        self.palette.load_data()
        for brush in GROUND_BRUSH:
            pm = self.palette.representative(brush)
            if pm is not None and brush in self._buttons:
                self._buttons[brush].setIcon(QIcon(pm))

    def set_brush(self, brush: str) -> None:
        self._brush = brush
        for key, btn in self._buttons.items():
            btn.setChecked(key == brush)
        self.brush_size.setEnabled(brush not in POINT_BRUSH)
        self.cliffs_box.setVisible(brush == B_CLIFF)
        if hasattr(self._window, "_terrain_banner_update"):
            self._window._terrain_banner_update()
        self._update_info()

    def selected_brush(self) -> str:
        return self._brush

    def cliffs_side(self) -> str:
        """Auf welcher Seite der gezeichneten Linie liegt das Hochland?"""
        return self.cliffs_side_choice.currentData() or "links"

    def cliffs_height(self):
        """Gewaehlte Wandhoehe in Zellen, oder None fuer "wie Karte"."""
        return self.cliffs_height_choice.currentData()

    def cliffs_height_measured(self, cell_list) -> None:
        """Den gemessenen Wert hinter "wie Karte" zeigen."""
        text = (tr("terrain.klippe_hoehe_karte") if cell_list is None else
                tr("terrain.klippe_hoehe_karte_wert",
                   n=f"{cell_list:.1f}".replace(".", ",")))
        self.cliffs_height_choice.setItemText(0, text)

    def cliffs_points_changed(self, n: int) -> None:
        """Anzahl gesetzter Stuetzpunkte anzeigen."""
        self.cliffs_info.setText(tr("terrain.klippe_punkte", n=n))
        self.btn_cliff_set.setEnabled(n >= 2)

    def brush_radius(self) -> int:
        return max(1, self.brush_size.value())

    def set_brush_size(self, size: int) -> None:
        self.brush_size.setValue(max(1, min(61, size)))

    def load(self) -> None:
        self.palette._maps_mark = None
        self._tile_symbols()
        self._update_info()

    def refresh(self, *_args) -> None:
        self._update_info()

    # ------------------------------------------------------------------
    def _on_overlay_changed(self, *_args):
        # Modusauswahl folgt dem Schalter -- eine Auswahl ohne Wirkung
        # verwirrt nur.
        # The mode box follows the toggle -- a choice without effect only
        # confuses.
        self.overlay_mode.setEnabled(self.overlay_toggle.isChecked())
        self.legend.setVisible(self.overlay_toggle.isChecked())
        self._window._set_overlay_options(
            self.overlay_toggle.isChecked(), self.overlay_mode.currentData())

    def _update_info(self):
        name = tr(f"terrain.brush_{self._brush}")
        if self._brush in POINT_BRUSH:
            self.info.setText(tr("terrain.info_point", brush=name))
        else:
            self.info.setText(tr("terrain.info_area", brush=name,
                                 size=self.brush_size.value()))

"""Kachel-Palette des Map Editors: einzelne Kacheln und Kachelgruppen setzen.

Der Malpinsel leitet die Kacheln aus der Absicht ab ("hier Erde"). Manchmal
will man aber genau DIESEN Felsbrocken, DIESEN Krater oder eine bestimmte
Kante setzen. Dafuer zeigt die Palette alles, was die Karte mitbringt:

- Gruppen: die benannten Stempel aus der Karte (die Pinsel des
  Originaleditors, z.B. `mudrock1`, `sancrat3`), am Stueck gesetzt.
- Einzelkacheln: jede Kachel der Tilesets.

Gefiltert wird nach Boden ("Erde" zeigt alles, in dem Erde vorkommt -- auch
Uebergaenge zu Fels oder Sand) und nach Art (Felsen, Krater, Klippen ...).

Tile palette of the map editor: place single tiles and tile groups. The paint
brush derives tiles from intent; sometimes you want exactly THIS boulder or
crater. The palette shows everything the map provides -- the named groups
(the original editor's brushes) and every single tile -- filtered by ground
("Mud" shows everything containing mud, transitions included) and by kind.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QButtonGroup, QGridLayout, QListView

from ..common import *

# Boeden in Anzeigereihenfolge; "sonst" sammelt Lava, Platzhalter usw.
# Grounds in display order; "sonst" collects lava, placeholders etc.
FAMILIES = ("mud", "roc", "san", "veg", "sno", "sonst")

# Arten in Anzeigereihenfolge / kinds in display order
KINDS = ("boden", "felsen", "krater", "risse", "klippe", "schutt",
         "bauwerk", "vulkan", "uebergang")

# Namensteil hinter dem Bodenpraefix -> Art. Die Gruppennamen der
# Originalkarten folgen einem festen Schema (mudrock1, sancratx3, rocwall2).
# Name part after the ground prefix -> kind; the stock names follow a scheme.
_KIND_PATTERN = (
    (r"^(bas|pln)", "boden"),
    (r"^(crk|crac)", "risse"),
    (r"^mes", "klippe"),
    (r"^(rock|roc|rok)", "felsen"),
    (r"^crat", "krater"),
    (r"^(rub|wrk)", "schutt"),
    (r"^(wall|tube|doz|lavw|micw)", "bauwerk"),
    (r"^(volc|vent|zlav|burn)", "vulkan"),
    (r"^(to|tran)", "uebergang"),
)
_PREFIX = (("snow", "sno"), ("snw", "sno"), ("sno", "sno"),
            ("mud", "mud"), ("roc", "roc"), ("san", "san"))

SYMBOL = 56          # Kantenlaenge der Vorschaubilder / thumbnail size

# Kacheln, die weder das Profil noch die Zelltyp-Tabelle kennt, weil sie in den
# Originalkarten nicht als Boden vorkommen: die Lava des Spiels (well0007, die
# animierten Lavafelder) und die Roehren (je die ersten 16 Bilder der
# Roehren-Tilesets fuer Erde, Fels und Sand). Ohne das landeten sie als Boden
# in der Palette.
# Tiles neither the profile nor the cell-type table knows (they never appear as
# ground in the stock maps): the game's lava (well0007, the animated lava
# fields) and the tubes (the first 16 images of the tube tilesets for mud, rock
# and sand). Without this they showed up as plain ground in the palette.
LAVA_TILESET = "well0007"
TUBES_TILESETS = ("well0002", "well0005", "well0009")
TUBES_IMAGES = 16


@dataclass
class Stamp:
    """Was gesetzt wird: w x h Kacheln, zeilenweise. / What gets placed."""
    name: str
    width_: int
    height_: int
    tile_list: list[int]
    family_list: set = field(default_factory=set)
    kind_name: str = "boden"
    group_: bool = False
    frequency: float = 0.0
    package: object = None          # pakete.Paket, wenn es ein Detail-Paket ist

    @property
    def single(self) -> bool:
        return not self.group_ and self.package is None

    @property
    def display_name(self) -> str:
        return self.name if not self.single else tr("tiles.single", n=self.tile_list[0])

    def tile(self, x: int, y: int) -> int:
        """Kachelnummer; -1 = hier bleibt der Boden (Pakete)."""
        return self.tile_list[y * self.width_ + x]


def _group_classify(name: str) -> tuple[str, str]:
    """(Boden, Art) aus dem Gruppennamen. / (ground, kind) from the name."""
    small = name.lower()
    fam, rest = "sonst", small
    for prefix, f in _PREFIX:
        if small.startswith(prefix):
            fam, rest = f, small[len(prefix):]
            break
    if "lava" in small:
        return fam, "vulkan"
    for pattern, kind_name in _KIND_PATTERN:
        if re.match(pattern, rest):
            return fam, kind_name
    return fam, "boden"


def catalog(map_, tm) -> list[Stamp]:
    """Alle Gruppen und Einzelkacheln der Karte, eingeordnet.

    All groups and single tiles of the map, classified."""
    import celltypes as ct
    if map_ is None:
        return []
    n = len(map_.tile_mappings)
    name_list = tm.families if tm is not None else []
    # Uebergangskachel -> beide Boeden / transition tile -> both grounds
    pair_from: dict[int, tuple[str, str]] = {}
    if tm is not None:
        for (a, b), entries in tm.trans.items():
            for tile in entries:
                pair_from[int(tile)] = (a, b)
    empty_, lava, tube = set(), set(), set()
    for i, m in enumerate(map_.tile_mappings):
        try:
            file_ = map_.tileset_sources[m.tileset_index].filename.lower()
        except IndexError:
            file_ = ""
        # well0000/blue: Platzhalter ohne Grafik / placeholder, no graphic
        if file_ in ("well0000", "blue", ""):
            empty_.add(i)
        elif file_ == LAVA_TILESET:
            lava.add(i)
        elif file_ in TUBES_TILESETS and m.tile_graphic_index < TUBES_IMAGES:
            tube.add(i)

    def families_from(tile: int) -> set:
        out = set()
        if tm is not None and 0 <= tile < len(tm.family_of):
            f = int(tm.family_of[tile])
            if 0 <= f < len(name_list) and name_list[f] in FAMILIES:
                out.add(name_list[f])
        if tile in pair_from:
            out.update(f for f in pair_from[tile] if f in FAMILIES)
        return out

    usage = tm.usage if tm is not None else {}
    stamp: list[Stamp] = []
    for g in map_.tile_groups:
        if g.width <= 0 or g.height <= 0 or len(g.mapping_indices) != g.width * g.height:
            continue
        if any(not (0 <= k < n) for k in g.mapping_indices):
            continue
        if all(k in empty_ for k in g.mapping_indices):
            continue
        fam, kind_name = _group_classify(g.name)
        fams = {fam}
        for k in g.mapping_indices:
            fams |= families_from(int(k))
        if len(fams) > 1:
            fams.discard("sonst")
        stamp.append(Stamp(g.name, g.width, g.height, list(g.mapping_indices),
                               fams, kind_name, group_=True))

    # Detail-Pakete: fertige Bausaetze aus Originalen und eigene
    try:
        import packages as _pk
        kind_map = {"wrack": "schutt", "stein": "felsen", "krater": "krater",
                   "riss": "risse", "ruine": "schutt"}
        for p in _pk.load_data():
            if any(not (0 <= k < n) for _, _, k in p.parts):
                continue
            stamp.append(Stamp(p.name, p.width_, p.height_,
                                   p.raster().ravel().tolist(), {p.ground},
                                   kind_map.get(p.kind_name, "felsen"), package=p))
    except Exception as e:                       # ohne Pakete geht es auch
        import sys
        print(f"Pakete nicht geladen: {e}", file=sys.stderr)

    for i in range(n):
        if i in empty_:
            continue
        fams = families_from(i) or {"sonst"}
        zt = ct.default_cell_type(i, fallback=-1)
        if i in pair_from:
            kind_name = "uebergang"
        elif i in tube:
            kind_name = "bauwerk"
        elif zt is not None and zt >= 0 and ct.speed_class(zt) == ct.CLIFF:
            kind_name = "klippe"
        elif i in lava or (tm is not None and i < len(tm.lava) and tm.lava[i]):
            kind_name = "vulkan"
        elif zt in (ct.NORMAL_WALL, ct.MICROBE_WALL, ct.LAVA_WALL, ct.DOZED_AREA) \
                or (zt is not None and zt >= ct.TUBE_0):
            kind_name = "bauwerk"
        elif zt == ct.RUBBLE:
            kind_name = "schutt"
        elif zt == ct.IMPASSIBLE_2:
            kind_name = "krater"
        elif zt == ct.IMPASSIBLE_1:
            kind_name = "felsen"
        else:
            kind_name = "boden"
        stamp.append(Stamp(f"#{i}", 1, 1, [i], fams, kind_name,
                               frequency=float(usage.get(i, 0))))
    return stamp


class TilePalette(QWidget):
    """Filter + Bildraster + Infokasten. Meldet die Auswahl per Signal.

    Filters + thumbnail grid + info box; reports the selection via signal."""
    selection_changed = Signal(object)          # Stempel oder None

    def __init__(self, window):
        super().__init__()
        self._window = window
        self._catalog: list[Stamp] = []
        self._symbols: dict = {}
        self._family = "mud"
        self._selection: Stamp | None = None
        self._maps_mark = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)

        # Boden-Chips mit echter Kachel als Symbol / ground chips with a real tile
        head_ = QLabel(tr("tiles.lbl_ground"))
        head_.setProperty("role", "section")
        lay.addWidget(head_)
        chips = QGridLayout()
        chips.setSpacing(3)
        self._chips: dict[str, QPushButton] = {}
        self._chip_group = QButtonGroup(self)
        self._chip_group.setExclusive(True)
        for i, fam in enumerate(("alle",) + FAMILIES):
            b = QPushButton(tr(f"tiles.fam_{fam}"))
            b.setCheckable(True)
            b.setIconSize(QSize(18, 18))
            b.clicked.connect(lambda _=False, f=fam: self.set_family(f))
            self._chip_group.addButton(b)
            chips.addWidget(b, i // 4, i % 4)
            self._chips[fam] = b
        lay.addLayout(chips)

        line = QHBoxLayout()
        self.kind_name = QComboBox()
        self.kind_name.addItem(tr("tiles.art_alle"), "alle")
        for kind_name in KINDS:
            self.kind_name.addItem(tr(f"tiles.art_{kind_name}"), kind_name)
        self.kind_name.currentIndexChanged.connect(self._fill)
        line.addWidget(self.kind_name, 1)
        self.sort_ = QComboBox()
        self.sort_.addItem(tr("tiles.sorte_alle"), "alle")
        self.sort_.addItem(tr("tiles.sorte_gruppen"), "gruppen")
        self.sort_.addItem(tr("tiles.sorte_einzeln"), "einzeln")
        self.sort_.addItem(tr("tiles.sorte_pakete"), "pakete")
        self.sort_.currentIndexChanged.connect(self._fill)
        line.addWidget(self.sort_, 1)
        lay.addLayout(line)

        self.search_ = QLineEdit()
        self.search_.setPlaceholderText(tr("tiles.search"))
        self.search_.setClearButtonEnabled(True)
        self.search_.textChanged.connect(self._fill)
        lay.addWidget(self.search_)

        self.raster = QListWidget()
        self.raster.setViewMode(QListView.IconMode)
        self.raster.setResizeMode(QListView.Adjust)
        self.raster.setMovement(QListView.Static)
        self.raster.setUniformItemSizes(True)
        self.raster.setIconSize(QSize(SYMBOL, SYMBOL))
        self.raster.setGridSize(QSize(SYMBOL + 8, SYMBOL + 8))
        self.raster.setSpacing(2)
        self.raster.setMinimumHeight(260)
        self.raster.setStyleSheet(
            "QListWidget { background: #11111b; border: 1px solid #313244; border-radius: 6px; }"
            "QListWidget::item { border-radius: 4px; }"
            "QListWidget::item:selected { background: #45475a; border: 2px solid #f9e2af; }"
            "QListWidget::item:hover { background: #313244; }")
        self.raster.currentItemChanged.connect(self._chosen)
        self.raster.setContextMenuPolicy(Qt.CustomContextMenu)
        self.raster.customContextMenuRequested.connect(self._context_menu)
        lay.addWidget(self.raster, 1)

        self.num = QLabel("")
        self.num.setProperty("secondary", "true")
        lay.addWidget(self.num)

        # Infokasten der Auswahl / info box of the selection
        self.info_box = QFrame()
        self.info_box.setObjectName("kachelinfo")
        self.info_box.setStyleSheet(
            "QFrame#kachelinfo { background: #181825; border: 1px solid #313244;"
            " border-radius: 6px; }")
        il = QHBoxLayout(self.info_box)
        il.setContentsMargins(8, 6, 8, 6)
        self.info_image = QLabel()
        self.info_image.setFixedSize(96, 96)
        self.info_image.setAlignment(Qt.AlignCenter)
        il.addWidget(self.info_image)
        self.info_text = QLabel(tr("tiles.none"))
        self.info_text.setWordWrap(True)
        self.info_text.setTextFormat(Qt.RichText)
        il.addWidget(self.info_text, 1)
        lay.addWidget(self.info_box)

        # Eigene Pakete: Bereich auf der Karte aufziehen und speichern.
        # Own packages: drag an area on the map and save it.
        self.package_btn = QPushButton(tr("tiles.btn_save_package"))
        self.package_btn.setCheckable(True)
        self.package_btn.setToolTip(tr("tiles.tip_save_package"))
        self.package_btn.toggled.connect(self._package_mode)
        lay.addWidget(self.package_btn)

        hint = QLabel(tr("tiles.hint"))
        hint.setWordWrap(True)
        hint.setProperty("secondary", "true")
        lay.addWidget(hint)

        self._chips[self._family].setChecked(True)

    # ------------------------------------------------------------------
    def load_data(self) -> None:
        """Katalog zur aktuellen Karte aufbauen (Kacheln haengen an ihr)."""
        w = self._window
        map_ = getattr(w, "map", None)
        mark = (id(map_), len(map_.tile_groups) if map_ is not None else 0,
                 len(map_.tile_mappings) if map_ is not None else 0)
        if mark == self._maps_mark and self._catalog:
            return
        self._maps_mark = mark
        self._symbols = {}
        # Boeden aus dem Profil von OP2MappingLib; ohne Bibliothek ordnet die
        # Palette nur nach Gruppennamen.
        # Grounds from OP2MappingLib's profile; without it only by group name.
        try:
            from ..grounds import grounds
            tm = grounds()
        except Exception:
            tm = None
        self._catalog = catalog(map_, tm)
        self._chip_symbols()
        self._fill()

    def stamp(self) -> Stamp | None:
        return self._selection

    def new_load(self, choose: str | None = None) -> None:
        """Katalog neu aufbauen (nach Speichern/Loeschen eines Pakets)."""
        self._maps_mark = None
        self._catalog = []
        self.load_data()
        if choose:
            for i in range(self.raster.count()):
                s = self.raster.item(i).data(Qt.UserRole)
                if s.package is not None and s.name == choose:
                    self.raster.setCurrentRow(i)
                    self.raster.scrollToItem(self.raster.item(i))
                    break

    def _package_mode(self, on_: bool):
        w = self._window
        if hasattr(w, "_package_frame_toggle"):
            w._package_frame_toggle(on_)

    def _context_menu(self, pos):
        it = self.raster.itemAt(pos)
        s = it.data(Qt.UserRole) if it is not None else None
        if s is None or s.package is None or not s.package.own_:
            return
        m = QMenu(self)
        path = m.addAction(tr("tiles.menu_delete_package", name=s.name))
        if m.exec(self.raster.viewport().mapToGlobal(pos)) is path:
            import packages
            if packages.own_delete(s.name):
                if self._selection is s:
                    self._selection = None
                    self.selection_changed.emit(None)
                self.new_load()

    def set_family(self, fam: str) -> None:
        if fam not in self._chips:
            fam = "alle"
        self._family = fam
        self._chips[fam].setChecked(True)
        self._fill()

    def tile_choose(self, tile: int) -> None:
        """Pipette: genau diese Einzelkachel zeigen und auswaehlen."""
        target_ = next((s for s in self._catalog if s.single and s.tile_list[0] == tile), None)
        if target_ is None:
            return
        fam = next(iter(sorted(target_.family_list)), "alle")
        self._family = fam if fam in self._chips else "alle"
        self._chips[self._family].setChecked(True)
        for combo in (self.kind_name, self.sort_):
            combo.blockSignals(True)
            combo.setCurrentIndex(0)
            combo.blockSignals(False)
        self.search_.blockSignals(True)
        self.search_.clear()
        self.search_.blockSignals(False)
        self._fill()
        for i in range(self.raster.count()):
            if self.raster.item(i).data(Qt.UserRole) is target_:
                self.raster.setCurrentRow(i)
                self.raster.scrollToItem(self.raster.item(i))
                break

    # ------------------------------------------------------------------
    def _fits(self, s: Stamp) -> bool:
        if self._family != "alle" and self._family not in s.family_list:
            return False
        kind_name = self.kind_name.currentData()
        if kind_name != "alle" and s.kind_name != kind_name:
            return False
        sort_ = self.sort_.currentData()
        if sort_ == "gruppen" and not s.group_:
            return False
        if sort_ == "einzeln" and (s.group_ or s.package is not None):
            return False
        if sort_ == "pakete" and s.package is None:
            return False
        text = self.search_.text().strip().lower()
        if text and text not in s.name.lower() and text != tr(f"tiles.art_{s.kind_name}").lower():
            return False
        return True

    def _fill(self, *_):
        old_value = self._selection
        self.raster.blockSignals(True)
        self.raster.clear()
        hits = [s for s in self._catalog if self._fits(s)]
        # Gruppen zuerst nach Art und Name, dann Einzelkacheln nach Haeufigkeit.
        # Groups first by kind and name, then single tiles by frequency.
        row = {a: i for i, a in enumerate(KINDS)}
        hits.sort(key=lambda s: (s.package is None, not s.group_, row.get(s.kind_name, 99),
                                    -s.frequency, s.name))
        new_index = -1
        for s in hits:
            it = QListWidgetItem(self._symbol(s), "")
            it.setData(Qt.UserRole, s)
            it.setToolTip(self._tooltip(s))
            self.raster.addItem(it)
            if s is old_value:
                new_index = self.raster.count() - 1
        self.raster.blockSignals(False)
        groups = sum(1 for s in hits if s.group_)
        packages_n = sum(1 for s in hits if s.package is not None)
        self.num.setText(tr("tiles.count3", p=packages_n, g=groups,
                               k=len(hits) - groups - packages_n))
        if new_index >= 0:
            self.raster.setCurrentRow(new_index)
        elif old_value is not None:
            # Auswahl bleibt bestehen, auch wenn der Filter sie ausblendet.
            pass

    def _tooltip(self, s: Stamp) -> str:
        size = f"{s.width_}×{s.height_}"
        front = "📦 " if s.package is not None else ""
        return f"{front}{s.display_name}  ·  {size}  ·  {tr('tiles.art_' + s.kind_name)}"

    def _chosen(self, it, _old=None):
        s = it.data(Qt.UserRole) if it is not None else None
        self._selection = s
        self._info_show(s)
        self.selection_changed.emit(s)

    # ------------------------------------------------------------------
    def img_(self, s: Stamp, with_ground: bool = False) -> QPixmap | None:
        """Volles Bild des Stempels (32 px je Kachel). Bei Paketen bleiben die
        Bodenzellen leer -- oder zeigen mit `mit_boden` den passenden Boden.
        Full stamp image; package ground cells stay empty unless `mit_boden`."""
        w = self._window
        pm = QPixmap(s.width_ * TILE, s.height_ * TILE)
        pm.fill(QColor(0, 0, 0, 0))
        p = QPainter(pm)
        ground = self.representative(next(iter(s.family_list))) if (with_ground and s.package is not None) else None
        for y in range(s.height_):
            for x in range(s.width_):
                tile = s.tile(x, y)
                k = None
                if tile >= 0 and hasattr(w, "_tile_pixmap"):
                    k = w._tile_pixmap(tile)
                elif ground is not None:
                    k = ground
                if k is not None:
                    p.drawPixmap(x * TILE, y * TILE, k)
        p.end()
        return pm

    def _symbol(self, s: Stamp) -> QIcon:
        icon = self._symbols.get(id(s))
        if icon is not None:
            return icon
        full = self.img_(s, with_ground=True)
        box = QPixmap(SYMBOL, SYMBOL)
        box.fill(QColor(0, 0, 0, 0))
        small = full.scaled(SYMBOL, SYMBOL, Qt.KeepAspectRatio,
                            Qt.FastTransformation if s.width_ * s.height_ == 1
                            else Qt.SmoothTransformation)
        p = QPainter(box)
        p.drawPixmap((SYMBOL - small.width()) // 2, (SYMBOL - small.height()) // 2, small)
        if s.group_ or s.package is not None:
            # Kleine Ecke: gelb = Gruppe, blau = Paket / corner mark
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(137, 180, 250, 230) if s.package is not None
                       else QColor(249, 226, 175, 220))
            p.drawPolygon(QPolygonF([QPointF(SYMBOL - 12, 0), QPointF(SYMBOL, 0),
                                     QPointF(SYMBOL, 12)]))
        p.end()
        icon = QIcon(box)
        self._symbols[id(s)] = icon
        return icon

    def _chip_symbols(self):
        """Jeder Boden-Chip zeigt seine haeufigste Kachel."""
        for fam, b in self._chips.items():
            candidates = [s for s in self._catalog
                          if s.single and s.kind_name == "boden" and fam in s.family_list]
            if fam == "alle" or not candidates:
                b.setIcon(QIcon())
                continue
            best = max(candidates, key=lambda s: s.frequency)
            pm = self._window._tile_pixmap(best.tile_list[0])
            b.setIcon(QIcon(pm) if pm is not None else QIcon())

    def representative(self, fam: str) -> QPixmap | None:
        """Haeufigste reine Kachel eines Bodens (fuer Pinselknoepfe)."""
        candidates = [s for s in self._catalog
                      if s.single and s.kind_name == "boden" and fam in s.family_list]
        if not candidates:
            return None
        best = max(candidates, key=lambda s: s.frequency)
        return self._window._tile_pixmap(best.tile_list[0])

    def _info_show(self, s: Stamp | None):
        if s is None:
            self.info_image.clear()
            self.info_text.setText(tr("tiles.none"))
            return
        import celltypes as ct
        full = self.img_(s, with_ground=True)
        self.info_image.setPixmap(full.scaled(96, 96, Qt.KeepAspectRatio,
                                             Qt.FastTransformation if full.width() <= 96
                                             else Qt.SmoothTransformation))
        classes = []
        for k in dict.fromkeys(s.tile_list):
            if int(k) < 0:
                continue
            zt = ct.default_cell_type(int(k), fallback=-1)
            if zt is not None and zt >= 0:
                name = tr("terrain.speed_" + ct.speed_class(zt))
                if name not in classes:
                    classes.append(name)
        grounds = ", ".join(tr(f"tiles.fam_{f}") for f in FAMILIES if f in s.family_list)
        title_ = s.name if (s.group_ or s.package is not None) else tr("tiles.single", n=s.tile_list[0])
        line_list = [f"<b>{title_}</b>",
                  tr("tiles.info_size", w=s.width_, h=s.height_, kind_name=tr(f"tiles.art_{s.kind_name}")),
                  tr("tiles.info_ground", grounds=grounds or "–")]
        if classes:
            line_list.append(tr("tiles.info_pass", classes=", ".join(classes)))
        if s.package is not None:
            line_list.append(tr("tiles.info_paket_eigen") if s.package.own_
                          else tr("tiles.info_paket_quelle", source_name=s.package.source_name))
        self.info_text.setText("<br>".join(line_list))

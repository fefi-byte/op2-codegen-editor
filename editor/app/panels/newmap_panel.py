"""Panel "Neue Karte": Gelaende aus einem Seed erzeugen -- in der Seitenleiste.

Bewusst kein Dialog: die erzeugte Karte wird direkt in der grossen Kartenansicht
aufgebaut, damit man sie in voller Groesse begutachten kann statt in einem
Briefmarkenfeld. Das Panel taucht nur auf, solange man es ueber das Menue
geoeffnet hat, und verschwindet mit "Uebernehmen" oder "Verwerfen".

"New map" panel: generate terrain from a seed -- in the sidebar. Deliberately
not a dialog: the generated map is built directly in the main map view so it
can be inspected at full size. The panel only exists while opened from the
menu and disappears on "keep" or "discard".
"""
from __future__ import annotations

import os
import time

import numpy as np
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QFrame, QGridLayout, QProgressBar, QSlider, QScrollArea

from ..common import *
from ..net_worker import NetWorker
from ..style import apply_role
from .feature_list import FeatureList
from .. import maplib

import mapgen

# Auswaehlbare Kartengroessen -- die Breite steckt als Zweierpotenz im
# Dateikopf, deshalb keine freien Werte.
# Selectable map sizes -- the width is stored as a power of two in the file
# header, hence no free values.
# Outpost 2 laedt hoechstens 1024 x 512. Outpost 2 loads at most 1024 x 512.
SIZES = [(64, 64), (128, 64), (128, 128), (256, 128), (256, 256), (512, 256), (512, 512), (1024, 512)]

TEMPLATE_KEYS = ["plains", "canyon", "desert", "islands", "ice", "newterra", "netz"]
# "veg" = bewachsener Fels -- OP2 kennt kein Grasland, aber diese Kacheln
# bilden im Original zusammenhaengende bewachsene Flaechen.
# "veg" = overgrown rock -- OP2 has no grassland, but these tiles form
# coherent overgrown areas in the original maps.
FAMILY_KEYS = ["mud", "veg", "roc", "san", "sno"]

# Gruppen, die beim ersten Oeffnen aufgeklappt sind; selten genutzte (Vulkane,
# Rechnen, Rechendetails) bleiben zu. Danach gilt [ui] neue_karte_offen.
# Groups open on first use; rarely used ones stay closed.
DEFAULT_OPEN = frozenset({"gelaende", "formen", "spieler"})


class NewMapPanel(QWidget):
    def __init__(self, window):
        super().__init__()
        self._window = window
        self._result: mapgen.GeneratedMap | None = None
        self._busy = False
        self._backup = None
        # Gelernter Generator: laufende Rechnung, letzte Skizze und ob nach dem
        # Abbruch gleich neu begonnen werden soll.
        # Learned generator: running computation, last sketch, and whether to
        # restart right after cancelling.
        self._worker: NetWorker | None = None
        self._sketch = None                     # (Parameter, Skizze)
        self._again: str | None = None
        # Parameter der Karte, die gerade fertig im Fenster liegt: fuer dieselbe
        # Karte (nur "Gut erzeugen") keine grobe Karte darueberlegen.
        # Parameters of the finished map in the window: no rough map over it.
        self._shown = None
        self._progress_start: tuple[float, float] | None = None   # (Zeit, Anteil)

        # Aufbau (editor#52): oben fest Groesse/Vorlage/Seed, in der Mitte
        # einklappbare Gruppen (scrollen nur dort), unten fest Vorschau,
        # Fortschritt, Ergebnis und die Knoepfe -- auch bei kleiner Fensterhoehe
        # bleiben Uebernehmen/Verwerfen sichtbar.
        # Layout: size/template/seed fixed at the top, collapsible groups in the
        # middle (only they scroll), preview, progress, result and the buttons
        # fixed at the bottom -- keep/discard stay visible at small heights.
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(4)
        # Formularzeile je Feld, damit Zeilen ueber Gruppen hinweg ein- und
        # ausgeblendet werden koennen. Form row per field across the groups.
        self._rows: dict[QWidget, QFormLayout] = {}
        self._groups: dict[str, tuple[QPushButton, QWidget]] = {}
        self._row_box: dict[QWidget, QWidget] = {}

        top = QFormLayout()
        top.setContentsMargins(8, 0, 0, 0)
        top.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.size_combo = QComboBox()
        self.size_combo.setObjectName("newmap_size")
        for w, h in SIZES:
            self.size_combo.addItem(f"{w} × {h}", (w, h))
        self.size_combo.setCurrentIndex(2)
        self.size_combo.setToolTip(tr("newmap.size_hint"))
        self._add_row(top, tr("newmap.lbl_size"), self.size_combo)

        self.template = QComboBox()
        self.template.setObjectName("newmap_template")
        for key in TEMPLATE_KEYS:
            self.template.addItem(tr(f"newmap.tpl_{key}"), key)
        # Standard ist das gelernte Modell, wenn es laufen kann.
        # The learned model is the default when it can run.
        if maplib.learned_available():
            self.template.setCurrentIndex(TEMPLATE_KEYS.index("netz"))
        self.template.currentIndexChanged.connect(self._apply_template)
        self.template.setToolTip(tr("newmap.template_hint"))
        self._add_row(top, tr("newmap.lbl_template"), self.template)

        seed_row = QHBoxLayout()
        seed_row.setContentsMargins(0, 0, 0, 0)
        self.seed = QSpinBox()
        self.seed.setObjectName("newmap_seed")
        self.seed.setRange(0, 999999)
        self.seed.setValue(1234)
        self.seed.setToolTip(tr("newmap.seed_hint"))
        seed_row.addWidget(self.seed, 1)
        dice = QPushButton(tr("newmap.btn_dice"))
        dice.setObjectName("newmap_dice")
        dice.setToolTip(tr("newmap.dice_hint"))
        dice.clicked.connect(self._roll_seed)
        seed_row.addWidget(dice)
        holder = QWidget()
        holder.setLayout(seed_row)
        self._add_row(top, tr("newmap.lbl_seed"), holder)
        root.addLayout(top)

        scroll = QScrollArea()
        scroll.setObjectName("newmap_scroll")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setMinimumHeight(60)
        self.scroll = scroll
        inner = QWidget()
        groups = QVBoxLayout(inner)
        groups.setContentsMargins(0, 0, 0, 0)
        groups.setSpacing(2)

        # --- Gelaende / terrain ---
        form = self._group(groups, "gelaende")
        self.mix_sliders: dict[str, QSlider] = {}
        self.mix_values: dict[str, QLabel] = {}
        for key in FAMILY_KEYS:
            slider = QSlider(Qt.Horizontal)
            slider.setRange(0, 100)
            slider.setToolTip(tr("newmap.mix_hint"))
            box, value = self._value_box(slider, None)
            self._add_row(form, tr(f"newmap.fam_{key}"), box)
            self.mix_sliders[key] = slider
            if key == "sno":
                self._sno_box = box
            self.mix_values[key] = value

        self.roughness = QSlider(Qt.Horizontal)
        self.roughness.setRange(0, 100)
        # Vorgabe 0: gemessen verdoppelt eine zerkluefte Biomgrenze die
        # Kachelfehler, ohne dass die Karte dadurch interessanter wird.
        # Default 0: measured, a rugged biome border doubles the tile errors
        # without making the map more interesting.
        self.roughness.setValue(0)
        self.roughness.setToolTip(tr("newmap.roughness_hint"))
        self._add_row(form, tr("newmap.lbl_roughness"), self._pct_box(self.roughness))

        # Mindestgroesse eines Bioms: kleinere Flecken gehen im Nachbarbiom
        # auf, statt als Sprenkel stehen zu bleiben.
        # Minimum biome size: smaller patches dissolve into the neighbouring
        # biome instead of remaining as speckles.
        self.min_biome = QSlider(Qt.Horizontal)
        self.min_biome.setRange(0, 40)          # Zehntelprozent der Kartenflaeche
        self.min_biome.setValue(6)
        self.min_biome.setToolTip(tr("newmap.min_biome_hint"))
        min_box, self.min_biome_value = self._value_box(self.min_biome, None)
        self._min_box = min_box
        self._add_row(form, tr("newmap.lbl_min_biome"), min_box)

        # Gelernter Generator: wie oft die Biome wechseln.
        # Learned generator: how often the biomes change.
        self.biome_rest = QSlider(Qt.Horizontal)
        self.biome_rest.setRange(0, 100)
        self.biome_rest.setToolTip(tr("newmap.biom_ruhe_hint"))
        rest_box, self.biome_rest_value = self._value_box(self.biome_rest, None)
        self.biome_rest_value.setText("0 %")
        self._rest_box = rest_box
        self._add_row(form, tr("newmap.lbl_biom_ruhe"), rest_box)

        # Gelernter Generator: grosse Hochflaechen und Kessel, an deren Klippen
        # die Boeden wechseln. Large uplands and basins, grounds change at cliffs.
        self.large_shape = QSlider(Qt.Horizontal)
        self.large_shape.setRange(0, 100)
        self.large_shape.setToolTip(tr("newmap.grossform_hint"))
        self._add_row(form, tr("newmap.lbl_grossform"), self._pct_box(self.large_shape))
        # Gelernter Generator: Verlauf ueber die Karte -- Boden und Gelaende
        # wandern von einem Ende zum anderen. Learned: a gradient across the map.
        self.history_ = QComboBox()
        self.history_.addItem(tr("newmap.verlauf_aus"), "")
        for key in mapgen.HISTORIES:
            self.history_.addItem(tr(f"newmap.verlauf_{key.replace('-', '_')}"), key)
        self.history_.setToolTip(tr("newmap.verlauf_hint"))
        self._add_row(form, tr("newmap.lbl_verlauf"), self.history_)
        self.history_ends = []
        for end_part in ("anfang", "ende"):
            line = QHBoxLayout()
            line.setContentsMargins(0, 0, 0, 0)
            ground = QComboBox()
            ground.addItem(tr("newmap.verlauf_mischung"), "")
            for key in ("mud", "roc", "san"):
                ground.addItem(tr(f"newmap.verlauf_{key}"), key)
            terrain = QSlider(Qt.Horizontal)
            terrain.setRange(0, 100)
            terrain.setValue(50)
            terrain.setToolTip(tr("newmap.verlauf_gelaende_hint"))
            line.addWidget(ground)
            line.addWidget(QLabel(tr("newmap.verlauf_flach")))
            line.addWidget(terrain, 1)
            line.addWidget(QLabel(tr("newmap.verlauf_bergig")))
            box = QWidget()
            box.setLayout(line)
            self._add_row(form, tr(f"newmap.lbl_verlauf_{end_part}"), box)
            self.history_ends.append((box, ground, terrain))

        # Gelernter Generator: Krater, Risse, Truemmer. Learned: decorations.
        self.deco = {}
        for key in ("krater", "risse", "truemmer"):
            slider_ = QSlider(Qt.Horizontal)
            slider_.setRange(0, 100)
            slider_.setToolTip(tr(f"newmap.{key}_hint"))
            self._add_row(form, tr(f"newmap.lbl_{key}"), self._pct_box(slider_))
            self.deco[key] = slider_
        self.terrain_rest = QSlider(Qt.Horizontal)
        self.terrain_rest.setRange(0, 100)
        self.terrain_rest.setToolTip(tr("newmap.gelaende_ruhe_hint"))
        self._add_row(form, tr("newmap.lbl_gelaende_ruhe"), self._pct_box(self.terrain_rest))

        # Gelernter Generator: dunkle Lavakerne in den Felsgebieten.
        # Learned generator: dark lava cores in the rock areas.
        self.lava_rock = QSlider(Qt.Horizontal)
        self.lava_rock.setRange(0, 100)
        self.lava_rock.setValue(50)
        self.lava_rock.setToolTip(tr("newmap.lavafels_hint"))
        self._add_row(form, tr("newmap.lbl_lavafels"), self._pct_box(self.lava_rock))

        # --- Formen / shapes ---
        form = self._group(groups, "formen")
        self.symmetry = QComboBox()
        for mode in mapgen.SYMMETRIES:
            self.symmetry.addItem(tr(f"newmap.sym_{mode}"), mode)
        self.symmetry.setToolTip(tr("newmap.symmetry_hint"))
        self._add_row(form, tr("newmap.lbl_symmetry"), self.symmetry)

        # Klippen: Hochflaechen mit Kantenstempeln. Nur Erde/Sand haben
        # passende Stempel, deshalb entstehen Plateaus bevorzugt dort.
        # Cliffs: plateaus with edge stamps. Only dirt/sand have matching
        # stamps, so plateaus prefer those areas.
        self.cliffs = QSlider(Qt.Horizontal)
        self.cliffs.setRange(0, 40)
        self.cliffs.setToolTip(tr("newmap.cliffs_hint"))
        self._add_row(form, tr("newmap.lbl_cliffs"), self._pct_box(self.cliffs))

        # Berge und Bauland: Flaechenanteil der Bergketten, wie eng die Stufen
        # stehen, und wie viele Schluchten (kein Bauplatz), Taeler und
        # Hochebenen (Bauplatz) es gibt.
        # Mountains and building ground: area share, how tight the terraces
        # are, and the number of gorges (no building), valleys and plateaus
        # (building).
        self.mountains = QSlider(Qt.Horizontal)
        self.mountains.setRange(0, 40)
        self.mountains.setToolTip(tr("newmap.berge_hint"))
        mountains_box, self.mountains_value = self._value_box(self.mountains, None)
        self.mountains_value.setText("0 %")
        self._add_row(form, tr("newmap.lbl_berge"), mountains_box)
        self.mountain_density = QSlider(Qt.Horizontal)
        self.mountain_density.setRange(0, 100)
        self.mountain_density.setValue(80)
        self.mountain_density.setToolTip(tr("newmap.berg_dichte_hint"))
        self._add_row(form, tr("newmap.lbl_berg_dichte"), self._pct_box(self.mountain_density))
        self.zones: dict[str, QSpinBox] = {}
        for key, preset in (("schluchten", 1), ("taeler", 1), ("hochebenen", 0)):
            field_ = QSpinBox()
            field_.setRange(0, 6)
            field_.setValue(preset)
            field_.setToolTip(tr(f"newmap.{key}_hint"))
            self._add_row(form, tr(f"newmap.lbl_{key}"), field_)
            self.zones[key] = field_
        self.mountain_rocks = QCheckBox(tr("newmap.berg_felsen"))
        self.mountain_rocks.setChecked(True)
        self.mountain_rocks.setToolTip(tr("newmap.berg_felsen_hint"))
        self._add_row(form, "", self.mountain_rocks)

        # Streugut: Steine, Risse und Krater im passenden Biom. Die Mitte des
        # Reglers entspricht der Dichte der Originalkarten (rund 3 %).
        # Scatter: stones, cracks and craters in the matching biome. The middle
        # of the slider matches the density of the original maps (about 3 %).
        self.details = QSlider(Qt.Horizontal)
        self.details.setRange(0, 100)
        self.details.setValue(50)
        self.details.setToolTip(tr("newmap.details_hint"))
        self._add_row(form, tr("newmap.lbl_details"), self._pct_box(self.details))

        # Gelaendemerkmale: der Gegenpol zum Seed. Statt alles zu wuerfeln
        # beschreibt man grob, was vorkommen soll -- ein Tal, ein Berg -- und
        # der Zufall arbeitet drumherum.
        # Terrain features: the counterweight to the seed. Instead of rolling
        # everything you roughly describe what should be there -- a valley, a
        # mountain -- and the randomness works around it.
        self.features = FeatureList(self)
        self.features.changed.connect(self._schedule)
        self._add_row(form, tr("newmap.lbl_features"), self.features)

        # --- Spieler / players ---
        form = self._group(groups, "spieler")
        self.spawns = QSpinBox()
        self.spawns.setRange(0, 8)
        self.spawns.setValue(2)
        self.spawns.setToolTip(tr("newmap.spawns_hint"))
        self._add_row(form, tr("newmap.lbl_spawns"), self.spawns)
        # Anordnung der Startpunkte (OP2MappingLib spawn_layout): verteilt (weg vom Rand,
        # gleiche Umgebung), Ring um die Mitte, wie bisher.
        # Spawn layout: spread (away from the edge, equal surroundings), ring, classic.
        self.spawn_layout = QComboBox()
        for key, value_ in (("verteilt", 0), ("ring", 1), ("klassisch", 2)):
            self.spawn_layout.addItem(tr(f"newmap.spawn_layout_{key}"), value_)
        self.spawn_layout.setToolTip(tr("newmap.spawn_layout_hint"))
        self._add_row(form, tr("newmap.lbl_spawn_layout"), self.spawn_layout)

        # --- Vulkane & Ressourcen / volcanoes & resources ---
        # Platz fuer die Ressourcen-Regler aus editor#51.
        # Room for the resource sliders of editor#51.
        form = self._group(groups, "vulkane")
        self.volcanoes = QSpinBox()
        self.volcanoes.setRange(0, 4)
        self.volcanoes.setToolTip(tr("newmap.volcanoes_hint"))
        self._add_row(form, tr("newmap.lbl_volcanoes"), self.volcanoes)
        # Gelernter Generator: Vulkane je Groesse. Learned: volcanoes per size.
        volcano_row = QHBoxLayout()
        volcano_row.setContentsMargins(0, 0, 0, 0)
        self.volcano_sizes = []
        for key in ("klein", "mittel", "gross"):
            field_ = QSpinBox()
            field_.setRange(0, 6)
            field_.setToolTip(tr("newmap.vulkan_hint"))
            volcano_row.addWidget(QLabel(tr(f"newmap.vulkan_{key}")))
            volcano_row.addWidget(field_, 1)
            self.volcano_sizes.append(field_)
        self._volcano_box = QWidget()
        self._volcano_box.setLayout(volcano_row)
        self._add_row(form, tr("newmap.lbl_volcanoes"), self._volcano_box)
        # Lavazone um die Vulkane als Lavafelder der Mission (editor#50):
        # Standard aus, Lavafelder setzt man sonst selbst. Nur Missionsdaten,
        # das Kartenbild bleibt gleich -- deshalb ohne Neuberechnung.
        # Lava zone around volcanoes as the mission's lava fields: off by
        # default. Mission data only, so no recomputation.
        self.volcano_lava = QCheckBox(tr("newmap.vulkan_lavazone"))
        self.volcano_lava.setChecked(False)
        self.volcano_lava.setToolTip(tr("newmap.vulkan_lavazone_hint"))
        self._add_row(form, "", self.volcano_lava)
        self._build_resources(form)

        # --- Rechnen (nur gelernter Generator) / computation (learned only) ---
        form = self._group(groups, "rechnen")
        self.net_threads = QSpinBox()
        self.net_threads.setRange(0, max(os.cpu_count() or 4, maplib.threads_preset()))
        self.net_threads.setSpecialValueText(
            tr("newmap.netz_threads_auto", n=maplib.threads_preset()))
        self.net_threads.setToolTip(tr("newmap.netz_threads_hint"))
        self.net_threads.setValue(appconfig.net_threads())
        self.net_threads.valueChanged.connect(appconfig.set_net_threads)
        self._add_row(form, tr("newmap.lbl_netz_threads"), self.net_threads)
        # Rechnen auf automatisch / CPU / GPU (editor#41, OML "device").
        # Compute on automatic / CPU / GPU.
        self.net_device = QComboBox()
        for key, value_ in (("newmap.rechnen_auto", 0), ("newmap.rechnen_cpu", 1),
                            ("newmap.rechnen_gpu", 2)):
            self.net_device.addItem(tr(key), value_)
        self.net_device.setToolTip(tr("newmap.rechnen_auf_hint"))
        self.net_device.setCurrentIndex(max(0, self.net_device.findData(appconfig.compute_device())))
        self.net_device.currentIndexChanged.connect(
            lambda _i: appconfig.set_compute_device(self.net_device.currentData()))
        self._add_row(form, tr("newmap.lbl_rechnen_auf"), self.net_device)

        groups.addStretch(1)
        scroll.setWidget(inner)
        root.addWidget(scroll, 1)

        # --- unten fest / fixed at the bottom ---
        bottom = QWidget()
        bottom.setObjectName("newmap_bottom")
        bottom_lay = QVBoxLayout(bottom)
        bottom_lay.setContentsMargins(0, 0, 0, 0)
        bottom_lay.setSpacing(3)

        # Gelernter Generator: Sofortvorschau, Fortschritt, gute Stufe.
        # Learned generator: instant preview, progress, good quality.
        self.net_box = QWidget()
        self.net_box.setObjectName("newmap_net_box")
        net = QVBoxLayout(self.net_box)
        net.setContentsMargins(0, 0, 0, 0)
        net.setSpacing(3)
        self.net_image = QLabel()
        self.net_image.setObjectName("newmap_preview")
        self.net_image.setAlignment(Qt.AlignCenter)
        self.net_image.setToolTip(tr("newmap.preview_hint"))
        net.addWidget(self.net_image)
        net_row = QHBoxLayout()
        self.net_bar = QProgressBar()
        self.net_bar.setObjectName("newmap_progress")
        self.net_bar.setRange(0, 100)
        net_row.addWidget(self.net_bar, 1)
        self.net_good = QPushButton(tr("newmap.netz_gut"))
        self.net_good.setObjectName("newmap_good")
        self.net_good.setToolTip(tr("newmap.netz_gut_hint"))
        self.net_good.clicked.connect(lambda: self._net_start("gut"))
        net_row.addWidget(self.net_good)
        self.net_stop = QPushButton(tr("newmap.netz_stop"))
        self.net_stop.setObjectName("newmap_stop")
        self.net_stop.clicked.connect(self._net_cancel)
        net_row.addWidget(self.net_stop)
        net.addLayout(net_row)
        bottom_lay.addWidget(self.net_box)

        self.stats = QLabel("")
        self.stats.setObjectName("newmap_stats")
        self.stats.setWordWrap(True)
        self.stats.setProperty("secondary", "true")
        bottom_lay.addWidget(self.stats)

        # Rechendetails (Gerechnet auf, Hash, Zeiten, Kopieren) in einer
        # aufklappbaren Zeile; zugeklappt stehen sie im Tooltip (editor#45, #52).
        # Computation details in a collapsible row; collapsed they are in the tooltip.
        self.info_toggle = QPushButton()
        self.info_toggle.setObjectName("newmap_info_toggle")
        self.info_toggle.setCheckable(True)
        apply_role(self.info_toggle, "group")
        self.info_box = QWidget()
        self.info_box.setObjectName("newmap_info_box")
        info_lay = QVBoxLayout(self.info_box)
        info_lay.setContentsMargins(12, 0, 0, 0)
        info_lay.setSpacing(2)
        self.net_device_used = QLabel("")
        self.net_device_used.setWordWrap(True)
        self.net_device_used.setProperty("secondary", "true")
        self.net_device_used.setToolTip(tr("newmap.rechnen_auf_hint"))
        info_lay.addWidget(self.net_device_used)
        # Hash der fertigen Karte und Zeiten (editor#45): markierbar, Knopf kopiert.
        # Map hash and timings: selectable text, the button copies it.
        info_row = QHBoxLayout()
        self.net_info = QLabel("")
        self.net_info.setWordWrap(True)
        self.net_info.setProperty("secondary", "true")
        self.net_info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.net_info.setToolTip(tr("newmap.info_hint"))
        info_row.addWidget(self.net_info, 1)
        self.net_info_copy = QPushButton(tr("newmap.info_kopieren"))
        self.net_info_copy.setObjectName("newmap_info_copy")
        self.net_info_copy.setToolTip(tr("newmap.info_kopieren_hint"))
        self.net_info_copy.setEnabled(False)
        self.net_info_copy.clicked.connect(self._copy_info)
        info_row.addWidget(self.net_info_copy)
        info_lay.addLayout(info_row)
        open_ = appconfig.newmap_open_groups(DEFAULT_OPEN)
        self.info_toggle.setChecked("info" in open_)
        self.info_box.setVisible("info" in open_)
        self.info_toggle.toggled.connect(self._on_info_toggle)
        bottom_lay.addWidget(self.info_toggle)
        bottom_lay.addWidget(self.info_box)
        self._update_info_toggle()

        # Die Erklaerung steht im Tooltip der Knoepfe statt als Text im Panel.
        # The explanation sits in the buttons' tooltip instead of panel text.
        buttons = QHBoxLayout()
        self.keep_btn = QPushButton(tr("newmap.btn_keep"))
        self.keep_btn.setObjectName("newmap_keep")
        self.keep_btn.setToolTip(tr("newmap.keep_hint"))
        self.keep_btn.clicked.connect(self.keep)
        apply_role(self.keep_btn, "primary")
        buttons.addWidget(self.keep_btn)
        self.cancel_btn = QPushButton(tr("newmap.btn_discard"))
        self.cancel_btn.setObjectName("newmap_discard")
        self.cancel_btn.setToolTip(tr("newmap.discard_hint"))
        self.cancel_btn.clicked.connect(self.discard)
        apply_role(self.cancel_btn, "danger")
        buttons.addWidget(self.cancel_btn)
        bottom_lay.addLayout(buttons)
        root.addWidget(bottom)
        self._preview_pix: QPixmap | None = None
        self._align_labels()
        # Erst nach dem Aufbau die Prozentanzeigen fuellen.
        # Fill the percentage labels once everything exists.
        self._on_min_biome_label()

        # Neu erzeugen erst kurz nach der letzten Aenderung -- die Karte wird
        # ja komplett neu aufgebaut.
        # Regenerate shortly after the last change -- the whole map is rebuilt.
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(400)
        self._timer.timeout.connect(self._regenerate)
        # Ein laufender Thread darf das Programmende nicht ueberleben.
        # A running thread must not outlive the program.
        QApplication.instance().aboutToQuit.connect(self.finish_run)
        for widget in (self.size_combo, self.symmetry, self.spawn_layout):
            widget.currentIndexChanged.connect(self._schedule)
        for widget in (self.seed, self.spawns, self.volcanoes):
            widget.valueChanged.connect(self._schedule)
        self.roughness.valueChanged.connect(self._schedule)
        self.cliffs.valueChanged.connect(self._schedule)
        self.mountains.valueChanged.connect(self._on_mountains)
        self.mountain_density.valueChanged.connect(self._schedule)
        self.mountain_rocks.toggled.connect(self._schedule)
        for field_ in self.zones.values():
            field_.valueChanged.connect(self._schedule)
        self.details.valueChanged.connect(self._schedule)
        self.min_biome.valueChanged.connect(self._on_min_biome)
        self.biome_rest.valueChanged.connect(self._on_biome_rest)
        self.lava_rock.valueChanged.connect(self._schedule)
        self.large_shape.valueChanged.connect(self._schedule)
        self.terrain_rest.valueChanged.connect(self._schedule)
        for slider_ in self.deco.values():
            slider_.valueChanged.connect(self._schedule)
        self.history_.currentIndexChanged.connect(self._on_history)
        for _box, ground, terrain in self.history_ends:
            ground.currentIndexChanged.connect(self._schedule)
            terrain.valueChanged.connect(self._schedule)
        for field_ in self.volcano_sizes:
            field_.valueChanged.connect(self._schedule)
        self.volcano_lava.toggled.connect(self._on_volcano_lava)
        for slider in self.mix_sliders.values():
            slider.valueChanged.connect(self._on_mix_changed)

    # ------------------------------------------------------------------
    # Aufbau-Helfer (editor#52). Layout helpers.

    def _add_row(self, form: QFormLayout, label: str, field: QWidget) -> None:
        """Zeile anlegen und merken, in welchem Formular sie steht.
        Add a row and remember which form holds it."""
        form.addRow(label, field)
        self._rows[field] = form

    def _row_field(self, widget: QWidget) -> QWidget:
        """Feld der Formularzeile zu einem Regler (der Regler steckt oft mit
        seiner Prozentanzeige in einem Kasten). Row field for a control."""
        return self._row_box.get(widget, widget)

    def _set_row(self, widget: QWidget, on: bool) -> None:
        field = self._row_field(widget)
        self._rows[field].setRowVisible(field, on)

    def _row_visible(self, widget: QWidget) -> bool:
        """Ob die Zeile des Felds eingeblendet ist (unabhaengig davon, ob ihre
        Gruppe gerade zugeklappt ist). Whether the field's row is shown."""
        field = self._row_field(widget)
        return self._rows[field].isRowVisible(field)

    def _value_box(self, slider: QSlider, fmt):
        """Regler mit Wertanzeige rechts daneben. ``fmt`` None: die Anzeige
        setzt ein eigener Handler. Slider with a value label on its right."""
        value = QLabel("")
        value.setMinimumWidth(42)
        value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(slider, 1)
        row.addWidget(value)
        box = QWidget()
        box.setLayout(row)
        box.setToolTip(slider.toolTip())
        self._row_box[slider] = box
        if fmt is not None:
            slider.valueChanged.connect(lambda v, l=value: l.setText(fmt(v)))
            value.setText(fmt(slider.value()))
        return box, value

    def _pct_box(self, slider: QSlider) -> QWidget:
        """Regler mit einheitlicher Prozentanzeige. Slider with a % label."""
        return self._value_box(slider, lambda v: f"{v} %")[0]

    def _group(self, parent: QVBoxLayout, key: str) -> QFormLayout:
        """Einklappbare Gruppe mit Kopfzeile; offen/zu steht in der config.ini.
        Collapsible group with a header; open/closed is kept in config.ini."""
        head = QPushButton()
        head.setObjectName(f"newmap_gruppe_{key}")
        head.setCheckable(True)
        head.setToolTip(tr(f"newmap.gruppe_{key}_hint"))
        apply_role(head, "group")
        body = QWidget()
        body.setObjectName(f"newmap_gruppe_{key}_inhalt")
        form = QFormLayout(body)
        form.setContentsMargins(8, 0, 0, 4)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        open_ = key in appconfig.newmap_open_groups(DEFAULT_OPEN)
        head.setChecked(open_)
        body.setVisible(open_)
        head.toggled.connect(lambda on, k=key: self._on_group_toggle(k, on))
        parent.addWidget(head)
        parent.addWidget(body)
        self._groups[key] = (head, body)
        self._group_text(key)
        return form

    def _align_labels(self) -> None:
        """Beschriftungsspalte aller Gruppen gleich breit. Same label width."""
        labels = []
        for field, form in self._rows.items():
            label = form.labelForField(field)
            if isinstance(label, QLabel) and label.text():
                labels.append(label)
        width = max((l.sizeHint().width() for l in labels), default=0)
        for label in labels:
            label.setMinimumWidth(width)

    def _scale_preview(self) -> None:
        """Vorschau an die Panelhoehe anpassen: bei kleinem Fenster kleiner,
        damit die Regler Platz behalten. Preview shrinks in small windows."""
        if self._preview_pix is None:
            return
        height = max(50, min(150, (self.height() - 450) // 2))
        self.net_image.setPixmap(self._preview_pix.scaled(
            max(120, self.width() - 24), height, Qt.KeepAspectRatio, Qt.FastTransformation))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._scale_preview()

    def _group_text(self, key: str) -> None:
        head, _body = self._groups[key]
        arrow = "▾" if head.isChecked() else "▸"
        # "&" waere sonst ein Tastenkuerzel. "&" would otherwise be a mnemonic.
        head.setText(f"{arrow}  " + tr(f"newmap.gruppe_{key}").replace("&", "&&"))

    def _on_group_toggle(self, key: str, on: bool) -> None:
        head, body = self._groups[key]
        body.setVisible(on)
        self._group_text(key)
        self._save_open()

    def _on_info_toggle(self, on: bool) -> None:
        self.info_box.setVisible(on)
        self._update_info_toggle()
        self._save_open()

    def _save_open(self) -> None:
        open_ = {k for k, (head, _b) in self._groups.items() if head.isChecked()}
        if self.info_toggle.isChecked():
            open_.add("info")
        appconfig.set_newmap_open_groups(open_)

    def set_group_open(self, key: str, on: bool) -> None:
        """Gruppe auf- oder zuklappen (auch "info"). Open or close a group."""
        head = self.info_toggle if key == "info" else self._groups[key][0]
        head.setChecked(on)

    def group_open(self, key: str) -> bool:
        head = self.info_toggle if key == "info" else self._groups[key][0]
        return head.isChecked()

    def _update_info_toggle(self) -> None:
        """Kopf der Rechendetails; zugeklappt zeigt der Tooltip den Inhalt.
        Header of the computation details; collapsed, the tooltip shows them."""
        arrow = "▾" if self.info_toggle.isChecked() else "▸"
        self.info_toggle.setText(f"{arrow}  {tr('newmap.gruppe_info')}")
        lines = [t for t in (self.net_device_used.text(), self.net_info.text()) if t]
        self.info_toggle.setToolTip("\n".join(lines) or tr("newmap.gruppe_info_hint"))

    # ------------------------------------------------------------------
    # Ressourcen (editor#51): Erz-Baken, Magmaschlote, Fumarolen. Die Fundorte
    # rechnet OP2MappingLib; gesetzt werden normale Objekte. Aendern der Regler
    # rechnet nur die Fundorte neu, nicht die Karte.
    # Resources: sites from OP2MappingLib, placed as ordinary objects. The
    # sliders only recompute the sites, not the map.

    # (Schluessel, Spalte) der Zahlenfelder. Spin boxes by (key, column).
    _RES_ROWS = (("erz", ("erz_anzahl", "erz_dichte", "erz_reich")),
                 ("selten", ("selten_anzahl", None, None)),
                 ("schlote", ("schlote_anzahl", "schlote_dichte", None)),
                 ("fumarolen", ("fumarolen_anzahl", "fumarolen_dichte", None)))

    def _build_resources(self, form: QFormLayout) -> None:
        values = self._window.resource_settings()
        self._res_offset = 0
        self._res_backup: list = []
        self.res_on = QCheckBox(tr("newmap.res_an"))
        self.res_on.setObjectName("newmap_res_an")
        self.res_on.setToolTip(tr("newmap.res_an_hint"))
        self.res_on.setChecked(bool(values["an"]))
        self._add_row(form, tr("newmap.lbl_ressourcen"), self.res_on)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(2)
        for col, key in enumerate(("anzahl", "dichte", "reich"), start=1):
            head = QLabel(tr(f"newmap.res_{key}"))
            head.setToolTip(tr(f"newmap.res_{key}_hint"))
            head.setProperty("secondary", "true")
            grid.addWidget(head, 0, col)
        self.res_fields: dict[str, QSpinBox] = {}
        for row, (kind, keys) in enumerate(self._RES_ROWS, start=1):
            label = QLabel(tr(f"newmap.res_{kind}"))
            label.setToolTip(tr(f"newmap.res_{kind}_hint"))
            grid.addWidget(label, row, 0)
            for col, key in enumerate(keys, start=1):
                if key is None:
                    # Seltenerz teilt Dichte/Reichhaltigkeit mit Erz; Schlote
                    # und Fumarolen haben keinen Ertrag. Rare ore shares
                    # density/richness with ore; vents and fumaroles have no yield.
                    dash = QLabel("=" if kind == "selten" else "–")
                    dash.setAlignment(Qt.AlignCenter)
                    dash.setToolTip(tr("newmap.res_wie_erz_hint" if kind == "selten"
                                       else "newmap.res_kein_ertrag_hint"))
                    grid.addWidget(dash, row, col)
                    continue
                spin = QSpinBox()
                spin.setObjectName(f"newmap_res_{key}")
                if key.endswith("_anzahl"):
                    spin.setRange(0, 40)
                    spin.setToolTip(tr("newmap.res_anzahl_hint"))
                else:
                    spin.setRange(0, 100)
                    spin.setSuffix(" %")
                    spin.setToolTip(tr(f"newmap.res_{key.split('_')[1]}_hint"))
                spin.setValue(int(values[key]))
                spin.valueChanged.connect(self._res_changed)
                grid.addWidget(spin, row, col)
                self.res_fields[key] = spin
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)
        grid.setColumnStretch(3, 1)
        self.res_grid = QWidget()
        self.res_grid.setObjectName("newmap_res_grid")
        self.res_grid.setLayout(grid)
        self._add_row(form, "", self.res_grid)
        self.res_fair = QCheckBox(tr("newmap.res_fair"))
        self.res_fair.setObjectName("newmap_res_fair")
        self.res_fair.setToolTip(tr("newmap.res_fair_hint"))
        self.res_fair.setChecked(bool(values["fair"]))
        self._add_row(form, "", self.res_fair)
        self.res_difficulty = QCheckBox(tr("newmap.res_schwierigkeit"))
        self.res_difficulty.setObjectName("newmap_res_schwierigkeit")
        self.res_difficulty.setToolTip(tr("newmap.res_schwierigkeit_hint"))
        self.res_difficulty.setChecked(bool(values["nach_schwierigkeit"]))
        self._add_row(form, "", self.res_difficulty)
        row_ = QHBoxLayout()
        row_.setContentsMargins(0, 0, 0, 0)
        self.res_reroll = QPushButton(tr("newmap.res_wuerfeln"))
        self.res_reroll.setObjectName("newmap_res_wuerfeln")
        self.res_reroll.setToolTip(tr("newmap.res_wuerfeln_hint"))
        self.res_reroll.clicked.connect(self._res_reroll)
        row_.addWidget(self.res_reroll)
        self.res_status = QLabel("")
        self.res_status.setObjectName("newmap_res_status")
        self.res_status.setWordWrap(True)
        self.res_status.setProperty("secondary", "true")
        row_.addWidget(self.res_status, 1)
        holder = QWidget()
        holder.setLayout(row_)
        self._add_row(form, "", holder)
        for box in (self.res_on, self.res_fair, self.res_difficulty):
            box.toggled.connect(self._res_changed)
        self._res_timer = QTimer(self)
        self._res_timer.setSingleShot(True)
        self._res_timer.setInterval(250)
        self._res_timer.timeout.connect(lambda: self.place_resources())
        self._res_enable()

    def res_values(self) -> dict:
        """Ressourcen-Einstellungen aus den Reglern. Settings from the widgets."""
        out = {key: spin.value() for key, spin in self.res_fields.items()}
        out["an"] = 1 if self.res_on.isChecked() else 0
        out["fair"] = 1 if self.res_fair.isChecked() else 0
        out["nach_schwierigkeit"] = 1 if self.res_difficulty.isChecked() else 0
        return out

    def _res_enable(self) -> None:
        on = self.res_on.isChecked()
        for widget in (self.res_grid, self.res_fair, self.res_difficulty, self.res_reroll):
            widget.setEnabled(on)

    def _res_changed(self, *_args) -> None:
        self._res_enable()
        self._window.set_resource_settings(self.res_values())
        self._res_timer.start()

    def _res_reroll(self) -> None:
        """Neu wuerfeln: andere Fundorte auf derselben Karte. Reroll the sites."""
        self._res_offset = int(np.random.default_rng().integers(1, 2 ** 31))
        self.place_resources()

    def place_resources(self, force: bool = False) -> None:
        """Automatisch gesetzte Ressourcen der gezeigten Karte ersetzen (ohne
        Rueckgaengig-Schritt; den gibt es beim Uebernehmen). Replace the
        auto-placed resources of the shown map (undo step on keep)."""
        self._res_timer.stop()
        win = self._window
        gen = self._result
        if gen is None or win.map is None or (self._worker is not None and not force):
            return
        old = win.auto_resources()
        if not self.res_on.isChecked():
            win.resources_swap(old, [])
            self.res_status.setText("")
            return
        if not maplib.resources_available():
            self.res_status.setText(maplib.missing_text())
            return
        # Lava-moegliche Zonen bleiben frei, auch wenn sie (Schalter aus) keine
        # Lavafelder der Mission werden. Lava-possible zones stay free.
        zones = [c for z in (gen.lava_zones or []) for c in z]
        seed = (int(self.seed.value()) * 1000003 + self._res_offset) & 0x7FFFFFFF
        try:
            new, stats = win.resources_compute(seed, self.res_values(), zones)
        except Exception as e:                     # noqa: BLE001
            self.res_status.setText(f"{type(e).__name__}: {e}")
            return
        win.resources_swap(old, new)
        self.res_status.setText(win.resources_text(stats))

    # ------------------------------------------------------------------
    def start(self):
        """Zustand der aktuellen Karte sichern und erste Fassung erzeugen."""
        win = self._window
        self._backup = {
            "map_name": win.map_name,
            "bytes": win.map.to_bytes() if win.map is not None else None,
            "mapgen": getattr(win, "mapgen_params", None),
            "spawns": [list(p) for p in getattr(win, "spawn_points", [])],
            "volcanoes": [list(p) for p in getattr(win, "volcano_points", [])],
            "lava": [list(p) for p in getattr(win, "lava_fields", [])],
            "edited": getattr(win, "map_edited", False),
            "map_file": getattr(win, "_map_file", None),
            "pinned": getattr(win, "_map_name_pinned", False),
        }
        # Ressourcen von vor dem Panel: Verwerfen stellt sie wieder her,
        # Uebernehmen macht den Tausch zu einem Rueckgaengig-Schritt.
        # Resources from before the panel: restored on discard, one undo step on keep.
        self._res_backup = win.auto_resources()
        self._apply_template()

    def keep(self):
        """Erzeugte Karte behalten und das Panel schliessen."""
        if self._is_net() and (self._worker is not None or self._result is None):
            return                              # rechnet noch / still computing
        if self._result is None:
            self._regenerate()
        win = self._window
        now = win.auto_resources()
        if now != self._res_backup:
            win._push_undo("ressourcen", {"weg": list(self._res_backup), "neu": now})
        win.close_newmap_panel(keep=True)

    def discard(self):
        """Vorherige Karte wiederherstellen und das Panel schliessen."""
        self.finish_run()
        self._window.close_newmap_panel(keep=False)

    def restore_backup(self):
        """Zustand von vor dem ersten Erzeugen zuruecksetzen."""
        win = self._window
        backup = self._backup
        if not backup:
            return
        win.resources_swap(win.auto_resources(), list(self._res_backup))
        if backup["bytes"] is not None:
            from op2map import Op2Map
            win.map = Op2Map(backup["bytes"])
            win.map_name = backup["map_name"]
            win.mapgen_params = backup["mapgen"]
            win.spawn_points = backup["spawns"]
            win.volcano_points = backup["volcanoes"]
            win.lava_fields = backup["lava"]
            win._rebuild_scene_from_map()
            win.map_edited = backup["edited"]
            win._map_file = backup.get("map_file")
            win._map_name_pinned = backup.get("pinned", False)

    # ------------------------------------------------------------------
    def _roll_seed(self):
        self.seed.setValue(int(np.random.default_rng().integers(0, 999999)))

    def _apply_template(self):
        tpl = mapgen.TEMPLATES[self.template.currentData()]
        for key, slider in self.mix_sliders.items():
            slider.blockSignals(True)
            slider.setValue(int(round(100 * tpl["mix"].get(key, 0.0))))
            slider.blockSignals(False)
        self.roughness.setValue(int(round(100 * tpl["roughness"])))
        # Vorlagen duerfen Vulkane vorschlagen (Landschaft: leicht vulkanisch);
        # der Drehknopf bleibt danach frei veraenderbar.
        # Templates may suggest volcanoes (landscape: slightly volcanic); the
        # spinner stays freely adjustable afterwards.
        if "volcanoes" in tpl:
            self.volcanoes.setValue(int(tpl["volcanoes"]))
        for key, slider_ in self.deco.items():
            slider_.setValue(int(round(100 * tpl.get(key, 0.0))))
        for field_, n in zip(self.volcano_sizes, tpl.get("vulkane", (0, 0, 0))):
            field_.setValue(int(n))
        # Ebenso Berge und Hochebenen. / Likewise mountains and plateaus.
        self.mountains.setValue(int(round(100 * tpl.get("berge", 0.0))))
        self.mountain_density.setValue(int(round(100 * tpl.get("berg_dichte", 0.8))))
        self.cliffs.setValue(int(round(100 * tpl.get("cliffs", 0.0))))
        self.details.setValue(int(round(100 * tpl.get("details", 0.5))))
        self.biome_rest.setValue(int(round(100 * tpl.get("biom_ruhe", 0.0))))
        self.large_shape.setValue(int(round(100 * tpl.get("grossform", 0.0))))
        self.terrain_rest.setValue(int(round(100 * tpl.get("gelaende_ruhe", 0.0))))
        self.lava_rock.setValue(int(round(100 * tpl.get("lavafels", 0.5))))
        # Was der gelernte Generator nicht kann, verschwindet (Schnee,
        # Zerklueftung), was nur er kann, erscheint.
        # What the learned generator cannot do disappears and vice versa.
        net = self._is_net()
        for field_ in (self.roughness, self._min_box, self._sno_box):
            self._set_row(field_, not net)
        self._set_row(self.features, not net)
        self._set_row(self.volcanoes, not net)
        self._set_row(self._volcano_box, net)
        for slider_ in self.deco.values():
            self._set_row(slider_, net)
        self._set_row(self.history_, net)
        self._history_show()
        self._set_row(self.mountain_rocks, net)
        self._set_row(self._rest_box, net)
        self._set_row(self.large_shape, net)
        self._set_row(self.terrain_rest, net)
        self._set_row(self.lava_rock, net)
        self.net_box.setVisible(net)
        # Rechnen und Rechendetails gibt es nur beim gelernten Generator.
        # Computation settings and details exist only for the learned generator.
        self._groups["rechnen"][0].setVisible(net)
        self._groups["rechnen"][1].setVisible(net and self._groups["rechnen"][0].isChecked())
        self.info_toggle.setVisible(net)
        self.info_box.setVisible(net and self.info_toggle.isChecked())
        self.zones["hochebenen"].setValue(int(tpl.get("hochebenen", 0)))
        self._update_mix_labels()
        self._schedule()

    def _on_volcano_lava(self):
        """Lavafelder der gezeigten Karte an den Schalter anpassen, ohne neu zu
        rechnen (nur Missionsdaten). Apply the switch to the shown map."""
        gen = self._result
        if gen is None or self._worker is not None:
            return
        win = self._window
        win._collect_lava_fields(gen, self.volcano_lava.isChecked())
        win._draw_lava_fields()
        self.stats.setText(self._summary(gen))

    def _on_min_biome(self):
        self._on_min_biome_label()
        self._schedule()

    def _on_min_biome_label(self):
        self.min_biome_value.setText(f"{self.min_biome.value() / 10:.1f} %")

    def _history_show(self):
        on_ = self._is_net() and bool(self.history_.currentData())
        for box, _b, _g in self.history_ends:
            self._set_row(box, on_)

    def _on_history(self):
        self._history_show()
        self._schedule()

    def _on_biome_rest(self):
        self.biome_rest_value.setText(f"{self.biome_rest.value()} %")
        self._schedule()

    def _on_mountains(self):
        self.mountains_value.setText(f"{self.mountains.value()} %")
        self._schedule()

    def _on_mix_changed(self):
        self._update_mix_labels()
        self._schedule()

    def _update_mix_labels(self):
        total = sum(s.value() for s in self.mix_sliders.values()) or 1
        for key, slider in self.mix_sliders.items():
            self.mix_values[key].setText(f"{100 * slider.value() // total} %")

    def _is_net(self) -> bool:
        return bool(mapgen.TEMPLATES.get(self.template.currentData(), {}).get("netz"))

    def _schedule(self):
        self.stats.setText(tr("newmap.status_working"))
        self._timer.start()

    # ------------------------------------------------------------------
    def params(self) -> mapgen.MapGenParams:
        width, height = self.size_combo.currentData()
        mix = {k: s.value() / 100.0 for k, s in self.mix_sliders.items() if s.value() > 0}
        if not mix:
            mix = {"mud": 1.0}
        # Der Landschaftsmodus haengt an der Vorlage, nicht an einem eigenen
        # Regler: er ist eine andere Bauart, kein Parameter.
        # Landscape mode is tied to the template, not to a slider of its own:
        # it is a different construction, not a parameter.
        tpl = mapgen.TEMPLATES.get(self.template.currentData(), {})
        return mapgen.MapGenParams(
            width=width, height=height, seed=self.seed.value(), mix=mix,
            roughness=self.roughness.value() / 100.0,
            symmetry=self.symmetry.currentData() or mapgen.SYM_NONE,
            spawns=self.spawns.value(),
            spawn_layout=self.spawn_layout.currentData() or 0,
            cliffs=self.cliffs.value() / 100.0,
            min_biome=self.min_biome.value() / 1000.0,
            biome_rest=self.biome_rest.value() / 100.0,
            large_shape=self.large_shape.value() / 100.0,
            terrain_rest=self.terrain_rest.value() / 100.0,
            lava_rock=self.lava_rock.value() / 100.0,
            details=self.details.value() / 100.0,
            features=[] if self._is_net() else self.features.features(),
            volcanoes=self.volcanoes.value(),
            volcano_list=tuple(f.value() for f in self.volcano_sizes),
            **{{"krater": "crater", "risse": "cracks", "truemmer": "rubble"}[k]: r.value() / 100.0 for k, r in self.deco.items()},
            history_=self.history_.currentData() if self._is_net() else "",
            history_ground=tuple(b.currentData() for _x, b, _g in self.history_ends),
            history_terrain=tuple(g.value() / 100.0 for _x, _b, g in self.history_ends),
            mountains=self.mountains.value() / 100.0,
            mountain_density=self.mountain_density.value() / 100.0,
            canyons=self.zones["schluchten"].value(),
            valleys=self.zones["taeler"].value(),
            plateaus=self.zones["hochebenen"].value(),
            mountain_rocks=self.mountain_rocks.isChecked(),
            volcano_lava_fields=self.volcano_lava.isChecked(),
            landscape=bool(tpl.get("landschaft", False)),
        )

    def generated(self) -> mapgen.GeneratedMap | None:
        if self._result is None:
            self._regenerate()
        return self._result

    def _regenerate(self):
        """Karte erzeugen und SOFORT in die grosse Ansicht uebernehmen."""
        if self._is_net():
            self._net_start("schnell")
            return
        self.finish_run()
        if self._busy:
            return
        self._busy = True
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            params = self.params()
            # Karten erzeugt OP2MappingLib. Maps are generated by OP2MappingLib.
            self._result = maplib.generate_map(params)
            self._shown = None
            self._window.apply_generated_map(self._result, params)
            self.place_resources()
            self.stats.setText(self._summary(self._result))
        except Exception as e:
            self.stats.setText(f"{type(e).__name__}: {e}")
        finally:
            QApplication.restoreOverrideCursor()
            self._busy = False

    # ------------------------------------------------------------------
    # Gelernter Generator: in einem eigenen Thread, mit Sofortvorschau
    # Learned generator: in its own thread, with an instant preview

    def _net_start(self, level_: str):
        """Skizze und Karte rechnen. Laeuft schon eine Rechnung, wird sie
        abgebrochen und danach neu begonnen.

        Compute sketch and map; a running computation is cancelled first."""
        self._timer.stop()
        if not maplib.learned_available():
            self.stats.setText(tr("newmap.netz_fehlt"))
            self._net_buttons(False)
            return
        if self._worker is not None:
            self._again = level_
            self._worker.request_cancel()
            return
        params = self.params()
        # Die Skizze dieser Karte weiterverwenden (Neustart nach Abbruch): die
        # Bibliothek malt daraus, ohne sie neu zu rechnen (editor#25). Fuer eine
        # andere Stufe rechnet der Worker die passende Skizze (gut: float-Netze).
        # Reuse this map's sketch; another quality gets its own sketch.
        sk = self._sketch[1] if self._sketch and self._sketch[0] == params else None
        if sk is not None and sk.level_ != level_:
            sk = None
        if sk is None and not (self._sketch and self._sketch[0] == params):
            # Die alte Vorschau gehoert zu einer anderen Karte.
            # The old preview belongs to another map.
            self.net_image.clear()
            self._preview_pix = None
            self._window.coarse_map_path()
        worker = NetWorker(params, level_, sk, self.net_threads.value(),
                           int(self.net_device.currentData()))
        worker.sketch_done.connect(self._net_sketch)
        worker.progress_.connect(self._net_progress)
        worker.ok.connect(self._net_done)
        worker.err.connect(self.stats.setText)
        worker.finished.connect(self._net_end)
        self._worker = worker
        self._progress_start = None
        # Bis die Skizze steht, meldet die Bibliothek keinen Fortschritt: Balken laeuft.
        # No progress until the sketch is done: busy bar.
        self.net_bar.setRange(0, 0)
        self.net_bar.setValue(0)
        self.stats.setText(tr("newmap.grob_skizze"))
        self._net_buttons(True)
        worker.start()

    def _net_buttons(self, computes: bool):
        self.keep_btn.setEnabled(not computes)
        self.net_good.setEnabled(not computes)
        self.net_stop.setEnabled(computes)

    def _net_cancel(self):
        # Auch eine geplante Neuberechnung verwerfen, sonst startet der Timer
        # gleich nach dem Stopp die naechste Rechnung.
        # Also drop a scheduled recomputation, else the timer restarts it.
        self._timer.stop()
        self._again = None
        if self._worker is not None:
            self._worker.request_cancel()

    def _net_sketch(self, sk):
        worker = self.sender()
        if worker is not self._worker:
            return
        self._sketch = (worker.params, sk)
        img_ = np.ascontiguousarray(maplib.sketch_image(sk))
        h, w = img_.shape[:2]
        pix = QPixmap.fromImage(QImage(img_.data, w, h, w * 3,
                                       QImage.Format_RGB888).copy())
        self._preview_pix = pix
        self._scale_preview()
        self.net_bar.setRange(0, 100)
        p = worker.params
        if self._shown != p:
            # Grobe Karte in die grosse Ansicht, bis die fertige sie ersetzt.
            # Rough map into the main view until the finished one replaces it.
            self._window.coarse_map_show(img_, p.width, p.height)
            self._window.statusBar().showMessage(tr("newmap.grob_statusleiste"))
        self.stats.setText(tr("newmap.grob_status", pct=0))

    def _net_progress(self, value_: int):
        """Fortschritt der fertigen Karte: Balken und Text mit Restzeit.
        Progress of the finished map: bar and text with the time left."""
        if self.sender() is not self._worker:
            return
        self.net_bar.setRange(0, 100)
        self.net_bar.setValue(value_)
        now, share = time.monotonic(), value_ / 100.0
        if self._progress_start is None:
            self._progress_start = (now, share)
        t0, a0 = self._progress_start
        if share - a0 >= 0.03 and share < 1.0:
            rest = (now - t0) / (share - a0) * (1.0 - share)
            self.stats.setText(tr("newmap.grob_status_rest", pct=value_,
                                  rest=f"{int(rest) // 60}:{int(rest) % 60:02d}"))
        else:
            self.stats.setText(tr("newmap.grob_status", pct=value_))

    def _net_done(self, gen):
        worker = self.sender()
        if worker is not self._worker or self._again is not None:
            return
        self._result = gen
        self._shown = worker.params
        prot = worker.log
        if prot is None:
            self._window.apply_generated_map(gen, worker.params)
        else:
            with prot.step("Uebernehmen (Karte, Ansicht)"):
                self._window.apply_generated_map(gen, worker.params)
        self.place_resources(force=True)
        self.stats.setText(self._summary(gen))
        if worker.device_used:
            self.net_device_used.setText(tr("newmap.rechnen_benutzt", was=worker.device_used))
            self._update_info_toggle()
        total = prot.completion() if prot is not None else None
        self._show_info(worker.map_hash, worker.sketch_seconds, total)

    @staticmethod
    def _seconds(s: float) -> str:
        """Sekunden mit zwei Stellen, im Deutschen mit Komma. Seconds, 2 decimals."""
        from .. import i18n
        text = f"{s:.2f}"
        return text.replace(".", ",") if i18n.active() == "de" else text

    def _show_info(self, hash_: str, sketch_s: float | None, total_s: float | None):
        """Hash und Zeiten unter 'Gerechnet auf' (editor#45). Hash and timings."""
        parts = []
        if hash_:
            parts.append(tr("newmap.info_hash", hash=hash_))
        if sketch_s is None:
            parts.append(tr("newmap.info_skizze_weiter"))
        else:
            parts.append(tr("newmap.info_skizze", s=self._seconds(sketch_s)))
        if total_s is not None:
            parts.append(tr("newmap.info_gesamt", s=self._seconds(total_s)))
        self.net_info.setText(" · ".join(parts))
        self.net_info_copy.setEnabled(bool(parts))
        self._update_info_toggle()

    def _copy_info(self):
        """Hash, Zeiten und Rechenort in die Zwischenablage. Copy to the clipboard."""
        lines = [t for t in (self.net_device_used.text(), self.net_info.text()) if t]
        if lines:
            QApplication.clipboard().setText("\n".join(lines))
            self._window.statusBar().showMessage(tr("newmap.info_kopiert"), 3000)

    def _net_end(self):
        worker, self._worker = self._worker, None
        if worker is not None:
            worker.deleteLater()
        # Ohne fertige Karte (Abbruch, Fehler, Neustart) die grobe Karte weg:
        # sichtbar ist wieder die Karte davor. Keine halben Karten.
        # Without a finished map the rough map goes; the previous map shows again.
        self._window.coarse_map_path()
        self.net_bar.setRange(0, 100)
        self._net_buttons(False)
        level_, self._again = self._again, None
        if level_ is not None and self._is_net():
            self._net_start(level_)
        elif worker is not None and worker.was_canceled:
            self.stats.setText(tr("newmap.netz_abgebrochen"))

    def finish_run(self):
        """Laufende Rechnung abbrechen und auf ihr Ende warten.
        Cancel a running computation and wait for it."""
        # Geplante Neuberechnung ebenfalls verwerfen: beim Verwerfen des Panels
        # rechnete sonst der Timer danach noch eine Karte in das Fenster.
        # Drop a scheduled recomputation too: after discarding the panel the
        # timer would otherwise still compute a map into the window.
        self._timer.stop()
        self._again = None
        worker, self._worker = self._worker, None
        if worker is not None:
            worker.blockSignals(True)
            worker.request_cancel()
            worker.wait()
            worker.deleteLater()
            self._net_buttons(False)
            self.net_bar.setRange(0, 100)
        self._window.coarse_map_path()

    def _summary(self, gen: mapgen.GeneratedMap) -> str:
        mix = ", ".join(f"{k} {100 * v:.0f} %" for k, v in sorted(gen.family_share.items())
                        if v >= 0.01)
        parts = [tr("newmap.stat_passable", pct=round(100 * gen.passable_share)), mix]
        if gen.plateau_share > 0.005:
            parts.append(tr("newmap.stat_plateaus", pct=round(100 * gen.plateau_share)))
        z = gen.zones
        if z.get("berge") or z.get("hochebenen"):
            parts.append(tr("newmap.stat_berge", n=z["berge"], h=z["hochebenen"],
                            s=z["schluchten"], pct=round(100 * z["bauplatz"])))
            if z["undicht"] or z["unerreichbar"] or z["durchfahrbar"] < z["schluchten"]:
                parts.append(tr("newmap.stat_berge_warnung", u=z["undicht"],
                                h=z["unerreichbar"],
                                s=z["schluchten"] - z["durchfahrbar"]))
        if gen.volcanoes:
            if self.volcano_lava.isChecked():
                parts.append(tr("newmap.stat_volcanoes", n=len(gen.volcanoes),
                                t=len(getattr(self._window, "lava_fields", []))))
            else:
                parts.append(tr("newmap.stat_volcanoes_ohne_lava", n=len(gen.volcanoes)))
        if gen.spawns:
            parts.append(tr("newmap.stat_spawns", n=len(gen.spawns),
                            ok=tr("newmap.connected_yes") if gen.connected
                            else tr("newmap.connected_no")))
        return " · ".join(p for p in parts if p)

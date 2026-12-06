"""Anbindung an OP2MappingLib (op2maplib).

OP2MappingLib ist die C++-Portierung des Gelaendepinsels, des
Klippenwerkzeugs und des Kartengenerators dieses Editors
(github.com/OutpostUniverse/OP2MappingLib). Karten erzeugt nur noch sie.
Hier wird sie geladen und fuer `PaintLayers` aufbereitet: Profil einmal laden,
pro Rechnung eine frische Mischkarte (`BlendMap`) aus der aktuellen Karte.

Frisch statt mitgefuehrt, weil der Editor Kacheln auf vielen Wegen aendert
(Rueckgaengig, Kachelstempel, Vulkan, Generator). Eine
mitgefuehrte Kopie muesste jeden davon melden; eine frische ist immer im
Stand der Karte und kostet auf 512x256 nur wenige Millisekunden.

Fehlt die Bibliothek oder ist sie in config.ini abgeschaltet ([terrain]
op2maplib = false), liefert `verfuegbar()` False. Einen Python-Ersatz gibt es
nicht mehr: Generator und Malwerkzeuge melden dann, dass sie nicht verfuegbar
sind (`fehlt_text()`).

Bridge to OP2MappingLib, the C++ port of this editor's terrain brush, cliff
tool and map generator; maps are generated and painted only there. Loads the
profile once and builds a fresh BlendMap from the current map for every
computation -- fresh rather than kept in sync, because the editor changes
tiles in many ways (undo, tile stamps, volcano, generator). If the library is
missing or switched off, `verfuegbar()` is False; there is no Python fallback
any more, the generator and paint tools report themselves unavailable.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np

_CODEGEN = Path(__file__).resolve().parents[2] / "codegen"
if str(_CODEGEN) not in sys.path:
    sys.path.insert(0, str(_CODEGEN))

import appconfig  # noqa: E402

from . import compute_time  # noqa: E402

# Seiten der Klippenlinie im Editor -> om_cliff_side.
# Cliff line sides in the editor -> om_cliff_side.
SIDES = {"links": 0, "rechts": 1, "oben": 2, "unten": 3}

_state: dict = {}


def _load():
    """Bibliothek und Profil laden -> (modul, profil) oder None. Einmalig."""
    if "ergebnis" in _state:
        return _state["ergebnis"]
    result = None
    reason = ""
    try:
        if not appconfig.op2maplib_active():
            reason = "abgeschaltet ([terrain] op2maplib = false)"
        else:
            d = appconfig.op2maplib_dir()
            if d is None:
                reason = "OP2MappingLib nicht gefunden (Submodul fehlt?)"
            else:
                # Welche DLL (EXE: aus den Quellen gebaut; selbst bauen; sonst
                # die des Submoduls) entscheidet appconfig.op2maplib_dll.
                # Which DLL is used is decided by appconfig.op2maplib_dll.
                dll = appconfig.op2maplib_dll()
                if dll is not None and not os.environ.get("OP2MAPLIB_PATH"):
                    os.environ["OP2MAPLIB_PATH"] = str(dll)
                binding = str(d / "bindings" / "python")
                if binding not in sys.path:
                    sys.path.insert(0, binding)
                # Mit Zeittabelle, stderr der DLL ins Zeitprotokoll (rechenzeit.py).
                # With the stage table; the DLL's stderr goes to the timing log.
                op2maplib = compute_time.library_load(lambda: __import__("op2maplib"))
                file_path = d / "profiles" / "op2.json"
                profile_ = op2maplib.Profile.from_file(file_path)
                result = (op2maplib, profile_, file_path)
    except Exception as e:          # fehlende DLL, falsche Architektur, ...
        reason = f"{type(e).__name__}: {e}"
        result = None
    if result is None:
        print("OP2MappingLib nicht aktiv, Kartenfunktionen aus:", reason)
        _state["grund"] = reason
    else:
        print(f"OP2MappingLib {result[0].version()} aktiv")
    _state["ergebnis"] = result
    return result


def library_info() -> str:
    """Version, Pfad und Stand der geladenen Bibliothek (fuers Zeitprotokoll).

    Version, path and date of the loaded library (for the timing log)."""
    if not is_available():
        return "nicht geladen"
    import time
    try:
        file_path = Path(module()._find_library())
        state = time.strftime("%Y-%m-%d %H:%M", time.localtime(file_path.stat().st_mtime))
        return f"{module().version()}, {file_path} ({file_path.stat().st_size // 1024} KB, {state})"
    except Exception as e:
        return f"{module().version()} ({type(e).__name__}: {e})"


def is_available() -> bool:
    """Ist OP2MappingLib geladen und eingeschaltet?"""
    return _load() is not None


def module():
    """Das op2maplib-Modul (nur aufrufen, wenn `verfuegbar()`)."""
    return _load()[0]


def profile_():
    """Das geladene Outpost-2-Profil (nur aufrufen, wenn `verfuegbar()`)."""
    return _load()[1]


def profile_path() -> Path:
    """Pfad der Profildatei (nur aufrufen, wenn `verfuegbar()`)."""
    return _load()[2]


def missing_text() -> str:
    """Meldung, wenn die Kartenfunktionen ohne OP2MappingLib nicht gehen."""
    _load()
    reason = _state.get("grund", "")
    return ("OP2MappingLib nicht verfuegbar, Kartenfunktionen (Neue Karte, Gelaende "
            "malen, Klippen) sind aus / OP2MappingLib unavailable, map functions are off"
            + (f" ({reason})" if reason else ""))


def ground(family_: str) -> int:
    """Profil-Boden zu einer Editor-Familie ("mud", "san", ...) oder -1.

    -1 auch, wenn das Profil fuer den Boden keine Fuellkacheln hat -- dann
    kann die Bibliothek ihn nicht malen.
    Profile ground for an editor family, or -1 (also if it has no fill tiles).
    """
    p = profile_()
    g = p.find_ground(family_)
    if g < 0 or p.ground_fill_count(g) <= 0:
        return -1
    return g


def blend_map(op2map, grid: np.ndarray):
    """Frische BlendMap aus der Karte. `gitter`: Kachelindizes (h, w)."""
    om = module()
    sources = op2map.tileset_sources
    mapping = []
    for m in op2map.tile_mappings:
        name = sources[m.tileset_index].filename if m.tileset_index < len(sources) else ""
        mapping.append((name, int(m.tile_graphic_index)))
    h, w = grid.shape
    return om.BlendMap(profile_(), w, h, mapping,
                       grid.astype(np.int64).ravel().tolist())


# Merkmalsarten und Symmetrien des Editors -> OP2MappingLib.
# The editor's feature kinds and symmetries -> OP2MappingLib.
_FEATURES = {"tal": 0, "berg": 1, "plateau": 2, "frei": 3, "enge": 4}
_FEATURE_NAME = {v: k for k, v in _FEATURES.items()}
_SYMMETRIES = {"none": 0, "mirror_x": 1, "mirror_y": 2, "rot180": 3, "quad": 4}


def generate_map(params):
    """Karte mit dem klassischen Generator von OP2MappingLib -> mapgen.GeneratedMap.

    Wirft RuntimeError, wenn die Bibliothek fehlt.
    Generate a map with OP2MappingLib's classic generator; RuntimeError without it.
    """
    if not is_available():
        raise RuntimeError(missing_text())
    gen = _settings(params, learned=False)
    return _result(gen.generate(profile_()), params)


# Verlaeufe des Editors -> om_mapgen_set "gradient" (1..10 in dieser Reihenfolge).
# The editor's gradients -> "gradient" 1..10 in this order.
_HISTORIES = ("n-s", "s-n", "w-o", "o-w", "nw-so", "so-nw", "no-sw", "sw-no", "mitte-rand", "rand-mitte")
_HISTORY_GROUND = {"": -1, "mud": 0, "roc": 1, "san": 2}


def _settings(params, learned: bool, device: int = 0):
    """MapGenParams -> op2maplib.MapGenerator. `device`: 0 automatisch, 1 CPU, 2 GPU."""
    om = module()
    gen = om.MapGenerator("learned" if learned else "plains")
    values_ = {
        "width": params.width, "height": params.height, "roughness": params.roughness,
        "symmetry": _SYMMETRIES.get(params.symmetry, 0), "spawns": params.spawns,
        "spawn_clearance": params.spawn_clearance, "cliffs": params.cliffs, "ramps": params.ramps,
        "volcanoes": 0 if learned else params.volcanoes, "lava_zone_tiles": params.lava_zone_tiles,
        "smooth": params.smooth, "vegetation_spacing": params.vegetation_distance,
        "min_biome": params.min_biome, "details": params.details,
        "landscape": 1 if params.landscape else 0, "rivers": params.rivers,
        "mountains": params.mountains, "mountain_density": params.mountain_density,
        "gorges": params.canyons, "valleys": params.valleys, "plateaus": params.plateaus,
        # Klippen laufen wie im Original ueber den Rand (die Bibliothek nimmt das
        # nur, wo es geht: ohne Vulkane, Merkmale, Landschaftsmodus).
        # Cliffs run off the map as in the originals where the library allows it.
        "world_cutout": 1 if params.cliffs > 0 else 0,
        "learned_rocks": 1 if params.mountain_rocks else 0,
    }
    if learned:
        values_.update({
            "coherence": params.large_shape, "calm_terrain": params.terrain_rest,
            "biome_calm": params.biome_rest, "lava_rock": params.lava_rock,
            "volcanoes_small": params.volcano_list[0], "volcanoes_medium": params.volcano_list[1],
            "volcanoes_large": params.volcano_list[2],
            "craters": params.crater, "cracks": params.cracks, "debris": params.rubble,
            "gradient": _HISTORIES.index(params.history_) + 1 if params.history_ in _HISTORIES else 0,
            "gradient_ground_start": _HISTORY_GROUND.get(params.history_ground[0], -1),
            "gradient_ground_end": _HISTORY_GROUND.get(params.history_ground[1], -1),
            "gradient_terrain_start": params.history_terrain[0],
            "gradient_terrain_end": params.history_terrain[1],
        })
    for k, v in values_.items():
        gen.set(k, v)
    # Anordnung der Startpunkte: erst ab OP2MappingLib 0.4 (aeltere kennen den Schluessel
    # nicht und legen sie wie bisher). Spawn layout needs 0.4; older libraries keep the old picking.
    try:
        gen.set("spawn_layout", int(getattr(params, "spawn_layout", 0)))
    except KeyError:
        pass
    # Rechnen auf (editor#41): erst ab OML 9518bf5; die Karte haengt nicht davon ab.
    # Where the networks run (OML 9518bf5 and newer); the map does not depend on it.
    if learned:
        try:
            gen.set("device", int(device))
        except KeyError:
            pass
    gen.set("seed", int(params.seed) & 0xFFFFFFFFFFFFFFFF)
    gen.set_mix({k: float(v) for k, v in params.mix.items() if v > 0} or {"mud": 1.0})
    if not learned:
        for f in params.features:
            if f.kind in _FEATURES:
                gen.add_feature(_FEATURES[f.kind], f.where or "", f.to or "", float(f.size), bool(f.lava))
    return gen


def _result(r, params):
    """Ergebnis der Bibliothek -> mapgen.GeneratedMap. Library result -> GeneratedMap."""
    import mapgen
    p = profile_()
    h, w = r.height, r.width
    st = r.stats
    shares = {p.ground_id(g): s for g, s in enumerate(r.ground_shares) if s > 0}
    zones = {}
    if st["mountains"] or st["plateaus"]:
        zones = {"berge": int(st["mountains"]), "hochebenen": int(st["plateaus"]),
                 "schluchten": int(st["gorges"]), "durchfahrbar": int(st["gorges_passable"]),
                 "undicht": int(st["mountains_leaky"]), "unerreichbar": int(st["plateaus_unreachable"]),
                 "bauplatz": float(st["build"])}
    return mapgen.GeneratedMap(
        tiles=np.array(r.tiles, dtype=np.int32).reshape(h, w),
        cells=np.array(r.cell_types, dtype=np.uint8).reshape(h, w),
        spawns=[tuple(s) for s in r.spawns],
        passable_share=st["passable"],
        family_share=shares,
        connected=bool(st["connected"]),
        volcanoes=[tuple(v) for v in r.volcanoes],
        lava_zones=[[tuple(c) for c in z] for z in r.lava_zones],
        plateau_share=st["plateau"],
        detail_share=st["details"],
        features={_FEATURE_NAME[k]: n for k, n in enumerate(r.feature_report)},
        feature_spots=[(_FEATURE_NAME.get(k, str(k)), x, y, s) for k, x, y, s in r.features],
        river_share=st["rivers"],
        zones=zones,
        net_runs=net_runs(r),
    )


def net_runs(r) -> tuple[int, int] | None:
    """Netzlaeufe eines Aufrufs des gelernten Generators: (auf der GPU, auf der CPU)
    aus dem Ergebnis der Bibliothek (om_mapgen_device_used, OML 6e68cf5), oder
    None bei aelteren Bibliotheken. Zaehlt nur diesen Aufruf (beim Malen aus der
    Skizze also nur das Malen).
    Network runs of one learned-generator call (on the GPU, on the CPU), or
    None with older libraries."""
    if r is None or not hasattr(r, "gpu_runs") or not hasattr(r, "cpu_runs"):
        return None
    return int(r.gpu_runs), int(r.cpu_runs)


# ---------------------------------------------------------------------------
# Gelernter Generator / learned generator

def model_():
    """Die Netze des gelernten Generators (profiles/op2-net.bin) oder None. Einmalig geladen."""
    if "modell" not in _state:
        m = None
        try:
            if is_available() and hasattr(module(), "LearnedModel"):
                file_ = appconfig.op2maplib_dir() / "profiles" / "op2-net.bin"
                m = module().LearnedModel.from_file(file_)
        except Exception as e:
            print("Gelernter Generator nicht verfuegbar:", f"{type(e).__name__}: {e}")
            m = None
        _state["modell"] = m
    return _state["modell"]


def learned_available() -> bool:
    """Kann der gelernte Generator laufen (Bibliothek mit Generator und Netzdatei)?"""
    return model_() is not None


def threads_preset() -> int:
    """Rechenthreads ohne eigene Einstellung: alle logischen Kerne. Das Ergebnis
    haengt nicht von der Threadzahl ab.

    Nicht "alle bis auf einen" (editor#18): Die Bibliothek malt bis zu 8
    Kartenstuecke gleichzeitig und gibt jedem ``threads // 8`` Threads; der Rest
    bleibt ungenutzt. 15 Threads liefen dort also wie 8 (16 Kerne halb leer),
    16 wie 16. Die Oberflaeche wartet waehrenddessen nur und braucht keinen
    eigenen Kern.

    Default compute threads: all logical processors. Not "all but one": the
    library paints up to 8 chunks at once with ``threads // 8`` threads each, so
    15 threads worked like 8 there."""
    return max(1, compute_time.logical_cores())


def threads_text(threads: int) -> str:
    """Threadzahl fuer das Zeitprotokoll: "automatisch -> N" oder "N (fest)".
    Thread count for the timing log."""
    if int(threads) > 0:
        return f"{int(threads)} (fest)"
    return f"automatisch -> {threads_preset()}"


class Canceled(Exception):
    """Die Rechnung wurde abgebrochen. The computation was cancelled."""


class Sketch:
    """Die Skizze einer gelernten Karte auf halber Aufloesung: Waende (0 keine,
    1..8 Fallrichtung O..NO) und Boeden (0 Erde, 1 Fels, 2 Sand, 3 Bewuchs, 4 sonst).

    `gelernt` ist die aufgehobene Skizze der Bibliothek (op2maplib.LearnedSketch,
    OML 0a090dd), aus der `generieren_gelernt` die Karte malt, ohne die Skizze ein
    zweites Mal zu rechnen; None bei aelteren Bibliotheken. `stufe` ist die Stufe,
    fuer die sie gerechnet wurde ("schnell": int8-Netze, "gut": float-Netze).

    The sketch of a learned map at half resolution. `gelernt` is the library's
    kept sketch the map is painted from (None with older libraries), `stufe` the
    quality it was drawn for."""
    def __init__(self, wall: np.ndarray, ground: np.ndarray, learned=None,
                 level_: str = "schnell", net_runs: tuple[int, int] | None = None):
        self.wall, self.ground = wall, ground
        self.learned = learned
        self.level_ = level_
        # Wo die Netze der Skizze liefen: (GPU, CPU) oder None (alte Bibliothek).
        # Where the sketch's networks ran: (GPU, CPU) or None (old library).
        self.net_runs = net_runs


def _learned_call(call, threads: int, progress_, abort, log=None):
    """Einen Aufruf des gelernten Generators ausfuehren: `aufruf(threads, melde)`,
    mit Threadvorgabe, Abbruch, voller Leistung und stderr ins Zeitprotokoll.
    Runs one learned-generator call with threads, cancel and the timing log."""
    om = module()

    def report(share):
        if abort is not None and abort():
            return False
        if progress_ is not None:
            progress_(float(share))
        return True
    # 0 = Vorgabe des Editors (nicht die der Bibliothek: halbe Kerne, hoechstens 8).
    # 0 = the editor's default, not the library's (half the cores, at most 8).
    line = f"Threads: {threads_text(threads)}"
    threads = int(threads) if int(threads) > 0 else threads_preset()
    notes = log.notes if log is not None else None
    if log is not None and line not in log.notes:
        log.note(line)
    try:
        with compute_time.full_performance(notes), compute_time.stderr_ins_log():
            return call(threads, report)
    except om.Op2MapLibError as e:
        if abort is not None and abort():
            raise Canceled from e
        raise


def _model_check():
    m = model_()
    if m is None:
        raise RuntimeError(missing_text())
    return m


def _learned(params, quality: int, threads: int, progress_, abort, log=None, device: int = 0):
    m = _model_check()
    return _learned_call(
        lambda t, report: _settings(params, learned=True, device=device).generate_learned(
            profile_(), m, quality, t, report),
        threads, progress_, abort, log)


def _quality(level_: str) -> int:
    q = module().LearnedQuality
    return q.GOOD if level_ == "gut" else q.FAST


def sketch_undoable() -> bool:
    """Kann die Bibliothek aus einer fertigen Skizze malen (OML 0a090dd)?
    Can the library paint from a kept sketch?"""
    return (is_available() and hasattr(module(), "LearnedSketch")
            and hasattr(module().MapGenerator, "sketch_learned"))


# Die Skizze rechnet das Panel fuer jede Groesse vorab: sie wird als grobe Karte
# gezeigt, waehrend die fertige Karte entsteht (editor#19). Seit OML 0a090dd hebt
# die Bibliothek sie auf und malt die Karte daraus, bitgleich zu generate_learned,
# ohne sie ein zweites Mal zu rechnen (editor#25). "schnell" malt aus der
# int8-Skizze (SKETCH), "gut" aus der float-Skizze (SKETCH_GOOD); die Vorschau
# zeigt also genau die Skizze der fertigen Karte.
# The panel computes the sketch first and shows it as a rough map (editor#19).
# Since OML 0a090dd the library keeps it and paints the map from it, bit for bit
# the same as generate_learned, without drawing the sketch twice (editor#25).


def sketch_(params, threads: int = 0, abort=None, log=None,
           level_: str = "schnell", device: int = 0) -> Sketch:
    """Nur die Skizze, fuer die Vorschau (etwa eine Sekunde bei 128x128); mit
    neuer Bibliothek zum Malen aufgehoben. `stufe`: Stufe, mit der die Karte
    danach gemalt wird ("schnell" oder "gut").
    Only the sketch, kept for painting; `stufe` = the quality painted later."""
    if not sketch_undoable():
        r = _learned(params, module().LearnedQuality.SKETCH, threads, None, abort, log, device)
        form = (r.sketch_height, r.sketch_width)
        return Sketch(np.array(r.sketch_walls, np.uint8).reshape(form),
                      np.array(r.sketch_grounds, np.uint8).reshape(form),
                      net_runs=net_runs(r))
    m = _model_check()
    ks = _learned_call(
        lambda t, report: _settings(params, learned=True, device=device).sketch_learned(
            profile_(), m, _quality(level_), t, report),
        threads, None, abort, log)
    r = ks.sketch
    form = (r.sketch_height, r.sketch_width)
    good = ks.quality == module().LearnedQuality.SKETCH_GOOD
    return Sketch(np.array(r.sketch_walls, np.uint8).reshape(form),
                  np.array(r.sketch_grounds, np.uint8).reshape(form),
                  ks, "gut" if good else "schnell", net_runs(r))


def generate_map_learned(params, level_: str = "schnell", threads: int = 0,
                       progress_=None, abort=None, log=None, sketch_=None, device: int = 0):
    """Karte mit dem gelernten Generator -> mapgen.GeneratedMap.
    `stufe`: "schnell" oder "gut"; `fortschritt(anteil)`, `abbruch()` -> True bricht ab;
    `protokoll`: rechenzeit.Protokoll fuer das Zeitprotokoll (oder None).
    `skizze`: Skizze aus `skizze()` zu genau diesen Parametern: die Karte wird aus
    ihr gemalt, gleich wie ohne, aber ohne die Skizze noch einmal zu rechnen
    (eine Skizze der anderen Stufe rechnet die Bibliothek vorher selbst neu).
    `device`: 0 automatisch, 1 CPU, 2 GPU (gilt auch beim Malen aus der Skizze).
    `skizze`: a sketch of exactly these params; the map is painted from it.
    `device`: 0 automatic, 1 CPU, 2 GPU (also when painting from the sketch)."""
    ks = getattr(sketch_, "learned", None)
    if ks is None:
        r = _learned(params, _quality(level_), threads, progress_, abort, log, device)
        return _result(r, params)
    m = _model_check()
    # Die Einstellungen mitgeben, damit "device" von jetzt gilt (die Bibliothek
    # vergleicht alles andere mit der Skizze; "device" aendert die Karte nicht).
    # Pass the settings so the current "device" applies.
    r = _learned_call(
        lambda t, report: ks.paint(profile_(), m, _quality(level_), t, report,
                                   settings=_settings(params, learned=True, device=device)),
        threads, progress_, abort, log)
    return _result(r, params)


# ---------------------------------------------------------------------------
# Rechnen auf CPU / GPU (editor#41, OML oml#19)
# Where the learned generator computes

def _lib_has_gpu_path() -> bool:
    """Ist die geladene Bibliothek mit dem GPU-Teil (OP2MAPLIB_GPU) gebaut?
    Erkennbar am Namen des Vulkan-Laders, den nur dieser Teil zur Laufzeit oeffnet.
    Was the loaded library built with the GPU path (it names the Vulkan loader)?"""
    if "gpu_bau" not in _state:
        has = False
        try:
            data = Path(module()._find_library()).read_bytes()
            has = b"vulkan-1.dll" in data or b"libvulkan.so.1" in data
        except Exception:
            has = False
        _state["gpu_bau"] = has
    return _state["gpu_bau"]


def gpu_name() -> str:
    """Name der GPU, die der gelernte Generator nutzt (om_mapgen_gpu_name), oder "".

    "" heisst: Bibliothek ohne GPU-Teil oder zu alt, kein Vulkan, keine passende
    GPU, oder die GPU hat im Selbsttest anders gerechnet als die CPU und ist fuer
    diesen Programmlauf aus. Der erste Aufruf oeffnet das Geraet (dauert etwas),
    daher nicht im Oberflaechen-Thread vor der ersten Rechnung aufrufen.

    Name of the GPU the learned generator uses, or "" (library without GPU path,
    no Vulkan, no suitable GPU, or switched off after its self test)."""
    if not is_available():
        return ""
    import ctypes
    lib = getattr(module(), "_lib", None)
    fn = getattr(lib, "om_mapgen_gpu_name", None) if lib is not None else None
    if fn is None:
        return ""
    fn.restype = ctypes.c_int
    fn.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
    buf = ctypes.create_string_buffer(256)
    try:
        if not fn(buf, len(buf)):
            return ""
    except Exception:
        return ""
    return buf.value.decode("utf-8", "replace").strip()


DEVICE_NAMES = {0: "automatisch", 1: "CPU", 2: "GPU"}


def add_runs(*runs) -> tuple[int, int] | None:
    """Netzlaeufe mehrerer Aufrufe zusammenzaehlen (None = unbekannt, wird
    uebergangen; alle unbekannt -> None). Sums (GPU, CPU) run counts."""
    known = [r for r in runs if r is not None]
    if not known:
        return None
    return sum(r[0] for r in known), sum(r[1] for r in known)


def _cpu_reason(device: int, level_: str) -> str:
    """Warum auf der CPU gerechnet wurde (fuer die Anzeige). Why the CPU ran."""
    if int(device) == 1:
        return "CPU"
    if level_ == "gut":
        # Der GPU-Teil rechnet nur die int8-Netze (schnell, Skizze).
        # The GPU path only runs the int8 networks (fast, sketch).
        return "CPU (Stufe gut rechnet nur auf der CPU)"
    if not _lib_has_gpu_path():
        return "CPU (Bibliothek ohne GPU-Teil)"
    return "CPU (keine nutzbare GPU)"


def device_used(device: int, level_: str = "schnell",
                runs: tuple[int, int] | None = None) -> str:
    """Womit der gelernte Generator gerechnet hat (nach der Rechnung aufrufen):
    "GPU <Name>", "CPU" mit Grund, oder bei gemischt beides mit der Zahl der
    Netzlaeufe. Fuer Panel und Zeitprotokoll.

    `runs`: tatsaechliche Netzlaeufe (GPU, CPU) aus `net_runs` (Skizze und Malen
    zusammen, siehe `add_runs`), editor#44. Nur ohne sie (alte Bibliothek, kein
    Netzlauf) wird aus der Einstellung `device` geschlossen.

    What the learned generator computed on, from the actual network runs
    (GPU, CPU) when known, else guessed from the setting `device`."""
    if runs is not None and (runs[0] > 0 or runs[1] > 0):
        gpu_runs, cpu_runs = int(runs[0]), int(runs[1])
        if gpu_runs == 0:
            return _cpu_reason(device, level_)
        gpu = f"GPU {gpu_name()}".strip()
        if cpu_runs == 0:
            return gpu
        return f"{gpu} ({gpu_runs} Netzlaeufe) und CPU ({cpu_runs} Netzlaeufe)"
    if int(device) == 1 or level_ == "gut":
        return _cpu_reason(device, level_)
    name = gpu_name()
    if name:
        return f"GPU {name}"
    return _cpu_reason(device, level_)


_FNV_OFFSET = 1469598103934665603   # Startwert wie OML hashGrid (nicht der Standard-FNV-Wert) / as OML
_FNV_PRIME = 1099511628211
_FNV_MASK = 0xFFFFFFFFFFFFFFFF


def map_hash(tiles) -> str:
    """Hash der fertigen Karte (editor#45): 64-bit FNV-1a ueber jede Kachel
    (tileMappingIndex, zeilenweise) als 4 Bytes little-endian, 16 Hex-Stellen.
    Derselbe Wert wie in OML tools/bench_learned und den OML-Tests (hashGrid),
    zum Vergleich von CPU/GPU, Seeds und Fehlerberichten. OML hat dafuer keine
    oeffentliche Funktion, darum hier nachgerechnet.

    Hash of the finished map: FNV-1a 64 over each tile as 4 little-endian
    bytes, 16 hex digits -- the value OML's bench_learned and tests print."""
    values = np.asarray(tiles).reshape(-1).astype(np.int64).tolist()
    h, p, m = _FNV_OFFSET, _FNV_PRIME, _FNV_MASK
    if values and min(values) >= 0 and max(values) < 0x10000:
        # Kacheln < 65536: die oberen zwei Bytes sind 0 (xor 0 aendert nichts),
        # also nach dem zweiten Byte dreimal mit der Primzahl malnehmen.
        # Tiles < 65536: the upper two bytes are 0, so multiply by prime^3.
        p3 = pow(p, 3, 1 << 64)
        for v in values:
            h = ((h ^ (v & 0xFF)) * p) & m
            h = ((h ^ (v >> 8)) * p3) & m
    else:
        for v in values:
            v &= 0xFFFFFFFF
            for b in range(4):
                h = ((h ^ ((v >> (8 * b)) & 0xFF)) * p) & m
    return f"{h:016x}"


def runs_text(runs: tuple[int, int] | None) -> str:
    """Netzlaeufe fuer das Zeitprotokoll. Network runs for the timing log."""
    if runs is None:
        return "unbekannt (Bibliothek ohne om_mapgen_device_used)"
    return f"GPU {runs[0]}, CPU {runs[1]}"


_COLORS = np.array([(118, 110, 92), (74, 80, 84), (196, 110, 20), (96, 104, 74),
                    (118, 110, 92)], np.uint8)


def sketch_image(sk: Sketch) -> np.ndarray:
    """Vorschaubild der Skizze (h/2, w/2, 3). Preview image of the sketch."""
    img_ = _COLORS[np.minimum(sk.ground, 4)].copy()
    img_[sk.wall > 0] = (34, 28, 20)
    img_[np.isin(sk.wall, (6, 7, 8))] = (66, 58, 46)
    return img_


def ground_field(bm, x0: int, y0: int, x1: int, y1: int) -> np.ndarray:
    """Boden der Bibliothek je Zelle im Rechteck (inklusive) -> (h, w), -1 = fest."""
    return np.array([[bm.ground_at(x, y) for x in range(x0, x1 + 1)]
                     for y in range(y0, y1 + 1)], dtype=np.int16)


# ---------------------------------------------------------------------------
# Ressourcen (editor#51, OML oml#25): Erz-Baken, Magmaschlote, Fumarolen.
# Resources: ore beacons, magma vents, fumaroles.

# Arten der Bibliothek (om_resource_kind). Library kinds.
RESOURCE_COMMON, RESOURCE_RARE, RESOURCE_VENT, RESOURCE_FUMAROLE = 0, 1, 2, 3


def resources_available() -> bool:
    """Kann die Bibliothek Ressourcen setzen (OML ab f0fcf35)?
    Can the library place resources?"""
    return is_available() and hasattr(module(), "place_resources")


def _strip_indices(op2map) -> np.ndarray:
    """Index in ``op2map.tiles`` je Zelle (zeilenweise, Form (h, w)): OP2
    speichert in 32er-Spaltenstreifen. Index into the strip-ordered tiles."""
    w, h = op2map.width, op2map.height
    xs = np.arange(w)
    ys = np.arange(h)
    return ((xs[None, :] >> 5) * h + ys[:, None]) * 32 + (xs[None, :] & 0x1F)


def map_cells_grounds(op2map) -> tuple[np.ndarray, np.ndarray | None]:
    """Zelltypen und Bodenbits (om_resource_ground) einer beliebigen Karte,
    zeilenweise als (h, w). Die Boeden kommen ueber die Kachelzuordnung der
    Karte aus dem Profil (om_resource_tile_grounds), auch fuer geladene Karten.

    Cell types and ground bits of any map, row by row; the grounds come from
    the map's own tile mappings through the profile, loaded maps included."""
    raw = np.asarray(op2map.tiles, dtype=np.uint32)[_strip_indices(op2map)]
    cells = (raw & 0x1F).astype(np.uint8)
    mapping = ((raw >> 5) & 0x7FF).astype(np.int64)
    names = [s.filename for s in op2map.tileset_sources]
    pairs = [(names[m.tileset_index] if m.tileset_index < len(names) else "",
              m.tile_graphic_index) for m in op2map.tile_mappings]
    per = np.asarray(module().tile_grounds(profile_(), pairs) or [0], dtype=np.uint8)
    grounds = np.where(mapping < len(per), per[np.minimum(mapping, len(per) - 1)], 0)
    return cells, grounds.astype(np.uint8)


def place_resources(op2map, spawns, blocked, seed: int, settings: dict):
    """Ressourcen auf ``op2map`` setzen (om_resources_place): erreichbar von
    allen Startpunkten, mit Bauplatz fuer das Gebaeude, Bodenregel aus den
    Kacheln. ``blocked`` (h, w) bool oder None: dort kein Bauplatz (Lava,
    Vulkane, vorhandene Objekte). ``settings``: Schluessel der Bibliothek
    (ore_count, ...). Liefert (Fundorte, Kennzahlen) wie
    op2maplib.place_resources.

    Place resources on the map (reachable from every spawn, room for the
    building, ground rule from the tiles). Returns (sites, stats)."""
    if not resources_available():
        raise RuntimeError(missing_text())
    cells, grounds = map_cells_grounds(op2map)
    w, h = op2map.width, op2map.height
    blk = None if blocked is None else np.asarray(blocked, dtype=np.uint8).reshape(-1).tolist()
    return module().place_resources(
        w, h, cells.reshape(-1).tolist(), [tuple(int(v) for v in p[:2]) for p in spawns],
        blk, int(seed) & 0xFFFFFFFFFFFFFFFF, grounds.reshape(-1).tolist(), **settings)

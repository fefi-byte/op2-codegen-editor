"""Pruefungen fuer "Neue Karte" ueber OP2MappingLib.

Aufruf:  python mapview/tests/mapgen_test.py
Exit 0 = alles gruen.

Erzeugt werden Karten nur noch von OP2MappingLib (C++). Geprueft wird hier
die Anbindung des Editors (`editor/app/maplib.py`): dass jede Vorlage in jeder
Groesse eine Karte liefert, die Regler ankommen, der gelernte Generator mit
Fortschritt und Abbruch laeuft, das Ergebnis eine gueltige .map wird und der
Editor ohne Bibliothek sauber meldet, dass die Kartenfunktionen fehlen. Wie
gut die Karten sind, prueft die Bibliothek in ihren eigenen Tests.

Unter Linux muss OP2MAPLIB_PATH auf eine gebaute libop2maplib.so zeigen.

Checks for "New map" via OP2MappingLib: every template in every size yields a
map, the sliders arrive, the learned generator runs with progress and cancel,
the result is a valid .map, and without the library the editor reports the
map functions as unavailable. Map quality is tested by the library itself.
On Linux OP2MAPLIB_PATH has to point to a built libop2maplib.so.
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
MAPVIEW = HERE.parent
EDITOR = MAPVIEW.parent / "editor"
for p in (MAPVIEW, EDITOR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import celltypes  # noqa: E402
import mapgen  # noqa: E402
from app import maplib  # noqa: E402
from op2map import Op2Map  # noqa: E402

from game_path import map_read, game_folder  # noqa: E402
GAME = game_folder()
_failures: list[str] = []

CLASSIC = [n for n, t in mapgen.TEMPLATES.items() if not t.get("netz")]
SIZES = (64, 128, 256)


def check(name: str, ok, info: str = "") -> bool:
    ok = bool(ok)
    print(("OK  " if ok else "FAIL") + f"  {name}" + (f"  {info}" if info else ""))
    if not ok:
        _failures.append(name)
    return ok


def library_present() -> bool:
    return maplib.is_available()


def _par(tpl="plains", **kw):
    kw.setdefault("width", 64)
    kw.setdefault("height", 64)
    kw.setdefault("seed", 7)
    return mapgen.MapGenParams.from_template(tpl, **kw)


def _ground_share(gen, ground: str) -> float:
    return float(gen.family_share.get(ground, 0.0))


def check_templates_sizes():
    """Jede klassische Vorlage in 64, 128 und 256."""
    for tpl in CLASSIC:
        for n in SIZES:
            t0 = time.perf_counter()
            try:
                gen = maplib.generate_map(_par(tpl, width=n, height=n, seed=3))
            except Exception as e:
                check(f"{tpl} {n}x{n} erzeugt", False, f"{type(e).__name__}: {e}")
                continue
            duration = time.perf_counter() - t0
            check(f"{tpl} {n}x{n} erzeugt", gen.tiles.shape == (n, n)
                  and gen.cells.shape == (n, n), f"{duration:.1f} s")
            check(f"{tpl} {n}x{n} ueberwiegend befahrbar", gen.passable_share > 0.4,
                  f"{100 * gen.passable_share:.0f} %")


def check_learned_sizes():
    """Der gelernte Generator (Vorlage "netz") in 64, 128 und 256, mit Fortschritt."""
    if not check("gelernter Generator verfuegbar", maplib.learned_available(),
                 "op2maplib mit om_mapgen_generate_learned und profiles/op2-net.bin"):
        return
    for n in SIZES:
        state: list[float] = []
        t0 = time.perf_counter()
        gen = maplib.generate_map_learned(_par("netz", width=n, height=n, seed=5), "schnell",
                                        maplib.threads_preset(), state.append)
        duration = time.perf_counter() - t0
        check(f"gelernt {n}x{n} erzeugt", gen.tiles.shape == (n, n), f"{duration:.1f} s")
        check(f"gelernt {n}x{n} meldet Fortschritt bis 1",
              len(state) > 1 and state[-1] >= 0.999
              and all(b >= a for a, b in zip(state, state[1:])),
              f"{len(state)} Meldungen, letzte {state[-1] if state else '-'}")


def check_learned_sketch_abort():
    if not maplib.learned_available():
        return
    p = _par("netz", width=128, height=128, seed=9)
    sk = maplib.sketch_(p)
    check("Skizze auf halber Aufloesung", sk.wall.shape == (64, 64), str(sk.wall.shape))
    check("Skizzenbild", maplib.sketch_image(sk).shape == (64, 64, 3))
    seen = []
    try:
        maplib.generate_map_learned(p, "schnell", 2, seen.append,
                                  abort=lambda: len(seen) >= 2)
        check("Abbruch bricht die Rechnung ab", False, "lief zu Ende")
    except maplib.Canceled:
        check("Abbruch bricht die Rechnung ab", True, f"nach {len(seen)} Meldungen")
    good = maplib.generate_map_learned(_par("netz", seed=2), "gut", 2)
    check("Stufe gut liefert eine Karte", good.tiles.shape == (64, 64))


def check_learned_device():
    """Rechnen auf CPU (1) und GPU (2) und automatisch (0) gibt dieselbe Karte
    (editor#41, OML oml#19), direkt und aus der Skizze; ohne GPU-Teil oder ohne
    GPU rechnet 2 auf der CPU. Die Anzeige sagt, was benutzt wurde.
    CPU, GPU and automatic give the same map; without a GPU, 2 runs on the CPU."""
    if not maplib.learned_available():
        return
    p = _par("netz", width=64, height=64, seed=11)
    maps = {}
    for d in (1, 2, 0):
        gen = maplib.generate_map_learned(p, "schnell", 2, device=d)
        sk = maplib.sketch_(p, 2, device=d)
        from_sketch = maplib.generate_map_learned(p, "schnell", 2, sketch_=sk, device=d)
        maps[d] = gen.tiles
        check(f"Rechnen auf {maplib.DEVICE_NAMES[d]}: aus der Skizze gleich",
              np.array_equal(gen.tiles, from_sketch.tiles))
    used = maplib.device_used(2)
    check("Rechnen auf CPU/GPU/automatisch: gleiche Karte",
          np.array_equal(maps[1], maps[2]) and np.array_equal(maps[1], maps[0]), used)
    check("Anzeige: CPU bei Rechnen auf CPU", maplib.device_used(1) == "CPU")
    check("Anzeige: Stufe gut auf der CPU", maplib.device_used(2, "gut").startswith("CPU"))
    check("Anzeige: GPU mit Namen oder CPU mit Grund",
          (used.startswith("GPU ") and len(used) > 4) or used.startswith("CPU ("), used)


def check_learned_device_used():
    """'Gerechnet auf' aus den tatsaechlichen Netzlaeufen (editor#44, OML oml#22):
    Skizze auf der GPU, dann Malen aus ihr mit CPU im selben Prozess -> CPU,
    0 GPU-Laeufe, gleiche Karte. Die Einstellung gilt je Aufruf.
    'Computed on' from the actual network runs: sketch on the GPU, painting on
    the CPU -> CPU, no GPU runs, same map."""
    if not maplib.learned_available():
        return
    p = _par("netz", width=64, height=64, seed=12)
    sk = maplib.sketch_(p, 2, device=2)
    if sk.net_runs is None:
        check("Bibliothek meldet Netzlaeufe (OML 6e68cf5)", False, "fehlt")
        return
    gpu = bool(maplib.gpu_name())
    check("Netzlaeufe Skizze: GPU, wenn eine da ist, sonst CPU",
          (sk.net_runs[0] > 0) == gpu and sum(sk.net_runs) > 0, f"{sk.net_runs} gpu={gpu}")
    on_gpu = maplib.generate_map_learned(p, "schnell", 2, sketch_=sk, device=2)
    on_cpu = maplib.generate_map_learned(p, "schnell", 2, sketch_=sk, device=1)
    direct = maplib.generate_map_learned(p, "schnell", 2, device=1)
    check("Skizze GPU, Malen CPU: 0 GPU-Laeufe",
          on_cpu.net_runs is not None and on_cpu.net_runs[0] == 0 and on_cpu.net_runs[1] > 0,
          str(on_cpu.net_runs))
    check("Skizze GPU, Malen GPU: GPU-Laeufe, wenn eine da ist",
          on_gpu.net_runs is not None and (on_gpu.net_runs[0] > 0) == gpu, str(on_gpu.net_runs))
    shown = maplib.device_used(1, "schnell", on_cpu.net_runs)
    check("Skizze GPU, Malen CPU: Anzeige CPU", shown == "CPU", shown)
    check("Skizze GPU, Malen CPU/GPU: gleiche Karte (Hash)",
          np.array_equal(on_cpu.tiles, on_gpu.tiles) and np.array_equal(on_cpu.tiles, direct.tiles),
          hashlib.md5(on_cpu.tiles.astype(np.int32).tobytes()).hexdigest())
    # Anzeige aus den Laeufen, nicht aus der Einstellung.
    # Shown from the runs, not the setting.
    check("Anzeige: Einstellung GPU, nur CPU-Laeufe -> CPU mit Grund",
          maplib.device_used(2, "schnell", (0, 5)).startswith("CPU"))
    if gpu:
        check("Anzeige: Einstellung CPU, nur GPU-Laeufe -> GPU",
              maplib.device_used(1, "schnell", (5, 0)).startswith("GPU "))
        mixed = maplib.device_used(0, "schnell", (3, 4))
        check("Anzeige: gemischt mit Zahl der Netzlaeufe",
              mixed.startswith("GPU ") and "(3 Netzlaeufe)" in mixed
              and "CPU (4 Netzlaeufe)" in mixed, mixed)
    check("Netzlaeufe zusammenzaehlen", maplib.add_runs((1, 2), None, (3, 4)) == (4, 6)
          and maplib.add_runs(None, None) is None)


def check_learned_from_sketch():
    """Karte aus der aufgehobenen Skizze (editor#25) = Karte direkt, bitgleich,
    fuer beide Stufen; auch nach einem Abbruch beim Malen und fuer eine Skizze
    der anderen Stufe. Map painted from the kept sketch = generated map."""
    if not maplib.learned_available():
        return
    if not maplib.sketch_undoable():
        check("Bibliothek kann aus der Skizze malen (OML 0a090dd)", False, "fehlt")
        return
    p = _par("netz", width=128, height=128, seed=11)
    for level_ in ("schnell", "gut"):
        direct = maplib.generate_map_learned(p, level_, 4)
        sk = maplib.sketch_(p, 4, level_=level_)
        check(f"Skizze {level_}: aufgehoben, Stufe {sk.level_}",
              sk.learned is not None and sk.level_ == level_)
        seen = []
        try:
            maplib.generate_map_learned(p, level_, 2, seen.append,
                                      abort=lambda: len(seen) >= 2, sketch_=sk)
            check(f"aus Skizze {level_}: Abbruch", False, "lief zu Ende")
        except maplib.Canceled:
            check(f"aus Skizze {level_}: Abbruch", True)
        state: list[float] = []
        painted = maplib.generate_map_learned(p, level_, 3, state.append, sketch_=sk)
        check(f"aus Skizze {level_}: bitgleich zur direkten Karte (auch nach Abbruch)",
              np.array_equal(painted.tiles, direct.tiles)
              and np.array_equal(painted.cells, direct.cells)
              and painted.spawns == direct.spawns and painted.volcanoes == direct.volcanoes)
        check(f"aus Skizze {level_}: Fortschritt bis 1",
              len(state) > 1 and state[-1] >= 0.999
              and all(b >= a for a, b in zip(state, state[1:])),
              f"{len(state)} Meldungen")
        different = "gut" if level_ == "schnell" else "schnell"
        across = maplib.generate_map_learned(p, different, 4, sketch_=sk)
        check(f"Skizze {level_}, gemalt {different}: gleiche Karte wie direkt",
              np.array_equal(across.tiles, maplib.generate_map_learned(p, different, 4).tiles))


def check_determinism():
    a = maplib.generate_map(_par(seed=42))
    b = maplib.generate_map(_par(seed=42))
    c = maplib.generate_map(_par(seed=43))
    check("gleicher Seed -> gleiche Karte", np.array_equal(a.tiles, b.tiles))
    check("anderer Seed -> andere Karte", not np.array_equal(a.tiles, c.tiles))
    check("gleicher Seed -> gleiche Karte, auch im naechsten Lauf",
          _map_in_subprocess(1) == _map_in_subprocess(2) == _md5(maplib.generate_map(
              _par(width=48, height=48, seed=7))))
    if maplib.learned_available():
        g1 = maplib.generate_map_learned(_par("netz", seed=11), "schnell", 1)
        g2 = maplib.generate_map_learned(_par("netz", seed=11), "schnell", 4)
        check("gelernt: gleicher Seed -> gleiche Karte, auch mit anderen Threads",
              np.array_equal(g1.tiles, g2.tiles))


def _md5(gen) -> str:
    return hashlib.md5(gen.tiles.astype(np.int32).tobytes()).hexdigest()


def _map_in_subprocess(hashseed: int) -> str:
    """Kartenpruefsumme aus einem eigenen Prozess mit gesetztem PYTHONHASHSEED."""
    env_ = dict(os.environ, PYTHONHASHSEED=str(hashseed))
    source_name = ("import sys, hashlib, numpy as np; sys.path[:0] = [{m!r}, {e!r}];"
              "import mapgen; from app import maplib;"
              "g = maplib.generate_map(mapgen.MapGenParams.from_template('plains', width=48, height=48, seed=7));"
              "print(hashlib.md5(g.tiles.astype(np.int32).tobytes()).hexdigest())"
              ).format(m=str(MAPVIEW), e=str(EDITOR))
    done = subprocess.run([sys.executable, "-c", source_name], cwd=str(MAPVIEW),
                            env=env_, capture_output=True, text=True)
    return done.stdout.strip().splitlines()[-1] if done.stdout.strip() else done.stderr


def check_slider():
    """Die Regler kommen in der Bibliothek an."""
    sand = maplib.generate_map(_par(width=128, height=128, mix={"san": 0.9, "mud": 0.1}))
    earth = maplib.generate_map(_par(width=128, height=128, mix={"mud": 0.9, "san": 0.1}))
    check("Mischung: viel Sand -> mehr Sand",
          _ground_share(sand, "san") > _ground_share(earth, "san") + 0.3,
          f"{_ground_share(sand, 'san'):.2f} gegen {_ground_share(earth, 'san'):.2f}")

    sp = maplib.generate_map(_par(width=128, height=128, spawns=4))
    check("Startpunkte: vier gesetzt", len(sp.spawns) == 4, str(sp.spawns))
    check("Startpunkte verbunden", sp.connected)

    without = maplib.generate_map(_par(width=128, height=128, cliffs=0.0, mountains=0.0, plateaus=0))
    with_ = maplib.generate_map(_par(width=128, height=128, cliffs=0.25, mountains=0.0, plateaus=0))
    check("Klippen: Hochflaeche waechst mit dem Regler",
          with_.plateau_share > without.plateau_share + 0.05,
          f"{without.plateau_share:.2f} -> {with_.plateau_share:.2f}")

    v = maplib.generate_map(_par(width=128, height=128, volcanoes=2))
    check("Vulkane gesetzt", len(v.volcanoes) >= 1, str(v.volcanoes))
    # Die Bibliothek liefert die Zone weiter; ob sie als Lavafelder in die
    # Mission geht, entscheidet der Editor (Schalter, Standard aus, editor#50).
    # The library still returns the zone; the editor decides (off by default).
    check("Vulkane liefern eine Lavazone (nur fuer den Schalter)",
          v.lava_zones and all(v.lava_zones), f"{[len(z) for z in v.lava_zones]}")
    check("Lavazone als Missionsdaten standardmaessig aus",
          mapgen.MapGenParams().volcano_lava_fields is False)

    mountains = maplib.generate_map(_par(width=128, height=128, mountains=0.15, plateaus=2))
    check("Berge: Zonenbericht der Bibliothek", mountains.zones.get("berge", 0) >= 1,
          str(mountains.zones))
    flat = maplib.generate_map(_par(width=128, height=128, mountains=0.0, plateaus=0))
    check("ohne Berge kein Zonenbericht", not flat.zones, str(flat.zones))

    few = maplib.generate_map(_par(width=128, height=128, details=0.0))
    much = maplib.generate_map(_par(width=128, height=128, details=1.0))
    check("Details: Regler wirkt", much.detail_share > few.detail_share,
          f"{few.detail_share:.3f} -> {much.detail_share:.3f}")

    land = maplib.generate_map(_par("newterra", width=128, height=128, seed=4))
    check("Landschaftsmodus (newterra) liefert Hochland", land.plateau_share > 0.02,
          f"{land.plateau_share:.2f}")


def check_symmetry():
    for sym in ("mirror_x", "mirror_y", "rot180", "quad"):
        gen = maplib.generate_map(_par(width=128, height=128, symmetry=sym, spawns=2 if sym != "quad" else 4))
        passable = np.isin(gen.cells, [k for k, v in celltypes.SPEED_CLASS.items()
                                        if v in ("fast", "medium", "slow")])
        if sym == "mirror_x":
            mirrored = passable[:, ::-1]
        elif sym == "mirror_y":
            mirrored = passable[::-1, :]
        else:
            mirrored = passable[::-1, ::-1]
        equal = float((passable == mirrored).mean())
        check(f"Symmetrie {sym}: Befahrbarkeit gespiegelt", equal > 0.85, f"{100 * equal:.0f} %")


def check_features():
    p = _par(width=128, height=128, seed=6)
    p.features = [mapgen.Feature(kind=mapgen.FEAT_VALLEY, where="w", to="o", size=0.6),
                  mapgen.Feature(kind=mapgen.FEAT_FREE, where="c", size=0.5)]
    gen = maplib.generate_map(p)
    check("Merkmale: Tal und Freiflaeche gesetzt",
          gen.features.get("tal", 0) >= 1 and gen.features.get("frei", 0) >= 1, str(gen.features))
    check("Merkmale: Lage gemeldet", len(gen.feature_spots) >= 2, str(gen.feature_spots))


def check_writes_map():
    raw = map_read("cm02.map")
    if not check("Vorlagenkarte gefunden", raw is not None,
                 f"in {GAME} -- OP2_GAME oder game_path in config.ini setzen"):
        return
    for name, gen in (("klassisch", maplib.generate_map(_par(seed=3))),
                      ("gelernt", maplib.generate_map_learned(_par("netz", seed=3))
                       if maplib.learned_available() else None)):
        if gen is None:
            continue
        m = mapgen.apply_to_map(Op2Map(raw), gen)
        data = m.to_bytes()
        again = Op2Map(data)
        check(f"{name}: erzeugte Karte ist wieder lesbar",
              again.width == 64 and again.height == 64, f"{again.width}x{again.height}")
        check(f"{name}: erzeugte Karte schreibt sich stabil", again.to_bytes() == data)
        check(f"{name}: Kacheln und Zelltypen kamen an",
              all(again.tile_mapping_index(x, y) == int(gen.tiles[y, x])
                  and again.cell_type(x, y) == int(gen.cells[y, x])
                  for y in range(0, 64, 7) for x in range(0, 64, 7)))
        check(f"{name}: TileGroups der Vorlage uebernommen", len(again.tile_groups) > 100,
              f"{len(again.tile_groups)}")


def check_clip_rect():
    """Clip-Rechteck: normale Karten wie bisher, Weltkarten (Breite >= 512)
    mit dem Rechteck des Originals; falsche Weltkarten werden repariert
    (editor#29).

    Clip rect: normal maps as before, world maps (width >= 512) get the
    original's rect; wrong world maps are repaired (editor#29)."""
    raw = map_read("cm02.map")
    if raw is None:
        return
    for w, h in ((64, 64), (128, 256), (256, 128)):
        m = mapgen.apply_to_map(Op2Map(raw), maplib.generate_map(_par(width=w, height=h, seed=4)))
        check(f"Clip {w}x{h}: Rechteck wie bisher", m.clip_rect == (32, 0, 31 + w, h - 2),
              str(m.clip_rect))
        check(f"Clip {w}x{h}: keine Reparatur", not m.fix_world_clip_rect())
    m = mapgen.apply_to_map(Op2Map(raw), maplib.generate_map(_par(width=512, height=256, seed=4)))
    data = m.to_bytes()
    check("Clip 512x256: Weltkarten-Rechteck", m.clip_rect == (-1, 0, 0x7FFFFFFF, 254), str(m.clip_rect))
    check("Clip 512x256: steht so in der Datei",
          Op2Map(data).clip_rect == (-1, 0, 0x7FFFFFFF, 254))
    check("Clip 512x256: nichts zu reparieren", not Op2Map(data).fix_world_clip_rect())
    bad = Op2Map(data)
    bad.clip_rect = (32, 2, 31 + 512, 250)
    check("Clip 512x256 falsch: wird repariert", bad.fix_world_clip_rect()
          and bad.clip_rect == (-1, 2, 0x7FFFFFFF, 250), str(bad.clip_rect))
    world = map_read("newworld.map")
    if world is not None:
        nw = Op2Map(world)
        check("newworld.map: Weltkarte, bleibt unveraendert",
              nw.is_world_map and not nw.fix_world_clip_rect() and nw.to_bytes() == world,
              str(nw.clip_rect))


def check_grounds():
    from app.grounds import grounds
    b = grounds()
    check("Boeden = Boeden des Profils",
          b.families == [maplib.profile_().ground_id(g) for g in range(maplib.profile_().ground_count)],
          str(b.families))
    check("Boeden: Uebergaenge bekannt", int(b.is_transition.sum()) > 100, str(int(b.is_transition.sum())))
    check("Boeden: Vulkanstempel im Profil", len(b.volcanoes) >= 1,
          str([(v.name, v.width_, v.height_) for v in b.volcanoes]))
    check("Boeden: Lava und Schnee nicht malbar, Erde/Fels/Sand schon",
          [b.family_usable(b.families.index(f)) for f in ("lav", "sno", "mud", "roc", "san")]
          == [False, False, True, True, True])


def check_without_library():
    """Ohne Bibliothek: klare Meldung statt Python-Ersatz."""
    env_ = dict(os.environ, OP2MAPLIB_PATH=str(HERE / "gibt-es-nicht.so"))
    source_name = ("import sys; sys.path[:0] = [{m!r}, {e!r}];"
              "import mapgen; from app import maplib;"
              "print('verfuegbar', maplib.is_available());"
              "\ntry:\n  maplib.generate_map(mapgen.MapGenParams())\nexcept RuntimeError as e:\n  print('generieren', e)"
              "\nfrom app.paint_layers import PaintLayers"
              "\ntry:\n  PaintLayers(None)\nexcept RuntimeError as e:\n  print('malen', e)"
              ).format(m=str(MAPVIEW), e=str(EDITOR))
    r = subprocess.run([sys.executable, "-c", source_name], cwd=str(MAPVIEW), env=env_,
                       capture_output=True, text=True)
    output = r.stdout
    check("ohne Bibliothek: nicht verfuegbar", "verfuegbar False" in output, output[-300:] + r.stderr[-300:])
    check("ohne Bibliothek: Neue Karte meldet es", "generieren OP2MappingLib nicht verfuegbar" in output)
    check("ohne Bibliothek: Malen meldet es", "malen OP2MappingLib nicht verfuegbar" in output)


def _fnv1a64_reference(values) -> str:
    """Wie OML bench_learned/hashGrid: jeder Wert 4 Bytes little-endian."""
    h = 1469598103934665603
    for v in values:
        for b in int(v).to_bytes(4, "little", signed=False):
            h = ((h ^ b) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return f"{h:016x}"


def check_map_hash():
    """Hash der fertigen Karte (editor#45) = OML-Hash (FNV-1a 64, 16 Hex):
    gegen die Goldvektoren von OML und eine einfache Nachrechnung.
    Map hash equals OML's hash: against OML's golden vectors and a reference."""
    import json
    rng = np.random.default_rng(45)
    small = rng.integers(0, 0x10000, size=(8, 8))
    big = rng.integers(0, 1 << 32, size=50, dtype=np.int64)
    check("Hash: schneller Weg = Nachrechnung (Kacheln < 65536)",
          maplib.map_hash(small) == _fnv1a64_reference(small.ravel()))
    check("Hash: allgemeiner Weg = Nachrechnung (32 Bit)",
          maplib.map_hash(big) == _fnv1a64_reference(big.ravel()))
    check("Hash: leer = FNV-Startwert", maplib.map_hash([]) == f"{1469598103934665603:016x}")
    folder = maplib.appconfig.op2maplib_dir()
    vectors = folder / "tests" / "vectors" if folder else None
    if not vectors or not vectors.is_dir():
        check("Hash: OML-Goldvektoren vorhanden", False, str(vectors))
        return
    m = maplib.module()
    profile = maplib.profile_()
    vec = json.loads((vectors / "mapgen_islands.json").read_text(encoding="utf-8"))
    gen = m.MapGenerator(vec["template"], seed=vec["seed"], **vec["settings"])
    for f in vec["features"]:
        gen.add_feature(f["kind"], f["where"], f["to"], f["size"], f["lava"])
    got = maplib.map_hash(gen.generate(profile).tiles)
    check("Hash: OML-Goldkarte Inseln", got == vec["fnv1a64"], f"{got} / {vec['fnv1a64']}")
    if maplib.learned_available():
        vec = json.loads((vectors / "mapgen_learned.json").read_text(encoding="utf-8"))
        gen = m.MapGenerator(vec["template"], seed=vec["seed"], **vec["settings"])
        r = gen.generate_learned(profile, maplib.model_(), vec["quality"])
        got = maplib.map_hash(np.array(r.tiles, dtype=np.int32).reshape(r.height, r.width))
        check("Hash: OML-Goldkarte gelernt 64x64", got == vec["fnv1a64"], f"{got} / {vec['fnv1a64']}")
    t = time.perf_counter()
    maplib.map_hash(np.zeros((512, 1024), np.int32))
    dt = time.perf_counter() - t
    check("Hash: 1024x512 in unter 3 s", dt < 3.0, f"{dt:.2f} s")


GROUPS = [check_map_hash, check_templates_sizes, check_learned_sizes, check_learned_sketch_abort,
           check_learned_from_sketch, check_learned_device, check_learned_device_used, check_determinism, check_slider, check_symmetry, check_features,
           check_writes_map, check_clip_rect, check_grounds, check_without_library]


def main() -> int:
    if not library_present():
        print("OP2MappingLib fehlt (OP2MAPLIB_PATH setzen) -- " + maplib.missing_text())
        return 1
    for g in GROUPS:
        g()
    print("\n" + ("Alle Pruefungen gruen." if not _failures
                  else f"{len(_failures)} Pruefung(en) rot: {_failures}"))
    return 0 if not _failures else 1


if __name__ == "__main__":
    sys.exit(main())

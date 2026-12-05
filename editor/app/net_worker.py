"""Gelernter Kartengenerator im eigenen Thread: OP2MappingLib (maplib.skizze,
maplib.generieren_gelernt).

The learned map generator in its own thread, computed by OP2MappingLib.
"""
from __future__ import annotations

from .common import *
from . import maplib, compute_time


# Name des Skizzen-Schritts im Zeitprotokoll. Name of the sketch step in the log.
SKETCH_STEP = "Skizze (Vorschau)"


class NetWorker(QThread):
    """Rechnet erst die Skizze (grobe Karte, editor#19), dann malt sie die Karte
    aus genau dieser Skizze (editor#25, keine zweite Skizze); abbrechbar. Eine
    mitgegebene Skizze (gleiche Parameter und Stufe, z. B. nach Abbruch) wird
    weiterverwendet. Die Zeiten landen im Zeitprotokoll (`protokoll`,
    abgeschlossen vom Panel nach dem Uebernehmen).

    Computes the sketch first, then paints the map from that very sketch
    (no second sketch); can be cancelled. A sketch passed in is reused.
    Timings go to the timing log (`protokoll`)."""
    sketch_done = Signal(object)
    progress_ = Signal(int)
    ok = Signal(object)
    err = Signal(str)

    def __init__(self, params, level_: str, sketch_=None, threads: int = 0, device: int = 0):
        super().__init__()
        self.params = params
        self.level_ = level_
        self.sketch_ = sketch_
        self.threads = threads
        # Rechnen auf: 0 automatisch, 1 CPU, 2 GPU (editor#41); `device_used` danach
        # "GPU <Name>" oder "CPU ..." aus den tatsaechlichen Netzlaeufen (editor#44).
        # Where to compute; `device_used` tells afterwards what was used.
        self.device = device
        self.device_used = ""
        # Nach der Rechnung (editor#45): Hash der fertigen Karte (16 Hex wie OML
        # bench_learned), Dauer der Skizze in Sekunden oder None (weiterverwendet).
        # After the run: map hash, sketch seconds or None when the sketch was reused.
        self.map_hash = ""
        self.sketch_seconds: float | None = None
        self.was_canceled = False
        self._stop = False
        self.log: compute_time.Log | None = None

    def request_cancel(self):
        self._stop = True

    def run(self):
        try:
            halt = lambda: self._stop
            p = self.params
            prot = compute_time.Log(f"Neue Karte {p.width}x{p.height}, gelernt {self.level_}, "
                                        f"Seed {p.seed}")
            self.log = prot
            prot.note(f"Bibliothek {maplib.library_info()}")
            prot.note(f"Rechnen auf: {maplib.DEVICE_NAMES.get(self.device, self.device)}")
            sk = self.sketch_
            # Netzlaeufe der Skizze zaehlen nur, wenn sie in diesem Lauf gerechnet
            # wurde; eine weiterverwendete lief in einem frueheren Lauf (dort
            # gemeldet), gemalt wird jetzt mit der Einstellung von jetzt.
            # The sketch's runs count only when it was drawn in this run.
            sketch_runs = None
            if sk is None or sk.level_ != self.level_:
                with prot.step(SKETCH_STEP):
                    sk = maplib.sketch_(p, self.threads, halt, prot, self.level_, self.device)
                self.sketch_seconds = prot.step_time(SKETCH_STEP)
                sketch_runs = sk.net_runs
                prot.note(f"Netzlaeufe Skizze: {maplib.runs_text(sketch_runs)}")
            else:
                prot.note("Skizze weiterverwendet")
            self.sketch_done.emit(sk)
            step = ("Malen aus der Skizze (Bibliothek)" if sk.learned is not None
                       else "Generieren (Bibliothek)")
            with prot.step(step):
                gen = maplib.generate_map_learned(
                    p, self.level_, self.threads,
                    lambda a: self.progress_.emit(int(100 * a)), halt, prot, sk, self.device)
            # Aus den tatsaechlichen Netzlaeufen von Skizze und Malen (editor#44,
            # OML oml#22), nicht aus der Einstellung: kein GPU-Teil, Selbsttest
            # fehlgeschlagen, OM_MAPGEN_GPU. Erst nach der Rechnung abfragen.
            # From the actual network runs of sketch and painting, not the setting.
            prot.note(f"Netzlaeufe Malen: {maplib.runs_text(gen.net_runs)}")
            runs = maplib.add_runs(sketch_runs, gen.net_runs)
            self.device_used = maplib.device_used(self.device, self.level_, runs)
            prot.note(f"Gerechnet auf: {self.device_used}")
            # Hash der fertigen Karte, wie OML bench_learned (editor#45).
            # Hash of the finished map, as OML's bench_learned prints it.
            self.map_hash = maplib.map_hash(gen.tiles)
            prot.note(f"Hash: {self.map_hash}")
            self.ok.emit(gen)
        except maplib.Canceled:
            self.was_canceled = True
            if self.log is not None:
                self.log.completion("abgebrochen nach")
        except Exception as e:
            self.err.emit(f"{type(e).__name__}: {e}")
            if self.log is not None:
                self.log.note(f"Fehler: {type(e).__name__}: {e}")
                self.log.completion("Fehler nach")

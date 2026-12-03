"""Gelernter Kartengenerator im eigenen Thread: OP2MappingLib (maplib.skizze,
maplib.generieren_gelernt).

The learned map generator in its own thread, computed by OP2MappingLib.
"""
from __future__ import annotations

from .common import *
from . import maplib, compute_time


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

    def __init__(self, params, level_: str, sketch_=None, threads: int = 0):
        super().__init__()
        self.params = params
        self.level_ = level_
        self.sketch_ = sketch_
        self.threads = threads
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
            sk = self.sketch_
            if sk is None or sk.level_ != self.level_:
                with prot.step("Skizze (Vorschau)"):
                    sk = maplib.sketch_(p, self.threads, halt, prot, self.level_)
            else:
                prot.note("Skizze weiterverwendet")
            self.sketch_done.emit(sk)
            step = ("Malen aus der Skizze (Bibliothek)" if sk.learned is not None
                       else "Generieren (Bibliothek)")
            with prot.step(step):
                gen = maplib.generate_map_learned(
                    p, self.level_, self.threads,
                    lambda a: self.progress_.emit(int(100 * a)), halt, prot, sk)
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

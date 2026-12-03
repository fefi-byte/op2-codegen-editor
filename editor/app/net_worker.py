"""Gelernter Kartengenerator im eigenen Thread: OP2MappingLib (maplib.skizze,
maplib.generieren_gelernt).

The learned map generator in its own thread, computed by OP2MappingLib.
"""
from __future__ import annotations

from .common import *
from . import maplib, rechenzeit


class NetzWorker(QThread):
    """Rechnet erst die Skizze (grobe Karte, editor#19), dann malt sie die Karte
    aus genau dieser Skizze (editor#25, keine zweite Skizze); abbrechbar. Eine
    mitgegebene Skizze (gleiche Parameter und Stufe, z. B. nach Abbruch) wird
    weiterverwendet. Die Zeiten landen im Zeitprotokoll (`protokoll`,
    abgeschlossen vom Panel nach dem Uebernehmen).

    Computes the sketch first, then paints the map from that very sketch
    (no second sketch); can be cancelled. A sketch passed in is reused.
    Timings go to the timing log (`protokoll`)."""
    skizze_fertig = Signal(object)
    fortschritt = Signal(int)
    ok = Signal(object)
    err = Signal(str)

    def __init__(self, params, stufe: str, skizze=None, threads: int = 0):
        super().__init__()
        self.params = params
        self.stufe = stufe
        self.skizze = skizze
        self.threads = threads
        self.abgebrochen = False
        self._stop = False
        self.protokoll: rechenzeit.Protokoll | None = None

    def abbrechen(self):
        self._stop = True

    def run(self):
        try:
            halt = lambda: self._stop
            p = self.params
            prot = rechenzeit.Protokoll(f"Neue Karte {p.width}x{p.height}, gelernt {self.stufe}, "
                                        f"Seed {p.seed}")
            self.protokoll = prot
            prot.notiz(f"Bibliothek {maplib.bibliothek_info()}")
            sk = self.skizze
            if sk is None or sk.stufe != self.stufe:
                with prot.schritt("Skizze (Vorschau)"):
                    sk = maplib.skizze(p, self.threads, halt, prot, self.stufe)
            else:
                prot.notiz("Skizze weiterverwendet")
            self.skizze_fertig.emit(sk)
            schritt = ("Malen aus der Skizze (Bibliothek)" if sk.gelernt is not None
                       else "Generieren (Bibliothek)")
            with prot.schritt(schritt):
                gen = maplib.generieren_gelernt(
                    p, self.stufe, self.threads,
                    lambda a: self.fortschritt.emit(int(100 * a)), halt, prot, sk)
            self.ok.emit(gen)
        except maplib.Abgebrochen:
            self.abgebrochen = True
            if self.protokoll is not None:
                self.protokoll.abschluss("abgebrochen nach")
        except Exception as e:
            self.err.emit(f"{type(e).__name__}: {e}")
            if self.protokoll is not None:
                self.protokoll.notiz(f"Fehler: {type(e).__name__}: {e}")
                self.protokoll.abschluss("Fehler nach")

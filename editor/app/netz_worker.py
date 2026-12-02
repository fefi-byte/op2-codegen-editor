"""Gelernter Kartengenerator im eigenen Thread: OP2MappingLib (maplib.skizze,
maplib.generieren_gelernt).

The learned map generator in its own thread, computed by OP2MappingLib.
"""
from __future__ import annotations

from .common import *
from . import maplib, rechenzeit


class NetzWorker(QThread):
    """Rechnet erst die Skizze (nur kleine Karten, siehe maplib.skizze_vorab),
    dann die Karte; abbrechbar. Die Zeiten landen im Zeitprotokoll
    (`protokoll`, abgeschlossen vom Panel nach dem Uebernehmen).

    Computes the sketch first (small maps only), then the map; can be
    cancelled. Timings go to the timing log (`protokoll`)."""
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
            if sk is None and maplib.skizze_vorab(p):
                with prot.schritt("Skizze (Vorschau)"):
                    sk = maplib.skizze(p, self.threads, halt, prot)
            if sk is not None:
                self.skizze_fertig.emit(sk)
            with prot.schritt("Generieren (Bibliothek)"):
                gen = maplib.generieren_gelernt(
                    p, self.stufe, self.threads,
                    lambda a: self.fortschritt.emit(int(100 * a)), halt, prot)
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

"""Kartenansicht in Kacheln (editor/app/kartenbild.py, Issue editor#3).

Prueft, dass das Kachel-Element bei 1:1 pixelgenau dasselbe Bild liefert wie
das fruehere Gesamtbild (render_array), dass Aenderungen an Feldern nur ihre
Bloecke neu aufbauen und richtig erscheinen, und dass der Zwischenspeicher
seine Obergrenze einhaelt. Braucht eine Outpost-2-Installation (game_path in
config.ini), sonst wird uebersprungen.

Tiled map view: pixel-exact equality with the former full image at 1:1,
correct partial invalidation, and the cache limit. Needs an OP2 install.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pytest

WURZEL = Path(__file__).resolve().parent.parent
for p in (WURZEL / "mapview", WURZEL / "codegen", WURZEL / "editor"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF, Qt          # noqa: E402
from PySide6.QtGui import QImage, QPainter     # noqa: E402
from PySide6.QtWidgets import QApplication, QGraphicsScene  # noqa: E402

import appconfig                               # noqa: E402
from op2map import Op2Map                      # noqa: E402
from op2res import FolderResources             # noqa: E402
from render import render_array                # noqa: E402
from tileset import TILE, load_tileset         # noqa: E402


@pytest.fixture(scope="module")
def karte():
    try:
        res = FolderResources(appconfig.game_path())
    except Exception as e:
        pytest.skip(f"keine OP2-Installation: {e}")
    namen = [n for n in res.names() if n.lower().endswith(".map")]
    if not namen:
        pytest.skip("keine Karten im Spielordner")
    QApplication.instance() or QApplication([])
    m = Op2Map(res.read_file(sorted(namen)[0]))
    saetze = {}
    for i, ts in enumerate(m.tileset_sources):
        if ts.filename:
            saetze[i] = load_tileset(res.read_file(ts.filename + ".bmp"))
    return m, res, saetze


def _bild(item, quelle: QRectF, massstab: float = 1.0) -> np.ndarray:
    """Szenenausschnitt rendern -> (h, w, 3). Render a scene region."""
    szene = QGraphicsScene()
    szene.addItem(item)
    w, h = int(quelle.width() * massstab), int(quelle.height() * massstab)
    img = QImage(w, h, QImage.Format_RGB32)
    img.fill(0)
    p = QPainter(img)
    szene.render(p, QRectF(0, 0, w, h), quelle, Qt.IgnoreAspectRatio)
    p.end()
    szene.removeItem(item)
    a = np.frombuffer(img.constBits(), np.uint8).reshape(h, img.bytesPerLine())
    a = a[:, :w * 4].reshape(h, w, 4)
    return a[:, :, [2, 1, 0]].copy()      # BGRA -> RGB


def test_eins_zu_eins_pixelgenau(karte):
    from app.kartenbild import KartenItem
    m, res, saetze = karte
    item = KartenItem(m, lambda: saetze)
    soll = render_array(m, res)
    # Ausschnitt ueber Blockgrenzen hinweg / region across block borders
    quelle = QRectF(300, 200, 900, 700)
    ist = _bild(item, quelle)
    assert np.array_equal(ist, soll[200:900, 300:1200])


def test_aenderung_erscheint(karte):
    from app.kartenbild import KartenItem
    m, res, saetze = karte
    item = KartenItem(m, lambda: saetze)
    quelle = QRectF(0, 0, 40 * TILE, 30 * TILE)
    _bild(item, quelle)                            # Bloecke fuellen
    x, y = 17, 16                                   # Blockgrenze bei 16
    alt = m.tile_mapping_index(x, y)
    neu = m.tile_mapping_index(0, 0)
    if neu == alt:
        neu = m.tile_mapping_index(5, 3)
    try:
        m.set_tile_mapping_index(x, y, neu)
        item.kacheln_geaendert([(x, y)])
        ist = _bild(item, quelle)
        soll = render_array(m, res)[:30 * TILE, :40 * TILE]
        assert np.array_equal(ist, soll)
    finally:
        m.set_tile_mapping_index(x, y, alt)


def test_verkleinert_und_obergrenze(karte):
    from app import kartenbild
    m, _res, saetze = karte
    grenze = 3 * 1024 * 1024
    item = kartenbild.KartenItem(m, lambda: saetze, cache_bytes=grenze)
    voll = QRectF(0, 0, m.width * TILE, m.height * TILE)
    for massstab in (1.0, 0.5, 0.2, 0.05):
        bild = _bild(item, voll, massstab)
        # Kein schwarzes Loch: die Karte ist ueberall gezeichnet.
        assert bild.reshape(-1, 3).max(axis=1).mean() > 10
        assert item._cache_bytes <= grenze + kartenbild.CHUNK_PX ** 2 * 4


def test_stufenwahl():
    from app.kartenbild import stufe_fuer
    assert stufe_fuer(64) == 32
    assert stufe_fuer(32) == 32
    assert stufe_fuer(20) == 32
    assert stufe_fuer(16) == 16
    assert stufe_fuer(5) == 8
    assert stufe_fuer(0.3) == 1

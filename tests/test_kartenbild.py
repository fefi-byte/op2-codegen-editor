"""Kartenansicht in Kacheln (editor/app/map_image.py, Issue editor#3).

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

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT / "mapview", ROOT / "codegen", ROOT / "editor"):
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
def map_():
    try:
        res = FolderResources(appconfig.game_path())
    except Exception as e:
        pytest.skip(f"keine OP2-Installation: {e}")
    name_list = [n for n in res.names() if n.lower().endswith(".map")]
    if not name_list:
        pytest.skip("keine Karten im Spielordner")
    QApplication.instance() or QApplication([])
    m = Op2Map(res.read_file(sorted(name_list)[0]))
    sets = {}
    for i, ts in enumerate(m.tileset_sources):
        if ts.filename:
            sets[i] = load_tileset(res.read_file(ts.filename + ".bmp"))
    return m, res, sets


def _image(item, source_name: QRectF, scale: float = 1.0) -> np.ndarray:
    """Szenenausschnitt rendern -> (h, w, 3). Render a scene region."""
    scene = QGraphicsScene()
    scene.addItem(item)
    w, h = int(source_name.width() * scale), int(source_name.height() * scale)
    img = QImage(w, h, QImage.Format_RGB32)
    img.fill(0)
    p = QPainter(img)
    scene.render(p, QRectF(0, 0, w, h), source_name, Qt.IgnoreAspectRatio)
    p.end()
    scene.removeItem(item)
    a = np.frombuffer(img.constBits(), np.uint8).reshape(h, img.bytesPerLine())
    a = a[:, :w * 4].reshape(h, w, 4)
    return a[:, :, [2, 1, 0]].copy()      # BGRA -> RGB


def test_one_to_one_pixel_exact(map_):
    from app.map_image import MapsItem
    m, res, sets = map_
    item = MapsItem(m, lambda: sets)
    wanted = render_array(m, res)
    # Ausschnitt ueber Blockgrenzen hinweg / region across block borders
    source_name = QRectF(300, 200, 900, 700)
    actual = _image(item, source_name)
    assert np.array_equal(actual, wanted[200:900, 300:1200])


def test_change_appears(map_):
    from app.map_image import MapsItem
    m, res, sets = map_
    item = MapsItem(m, lambda: sets)
    source_name = QRectF(0, 0, 40 * TILE, 30 * TILE)
    _image(item, source_name)                            # Bloecke fuellen
    x, y = 17, 16                                   # Blockgrenze bei 16
    old_value = m.tile_mapping_index(x, y)
    new_value = m.tile_mapping_index(0, 0)
    if new_value == old_value:
        new_value = m.tile_mapping_index(5, 3)
    try:
        m.set_tile_mapping_index(x, y, new_value)
        item.tiles_changed([(x, y)])
        actual = _image(item, source_name)
        wanted = render_array(m, res)[:30 * TILE, :40 * TILE]
        assert np.array_equal(actual, wanted)
    finally:
        m.set_tile_mapping_index(x, y, old_value)


def test_shrunk_and_upper_limit(map_):
    from app import map_image
    m, _res, sets = map_
    limit = 3 * 1024 * 1024
    item = map_image.MapsItem(m, lambda: sets, cache_bytes=limit)
    full = QRectF(0, 0, m.width * TILE, m.height * TILE)
    for scale in (1.0, 0.5, 0.2, 0.05):
        img_ = _image(item, full, scale)
        # Kein schwarzes Loch: die Karte ist ueberall gezeichnet.
        assert img_.reshape(-1, 3).max(axis=1).mean() > 10
        assert item._cache_bytes <= limit + map_image.CHUNK_PX ** 2 * 4


def test_level_choice():
    from app.map_image import level_for
    assert level_for(64) == 32
    assert level_for(32) == 32
    assert level_for(20) == 32
    assert level_for(16) == 16
    assert level_for(5) == 8
    assert level_for(0.3) == 1

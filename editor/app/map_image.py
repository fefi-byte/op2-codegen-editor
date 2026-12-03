"""Kartenansicht in Kacheln: nur der sichtbare Ausschnitt wird gezeichnet.

Frueher lag die ganze Karte als EIN Pixmap in voller Aufloesung (32 px je
Kachel) in der Szene. Bei 1024x512 sind das 32768x16384 Pixel -- mit den
Zwischenkopien beim Aufbau ueber 5 GB Arbeitsspeicher.

Jetzt zeichnet ein eigenes Szenen-Element die Karte in Bloecken von hoechstens
CHUNK_PX x CHUNK_PX Pixeln, und zwar nur die, die gerade sichtbar sind. Die
Bloecke liegen in einem Zwischenspeicher mit fester Obergrenze (aelteste
fliegen zuerst raus). Beim Herauszoomen kommen verkleinerte Stufen zum Zug
(16, 8, 4, 2, 1 px je Kachel, aus den Kachelgrafiken gemittelt): ein Block
deckt dann entsprechend mehr Karte ab, die Zahl der sichtbaren Bloecke bleibt
klein. Der Speicherbedarf haengt damit nicht mehr von der Kartengroesse ab.

Malen und Rueckgaengig verwerfen nur die Bloecke, in denen sich etwas
geaendert hat.

Tiled map view: only the visible part is drawn. The map used to be ONE
full-resolution pixmap (over 5 GB at 1024x512 incl. the temporary copies).
Now a custom scene item draws the map in blocks of at most CHUNK_PX x CHUNK_PX
pixels, only the visible ones, kept in a size-capped LRU cache. Zoomed out,
reduced levels (16..1 px per tile, averaged from the tile graphics) are used,
so one block covers more of the map and the number of visible blocks stays
small. Painting and undo only drop the blocks that changed.
"""
from __future__ import annotations

from collections import OrderedDict

import numpy as np
from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QGraphicsItem

from op2map import CELL_TYPE_BITS, MAPPING_INDEX_MASK
from tileset import TILE

# Kantenlaenge eines Blocks im Bild (in Pixeln, auf jeder Stufe gleich).
# Edge length of one block in the image (pixels, the same on every level).
CHUNK_PX = 512
# Obergrenze des Zwischenspeichers. Ein Block hat hoechstens 1 MB (512x512x4);
# selbst ein 4K-Bildschirm braucht je Stufe weniger als 100 davon.
# Cache limit. One block is at most 1 MB; even a 4K screen needs fewer than
# 100 of them per level.
CACHE_BYTES = 160 * 1024 * 1024
# Aufloesungsstufen in Pixeln je Kachel. Resolution levels, px per tile.
STUFEN = (32, 16, 8, 4, 2, 1)


def stufe_fuer(bildschirm_px: float) -> int:
    """Kleinste Stufe, die noch mindestens so fein ist wie der Bildschirm.

    Smallest level that is still at least as fine as the screen."""
    beste = STUFEN[0]
    for tp in STUFEN:
        if tp >= bildschirm_px:
            beste = tp
    return beste


class KartenItem(QGraphicsItem):
    """Szenen-Element fuer das Kartenbild (ersetzt das grosse Pixmap).

    Scene item for the map image (replaces the big pixmap)."""

    def __init__(self, karte, tilesets, cache_bytes: int = CACHE_BYTES):
        # tilesets: Aufruf, der {tileset_index: Tileset} liefert -- erst beim
        # ersten Zeichnen gebraucht. tilesets: callable returning the dict,
        # only needed on the first paint.
        super().__init__()
        self._karte = karte
        self._tilesets = tilesets
        self._cache_grenze = cache_bytes
        self._cache: OrderedDict[tuple[int, int, int], QPixmap] = OrderedDict()
        self._cache_bytes = 0
        self._luts: dict[int, np.ndarray] = {}
        self.setFlag(QGraphicsItem.ItemUsesExtendedStyleOption, True)
        self.setZValue(-1)                   # Hintergrund / background
        self._rect = QRectF(0, 0, karte.width * TILE, karte.height * TILE)
        self._raster_aufbauen()

    # ------------------------------------------------------------------
    # Daten / data

    def _raster_aufbauen(self):
        """Kachelnummer je Feld als (Hoehe, Breite)-Array.

        Die Karte speichert in senkrechten 32er-Streifen; die Umrechnung
        geschieht einmal hier, danach nur noch punktuell.
        Mapping index per cell as a (height, width) array."""
        k = self._karte
        w, h = k.width, k.height
        tiles = np.asarray(k.tiles, dtype=np.uint32)
        ys, xs = np.meshgrid(np.arange(h), np.arange(w), indexing="ij")
        index = ((xs >> 5) * h + ys) * 32 + (xs & 0x1F)
        self._raster = ((tiles[index] >> CELL_TYPE_BITS)
                        & MAPPING_INDEX_MASK).astype(np.uint16)

    def _lut(self, tp: int) -> np.ndarray:
        """Kachelgrafiken als (Anzahl+1, tp, tp) uint32 (0xFFRRGGBB).

        Der letzte Eintrag ist schwarz -- fuer Nummern ohne gueltige Grafik
        (wie im alten Bild, das an diesen Stellen leer blieb).
        Tile graphics per mapping index; the last entry is black."""
        lut = self._luts.get(tp)
        if lut is not None:
            return lut
        if tp == TILE:
            maps = self._karte.tile_mappings
            saetze = self._tilesets()
            rgb = np.zeros((MAPPING_INDEX_MASK + 2, TILE, TILE, 3), np.uint8)
            for i, m in enumerate(maps[:MAPPING_INDEX_MASK + 1]):
                ts = saetze.get(m.tileset_index)
                if ts is None or m.tile_graphic_index >= ts.num_tiles:
                    continue
                g = m.tile_graphic_index
                rgb[i] = ts.palette[ts.pixels[g * TILE:(g + 1) * TILE, :]][:, :, :3]
            self._rgb32 = rgb
        else:
            self._lut(TILE)                 # legt self._rgb32 an / builds _rgb32
            f = TILE // tp
            rgb = (self._rgb32.reshape(-1, tp, f, tp, f, 3)
                   .mean(axis=(2, 4)).round().astype(np.uint8))
        rgb = rgb.astype(np.uint32)
        lut = (0xFF000000 | (rgb[..., 0] << 16) | (rgb[..., 1] << 8) | rgb[..., 2])
        lut = np.ascontiguousarray(lut.astype(np.uint32))
        self._luts[tp] = lut
        return lut

    def _block(self, tp: int, cx: int, cy: int) -> QPixmap:
        """Block (cx, cy) der Stufe tp holen oder erzeugen.

        Get or build block (cx, cy) of level tp."""
        key = (tp, cx, cy)
        pix = self._cache.get(key)
        if pix is not None:
            self._cache.move_to_end(key)
            return pix
        n = CHUNK_PX // tp
        x0, y0 = cx * n, cy * n
        teil = self._raster[y0:y0 + n, x0:x0 + n]
        lut = self._lut(tp)
        # Nummern ausserhalb der Tabelle -> schwarzer letzter Eintrag.
        teil = np.minimum(teil, len(lut) - 1)
        hh, ww = teil.shape
        bild = lut[teil]                                  # (hh, ww, tp, tp)
        bild = np.ascontiguousarray(bild.transpose(0, 2, 1, 3)).reshape(hh * tp, ww * tp)
        img = QImage(bild.data, ww * tp, hh * tp, ww * tp * 4, QImage.Format_RGB32)
        pix = QPixmap.fromImage(img.copy())
        self._cache[key] = pix
        self._cache_bytes += ww * tp * hh * tp * 4
        while self._cache_bytes > self._cache_grenze and len(self._cache) > 1:
            _k, alt = self._cache.popitem(last=False)
            self._cache_bytes -= alt.width() * alt.height() * 4
        return pix

    # ------------------------------------------------------------------
    # Aenderungen / changes

    def kacheln_geaendert(self, coords) -> None:
        """Felder neu aus der Karte lesen und ihre Bloecke verwerfen.

        Re-read the cells from the map and drop their blocks."""
        k = self._karte
        w, h = k.width, k.height
        betroffen: set[tuple[int, int, int]] = set()
        x_min = y_min = 1 << 30
        x_max = y_max = -1
        for x, y in coords:
            if not (0 <= x < w and 0 <= y < h):
                continue
            self._raster[y, x] = k.tile_mapping_index(x, y)
            for tp in STUFEN:
                n = CHUNK_PX // tp
                betroffen.add((tp, x // n, y // n))
            x_min, y_min = min(x_min, x), min(y_min, y)
            x_max, y_max = max(x_max, x), max(y_max, y)
        if x_max < 0:
            return
        for key in betroffen:
            pix = self._cache.pop(key, None)
            if pix is not None:
                self._cache_bytes -= pix.width() * pix.height() * 4
        self.update(QRectF(x_min * TILE, y_min * TILE,
                           (x_max - x_min + 1) * TILE, (y_max - y_min + 1) * TILE))

    def alles_neu(self) -> None:
        """Ganze Karte neu einlesen (nach Aenderungen an vielen Stellen)."""
        self._raster_aufbauen()
        self._cache.clear()
        self._cache_bytes = 0
        self.update()

    def zwischenspeicher_mb(self) -> float:
        return self._cache_bytes / (1024 * 1024)

    # ------------------------------------------------------------------
    # QGraphicsItem

    def boundingRect(self) -> QRectF:
        return self._rect

    def paint(self, painter, option, widget=None):
        lod = option.levelOfDetailFromTransform(painter.worldTransform())
        tp = stufe_fuer(TILE * lod)
        n = CHUNK_PX // tp                  # Kacheln je Block / tiles per block
        szene = n * TILE                    # Szenengroesse je Block
        r = option.exposedRect.intersected(self._rect)
        if r.isEmpty():
            return
        w, h = self._karte.width, self._karte.height
        cx0, cy0 = int(r.left() // szene), int(r.top() // szene)
        cx1 = min(int((r.right() - 1e-6) // szene), (w - 1) // n)
        cy1 = min(int((r.bottom() - 1e-6) // szene), (h - 1) // n)
        for cy in range(max(cy0, 0), cy1 + 1):
            for cx in range(max(cx0, 0), cx1 + 1):
                pix = self._block(tp, cx, cy)
                ziel = QRectF(cx * szene, cy * szene,
                              pix.width() * TILE / tp, pix.height() * TILE / tp)
                painter.drawPixmap(ziel, pix, QRectF(pix.rect()))

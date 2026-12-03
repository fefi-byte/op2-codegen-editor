"""Echte Spielgrafik fuer Fahrzeuge und Gebaeude (op2_art.prt + OP2_ART.BMP).

- op2_art.prt: Paletten, Bild-Metadaten und Animationen (Format wie in
  OP2Utility/ArtFile). OPU legt sie unter OPU/base/sprites/ ab.
- OP2_ART.BMP: alle Bilder als 8-Bit-Pixel in einer grossen Datei.
- resources/unit_anims.json: welcher Animations-Index zu welchem Typ gehoert,
  getrennt nach Eden und Plymouth (aus den Tabellen in Outpost2.exe gelesen).
- color.bmp: die sechs Spielerfarben (je 24 Paletteneintraege), mit denen
  die Bereiche 1..23 der Einheiten-Palette ersetzt werden.

Fehlt etwas davon, liefert `SpriteSatz.bild()` None und der Editor zeichnet
wie bisher farbige Rechtecke.

Real game graphics for vehicles and buildings. Missing files -> None, the
editor then falls back to coloured rectangles.
"""
from __future__ import annotations

import json
import struct
from pathlib import Path

from PySide6.QtCore import QPoint
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap

HERE = Path(__file__).resolve().parent

# Index 5 = Normalansicht bei Gebaeuden; Fahrzeuge: 16 Bilder (0 = Osten,
# im Uhrzeigersinn in 22,5-Grad-Schritten). Das Spiel kennt beim Erzeugen nur
# 8 Richtungen (UnitDirection East..NorthEast) -> Bild = Richtung * 2.
# Vehicles: 16 images clockwise from east; the game spawns in 8 directions.
BUILDING_NORMAL = 5
VEHICLE_DIRECTION = 2          # Bildindex fuer Richtung 1 (Suedost)


def _image_direction(direction) -> int:
    if direction is None:
        return VEHICLE_DIRECTION
    return (int(direction) % 8) * 2
_PLAYER_COLORS_STANDARD = [          # Fallback, falls color.bmp fehlt
    (7, 7, 147), (147, 8, 7), (8, 147, 7), (147, 147, 7), (7, 145, 147), (145, 7, 147),
]


def _find(roots, name_list) -> Path | None:
    """Datei case-insensitiv in mehreren Ordnern suchen."""
    for w in roots:
        w = Path(w)
        if not w.is_dir():
            continue
        small = {p.name.lower(): p for p in w.iterdir() if p.is_file()}
        for n in name_list:
            if n.lower() in small:
                return small[n.lower()]
    return None


class SpriteSet:
    def __init__(self, game_folder):
        g = Path(game_folder)
        self._prt = _find([g / "OPU" / "base" / "sprites", g, g / "sprites"], ["op2_art.prt"])
        self._bmp = _find([g, g / "OPU" / "base" / "sprites", g / "OPU"], ["OP2_ART.BMP"])
        self._colors = _find([g / "OPU" / "base" / "sprites", g], ["color.bmp"])
        self._loaded = False
        self._ok = False
        self._cache: dict = {}
        try:
            self._table = json.loads((HERE / "resources" / "unit_anims.json").read_text("utf-8"))
        except Exception:
            self._table = {}

    @property
    def is_available(self) -> bool:
        self._load()
        return self._ok

    # ------------------------------------------------------------------
    def _load(self):
        if self._loaded:
            return
        self._loaded = True
        if not (self._prt and self._bmp and self._table):
            return
        try:
            self._prt_read(self._prt.read_bytes())
            self._pixel = self._bmp.read_bytes()
            self._player_colors = self._colors_read()
            self._ok = True
        except Exception as e:                  # kaputte/fremde Datei: Rechtecke
            import sys
            print(f"Sprites nicht geladen: {e}", file=sys.stderr)
            self._ok = False

    def _prt_read(self, d: bytes):
        p = 0
        tag, n = struct.unpack_from("<4sI", d, p)
        if tag != b"CPAL":
            raise ValueError("op2_art.prt: kein CPAL-Kopf")
        p += 8
        self._palettes = []
        for _ in range(n):
            p += 28                                     # PPAL/head/data-Kopf
            self._palettes.append([tuple(d[p + 4 * k:p + 4 * k + 3]) for k in range(256)])
            p += 1024
        nb = struct.unpack_from("<I", d, p)[0]
        p += 4
        self._images = [struct.unpack_from("<IIIIHH", d, p + 20 * k) for k in range(nb)]
        p += 20 * nb
        na = struct.unpack_from("<I", d, p)[0]
        p += 16
        self._anims = []
        for _ in range(na):
            p += 4 + 16                                 # unknown + selectionRect
            dx, dy = struct.unpack_from("<2i", d, p)
            p += 8 + 4
            fc = struct.unpack_from("<I", d, p)[0]
            p += 4
            first = None
            for f in range(fc):
                lm, ub = d[p], d[p + 1]
                p += 2
                if lm & 0x80:
                    p += 2
                if ub & 0x80:
                    p += 2
                layers = []
                for _l in range(lm & 0x7F):
                    bi, _u, _fi, ox, oy = struct.unpack_from("<HBBhh", d, p)
                    p += 8
                    layers.append((bi, ox, oy))
                if f == 0:
                    first = layers
            nuc = struct.unpack_from("<I", d, p)[0]
            p += 4 + 16 * nuc
            self._anims.append(((dx, dy), first or []))

    def _colors_read(self):
        if self._colors is None:
            return None
        d = self._colors.read_bytes()
        pal = d[54:54 + 1024]
        groups = []
        for g in range(6):
            groups.append([(pal[(g * 24 + i) * 4 + 2], pal[(g * 24 + i) * 4 + 1],
                             pal[(g * 24 + i) * 4]) for i in range(24)])
        return groups

    # ------------------------------------------------------------------
    def _palette(self, no: int, player_: int):
        pal = list(self._palettes[no])
        # Spielerfarbe: Paletten mit dem blauen Standardbereich 1..23 umfaerben.
        groups = self._player_colors
        if groups and pal[1:24] == groups[0][1:24] and player_ > 0:
            pal[1:24] = groups[player_ % 6][1:24]
        return pal

    def _image(self, index: int, player_: int) -> QImage | None:
        sl, off, h, w, type_name, pal_no = self._images[index]
        start = off + 14 + 40 + 1024
        shadow = bool(type_name & 4)
        if shadow:
            # Schatten sind 1 Bit je Pixel. Das Feld "Zeilenbreite" zaehlt hier
            # BITS, nicht Bytes -- die echte Zeile ist auf 32 Bit aufgerundet.
            # Mit sl als Byte-Breite kamen die schraegen Streifen unter den
            # Fahrzeugen heraus. / Shadows: 1 bpp, the width field is in bits.
            step = ((sl + 31) // 32) * 4
        else:
            step = sl
        data_ = bytes(self._pixel[start:start + step * h])
        if len(data_) < step * h:
            return None
        if shadow:
            img = QImage(data_, w, h, step, QImage.Format_Mono)
            img.setColorTable([0, QColor(0, 0, 0, 110).rgba()])
        else:
            img = QImage(data_, w, h, step, QImage.Format_Indexed8)
            pal = self._palette(pal_no, player_)
            img.setColorTable([0] + [QColor(*pal[i]).rgba() for i in range(1, 256)])
        # Kopie: QImage teilt sonst den Python-Puffer.
        return img.convertToFormat(QImage.Format_ARGB32_Premultiplied)

    def _anim_index(self, map_id: str, plymouth: bool, direction=None) -> int | None:
        if not self._table:
            return None
        colony = "plymouth" if plymouth else "eden"
        other = "eden" if plymouth else "plymouth"
        for v in (colony, other):
            item_list = self._table.get(v, {}).get(map_id)
            if not item_list:
                continue
            if len(item_list) == 16:                         # Fahrzeug
                r = _image_direction(direction)
                i = item_list[r] if item_list[r] is not None else item_list[0]
            else:
                i = item_list[BUILDING_NORMAL] if len(item_list) > BUILDING_NORMAL else None
                if i is None and item_list[1] is not None:
                    # Ohne Normalansicht (Wachposten, Garage): die Stufe
                    # "leicht beschaedigt" -- sie zeigt das ganze Gebaeude.
                    # No normal view: "lightly damaged" shows the whole building.
                    i = item_list[1]
            if i is not None and i >= 0:
                return i
        return None

    # Waffentuerme: Index in den Tabellen [Wachposten, Tiger, Lynx, Panther]
    _TOWER_COLUMN = {"mapGuardPost": 0, "mapTiger": 1, "mapLynx": 2, "mapPanther": 3}
    # Standardwaffe, wenn keine gewaehlt ist (Eden / Plymouth)
    _TOWER_STANDARD = ("mapLaser", "mapMicrowave")

    def _tower_index(self, map_id, plymouth, weapon, direction=None) -> int | None:
        column = self._TOWER_COLUMN.get(map_id)
        if column is None:
            return None
        towers = self._table.get("turrets", {})
        if not weapon or weapon in ("mapNone", "mapAny"):
            weapon = self._TOWER_STANDARD[1 if plymouth else 0]
        # Waffen ohne Turm-Tabelle (z.B. EMP: Grafik haengt am Spieler) --
        # lieber nur das Fahrgestell als einen falschen Turm.
        # Weapons without a turret table: chassis only, never a wrong turret.
        tab = towers.get(weapon)
        if not tab or not tab[column]:
            return None
        # Wachposten haben keine Richtung -> Standardbild.
        r = VEHICLE_DIRECTION if map_id == "mapGuardPost" else _image_direction(direction)
        return tab[column][r]

    def img_(self, map_id: str, plymouth: bool, player_: int = 0, weapon: str | None = None,
             direction: int | None = None):
        """(QPixmap, QPoint) -- Bild und Versatz zur Mitte der Bezugskachel,
        oder None, wenn es fuer diesen Typ keine Grafik gibt. Kampffahrzeuge
        und Wachposten bekommen den Turm ihrer Waffe obenauf. `richtung` 0..7 wie
        UnitDirection (0 = Osten, im Uhrzeigersinn); None = Suedost."""
        item_key = (map_id, plymouth, player_, weapon, direction)
        if item_key in self._cache:
            return self._cache[item_key]
        self._load()
        res = None
        if self._ok:
            a = self._anim_index(map_id, plymouth, direction)
            if a is not None and 0 <= a < len(self._anims):
                (dx, dy), layers = self._anims[a]
                layers = [(bi, ox - dx, oy - dy) for bi, ox, oy in layers]
                t = self._tower_index(map_id, plymouth, weapon, direction)
                if t is not None and 0 <= t < len(self._anims):
                    (tx, ty), tower = self._anims[t]
                    layers += [(bi, ox - tx, oy - ty) for bi, ox, oy in tower]
                res = self._compose(layers, 0, 0, player_)
        self._cache[item_key] = res
        return res

    def _compose(self, layers, dx, dy, player_):
        if not layers:
            return None
        parts = []
        for bi, ox, oy in layers:
            if 0 <= bi < len(self._images):
                pil_img = self._image(bi, player_)
                if pil_img is not None:
                    parts.append((pil_img, ox, oy))
        if not parts:
            return None
        x0 = min(ox for _i, ox, _oy in parts)
        y0 = min(oy for _i, _ox, oy in parts)
        x1 = max(ox + i.width() for i, ox, _oy in parts)
        y1 = max(oy + i.height() for i, _ox, oy in parts)
        total = QImage(x1 - x0, y1 - y0, QImage.Format_ARGB32_Premultiplied)
        total.fill(0)
        p = QPainter(total)
        # Schatten zuerst, dann die Farbbilder darueber.
        for pil_img, ox, oy in parts:
            p.drawImage(ox - x0, oy - y0, pil_img)
        p.end()
        return QPixmap.fromImage(total), QPoint(x0 - dx, y0 - dy)

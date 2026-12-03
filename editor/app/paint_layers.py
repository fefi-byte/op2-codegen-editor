"""Malebenen: Absicht statt Kacheln.

Der alte Gelaende-Tab liess einzelne Kacheln stempeln. Das ist die falsche
Ebene: welche Kachel an einer Klippenkante richtig ist, haengt vom Umfeld ab,
und wer das von Hand setzt, kaempft gegen die Kachelgrammatik statt zu
gestalten.

Hier wird stattdessen die ABSICHT gemalt, in zwei Ebenen neben der Karte:

    hoehe     0 = Tiefland, 1 = Hochland  -> Klippen entstehen an der Grenze
    familie   Erde, Fels, Sand, Bewuchs, Schnee

Aus diesen beiden Ebenen rechnet `synth_region` die Kacheln aus. Die Kacheln
waehlt OP2MappingLib (`BlendMap.paint`/`resolve`, Klippen mit `draw_cliff`);
hier stehen nur noch die Ebenen selbst und was der Editor um die Bibliothek
herum braucht (Glaettung des Umrisses, Anker der Klippenenden, Wandhoehe "wie
Karte"). Ohne Bibliothek gibt es keine Malebenen: `PaintLayers` wirft dann
RuntimeError mit `maplib.fehlt_text()`.

Paint layers: intent instead of tiles. The old terrain tab stamped individual
tiles, which is the wrong level -- which tile is right on a cliff edge depends
on the surroundings, and placing that by hand means fighting the tile grammar
instead of designing. Here the INTENT is painted in two layers beside the map,
and `synth_region` derives the tiles from them through OP2MappingLib (paint and
resolve, cliffs via draw_cliff). Only the layers and the editor glue around the
library live here. Without the library there are no paint layers: PaintLayers
raises RuntimeError with `maplib.fehlt_text()`.
"""
from __future__ import annotations

import sys
from pathlib import Path

import zlib
from collections import Counter, deque

import numpy as np

_MAPVIEW = Path(__file__).resolve().parents[2] / "mapview"
if str(_MAPVIEW) not in sys.path:
    sys.path.insert(0, str(_MAPVIEW))

import celltypes    # noqa: E402
from op2map import (CELL_TYPE_BITS, CELL_TYPE_MASK,  # noqa: E402
                    MAPPING_INDEX_MASK)

from . import maplib  # noqa: E402
from .grounds import grounds  # noqa: E402

# Pinselarten. `tief` senkt ab, die naechsten setzen das Biom, der Rest sind
# Sonderflaechen.
#
# Einen Hochland-Pinsel gibt es nicht mehr. Hochland aus einer gemalten Flaeche
# abzuleiten war der alte Weg, an dem die Klippen gescheitert sind (siehe
# `docs/klippen-stand.md`, 1.): Flaeche -> Hoehenfeld -> Zelltypband -> Kachel,
# und nach drei Ableitungen war nicht mehr bekannt, wo die Wand gemeint war.
# Hochland entsteht jetzt dort, wo eine gezeichnete Klippe es setzt. `tief`
# bleibt als Radierer -- es ist der Weg, eine gesetzte Klippe wieder loszuwerden.
#
# Brush kinds: `tief` lowers, the next ones set the biome, the rest are special
# areas. There is no highland brush any more -- deriving highland from a painted
# area was the old path the cliffs failed on; highland now appears where a drawn
# cliff puts it. `tief` stays as the eraser for placed cliffs.
B_DEEP = "tief"
B_EARTH = "mud"
B_ROCK = "roc"
B_SAND = "san"
B_VEGETATION = "veg"
B_SNOW = "sno"
B_VOLCANO = "vulkan"
B_CLIFF = "klippe"
B_LAVA = "lava"
B_BUILD = "bau"

FAMILIES_BRUSH = (B_EARTH, B_ROCK, B_SAND, B_VEGETATION, B_SNOW)
BRUSHES = (B_DEEP, B_EARTH, B_ROCK, B_SAND, B_VEGETATION, B_SNOW,
           B_VOLCANO, B_LAVA, B_BUILD)

# Wie oft der Umriss geglaettet wird. 0 = gar nicht.
# Gemessen: drei Runden aendern das Bild kaum, kosten aber Zellen, die der
# Nutzer bewusst gemalt hat (589 statt 593 rein). Die sichtbare Verbesserung
# kam von der breiteren Mischzone aussen, nicht von der Glaettung.
# How often the outline is smoothed; 0 = not at all. Measured: three passes
# barely change the picture but cost cells the user deliberately painted (589
# instead of 593 pure). The visible improvement came from the wider blend zone
# outside, not from the smoothing.
SMOOTH_ROUND = 1

# Wie weit ueber den Pinselrand hinaus neu gerechnet wird. Das Uebergangsband
# ist eine Zelle breit. Zwei ist das Minimum: der festgenagelte Aussenring
# des Bereichs muss AUSSERHALB des Strichs liegen, sonst nagelt er gemalte
# Zellen auf ihre alten Kacheln fest und der Pinsel wirkt gar nicht mehr.
# Vorher standen hier 6, damit auch ein Klippenband von drei Zellen komplett
# neu entsteht; sichtbar war das als Aenderung noch fuenf Kacheln neben dem
# Strich, obwohl dort gar nichts gemalt wurde.
# How far beyond the brush the tiles are recomputed. The transition band is one
# cell wide. Two is the minimum: the pinned outer ring of the region has to
# lie OUTSIDE the stroke, otherwise it pins painted cells to their old tiles
# and the brush stops having any effect. It
# used to be 6 so that a three-cell cliff band would be rebuilt completely;
# visibly that changed tiles five cells beside the stroke although nothing was
# painted there.
EDGE = 3

CLIFFS_REPLACEMENT = "mud"     # Klippenfamilie fuer Boeden ohne eigene Klippen
CLIFF_CELLS = (celltypes.NORTH_CLIFFS, celltypes.CLIFFS_HIGH_SIDE,
               celltypes.CLIFFS_LOW_SIDE)

# Wandhoehe "wie Karte": gemessen an den Klippen um die Linie, sonst auf der
# ganzen Karte, sonst WAND_ZELLEN. Die Bibliothek nimmt 3 bis 6 Zellen.
# Wall height "like the map": measured around the line, else on the whole map,
# else WAND_ZELLEN. The library takes 3 to 6 cells.
WALL_CELLS = 3.0
WALL_CELLS_MIN = 3.0
WALL_CELLS_MAX = 6.0
WALL_MESS_MIN = 12             # so viele Laeufe, bevor eine Messung zaehlt
WALL_RADIUS = 24              # Zellen um die Linie fuer die Messung vor Ort


def wall_height_measure(cell_types: np.ndarray) -> tuple[float, int]:
    """Mittlere Wandhoehe in Zellen -> (Mittel, Anzahl Laeufe).

    Gezaehlt werden senkrechte Laeufe von Hochseiten-Zellen (Zelltyp 9, 10),
    deren Nachbarspalten ebenfalls Klippe sind.
    Mean wall height in cells: vertical runs of high-side cells whose
    neighbouring columns are cliff as well.
    """
    zt = np.asarray(cell_types)
    hl = (zt == celltypes.CLIFFS_HIGH_SIDE) | (zt == celltypes.CLIFFS_LOW_SIDE)
    kl = hl | (zt == celltypes.NORTH_CLIFFS)
    h, w = zt.shape
    if h < 2 or w < 3:
        return 0.0, 0
    total = n = 0
    for x in range(1, w - 1):
        column = hl[:, x]
        if not column.any():
            continue
        d = np.diff(np.concatenate(([0], column.astype(np.int8), [0])))
        for y0, y1 in zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]):
            if (kl[y0:y1, x - 1].mean() > 0.8
                    and kl[y0:y1, x + 1].mean() > 0.8):
                total += y1 - y0
                n += 1
    return (total / n if n else 0.0), n


def wall_height_before_place(cell_types: np.ndarray, points) -> float:
    """Die Wandhoehe, an der sich eine neue Linie orientiert, in Zellen.

    Erst um die Linie herum -- wer an eine Klippe ansetzt, will deren Hoehe --,
    dann die ganze Karte, sonst `WAND_ZELLEN`.
    The wall height a new line follows: around the line, then the whole map.
    """
    zt = np.asarray(cell_types)
    h, w = zt.shape
    xs = [int(p[0]) for p in points]
    ys = [int(p[1]) for p in points]
    r = WALL_RADIUS
    near = zt[max(0, min(ys) - r):min(h, max(ys) + r + 1),
             max(0, min(xs) - r):min(w, max(xs) + r + 1)]
    for field_ in (near, zt):
        mean, n = wall_height_measure(field_)
        if n >= WALL_MESS_MIN:
            return float(np.clip(mean, WALL_CELLS_MIN, WALL_CELLS_MAX))
    return WALL_CELLS


def height_from_cell_types(ct: np.ndarray) -> np.ndarray:
    """Hochland/Tiefland aus den Zelltypen einer fertigen Karte zurueckgewinnen.

    Klippen trennen die Ebenen, ihre Zelltypen sagen, welche Seite oben liegt:
    jede klippenfreie Flaeche stimmt mit den Klippenzellen an ihrem Rand ab.
    Eine geladene Karte -- auch eine Originalkarte -- braucht ihre Hoehenebene,
    sonst weiss der Pinsel nicht, worauf er malt.

    Recover highland/lowland from the cell types of a finished map: every
    cliff-free area votes with the cliff cells on its rim.
    """
    h, w = ct.shape
    cliff = np.isin(ct, CLIFF_CELLS)
    H = np.zeros(ct.shape, dtype=np.int8)
    visited = np.zeros(ct.shape, dtype=bool)
    for sy in range(h):
        for sx in range(w):
            if cliff[sy, sx] or visited[sy, sx]:
                continue
            q = deque([(sx, sy)])
            visited[sy, sx] = True
            cell_list = []
            matches = Counter()
            while q:
                x, y = q.popleft()
                cell_list.append((x, y))
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = x + dx, y + dy
                    if not (0 <= nx < w and 0 <= ny < h):
                        continue
                    if cliff[ny, nx]:
                        matches[int(ct[ny, nx])] += 1
                    elif not visited[ny, nx]:
                        visited[ny, nx] = True
                        q.append((nx, ny))
            if matches[celltypes.CLIFFS_HIGH_SIDE] > matches[celltypes.CLIFFS_LOW_SIDE]:
                for x, y in cell_list:
                    H[y, x] = 1
    H[ct == celltypes.CLIFFS_HIGH_SIDE] = 1
    H[ct == celltypes.NORTH_CLIFFS] = 1
    return H


def majority_smooth(field_: np.ndarray, round_: int = 1, radius: int = 1) -> np.ndarray:
    """Jede Zelle bekommt den haeufigsten Wert ihrer Umgebung (Mehrheitsfilter).

    Every cell takes the most common value of its surroundings.
    """
    out = field_
    kinds = int(out.max()) + 1
    for _ in range(max(0, round_)):
        number = np.zeros((kinds,) + out.shape, dtype=np.int16)
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                v = np.roll(np.roll(out, dy, axis=0), dx, axis=1)
                for k in range(kinds):
                    number[k] += (v == k)
        out = np.argmax(number, axis=0).astype(np.int16)
    return out


class PaintLayers:
    """Hoehe und Biom fuer die geladene Karte."""

    def __init__(self, op2map, seed: int = 1):
        # Ohne OP2MappingLib keine Malebenen -- der Aufrufer zeigt die Meldung.
        # Without OP2MappingLib there are no paint layers; the caller shows why.
        if not maplib.is_available():
            raise RuntimeError(maplib.missing_text())
        self.map = op2map
        # Die Familien SIND die Boeden des Profils (gleiche Reihenfolge).
        # The families ARE the profile's grounds (same order).
        self.tm = grounds()
        self.rng = np.random.default_rng(seed)
        h, w = op2map.height, op2map.width
        self.height_ = np.zeros((h, w), dtype=np.int8)
        self.family_ = np.zeros((h, w), dtype=np.int16)
        self.lava = np.zeros((h, w), dtype=bool)
        self.construction = np.zeros((h, w), dtype=bool)
        self.volcano_list: list[tuple[int, int]] = []
        # Zellen des letzten Strichs -- sie bleiben reiner Boden.
        # Cells of the last stroke -- they stay pure ground.
        self.painted = np.zeros((h, w), dtype=bool)
        self.last_stroke = None      # Maske des zuletzt beendeten Strichs
        # Wo vor dem Strich Klippen standen (strich_beginnen) -- daran erkennt
        # klippen_schnitte_schliessen, ob der Strich eine Wand durchschnitten hat.
        # Where cliffs stood before the stroke, to tell a cut from painting beside a wall.
        self.stroke_was_cliff = None
        self.last_was_cliff = None
        self.last_cliff_replacement = None  # Familie, fuer die mud einsprang
        # Offene Enden gesetzter Klippen -- daran kann weitergezeichnet werden.
        # Sie werden ausdruecklich gefuehrt statt aus der Karte gesucht: ein
        # ueberlappter Block ist teilweise ueberschrieben und per Mustersuche
        # nicht mehr auffindbar. Ein gemerkter Punkt bleibt auffindbar.
        # Open ends of placed cliffs, kept explicitly rather than searched for
        # in the map: an overlapped block is partly overwritten and no longer
        # matches, while a remembered point stays findable.
        self.cliffs_ends: list[tuple[int, int]] = []
        # Familie -> malbarer Profil-Boden (-1 = keine Fuellkacheln, etwa Lava).
        # Family -> paintable profile ground (-1 = no fill tiles, e.g. lava).
        self._lib_ground = np.array([maplib.ground(f) for f in self.tm.families],
                                   dtype=np.int16)
        self._from_map()

    # ------------------------------------------------------------------
    def _from_map(self) -> None:
        """Ebenen aus der geladenen Karte zurueckgewinnen.

        Damit laesst sich auch eine Originalkarte uebermalen, nicht nur eine
        selbst erzeugte: Hochland steht in den Zelltypen, das Biom in der
        Kachelfamilie.

        Recover the layers from the loaded map, so an original map can be
        painted over too, not just a generated one: the highland is in the cell
        types, the biome in the tile family.
        """
        h, w = self.height_.shape
        tile_list = np.array([[self.map.tile_mapping_index(x, y) for x in range(w)]
                            for y in range(h)], dtype=np.int32)
        cell_list = np.array([[self.map.cell_type(x, y) for x in range(w)]
                           for y in range(h)], dtype=np.int32)
        self.height_ = height_from_cell_types(cell_list)
        fam = self.tm.family_of[tile_list]
        # Unbekannte Kacheln der haeufigsten Familie zuschlagen, sonst haette
        # der Pinsel dort keinen definierten Untergrund.
        # Assign unknown tiles to the most common family, otherwise the brush
        # would have no defined ground there.
        known = (fam >= 0) & (fam < len(self.tm.families))
        valid = fam[known]
        preset = int(np.bincount(valid).argmax()) if len(valid) else 0
        # Uebergangskacheln haben keine eigene Familie. Sie pauschal der
        # haeufigsten Familie der Karte zuzuschlagen war falsch: eine
        # Fels-Sand-Grenze besteht aus `santoroc`-Kacheln, und die wurden damit
        # allesamt zu Erde. Malte man daneben, tauchte genau dort ein
        # Erdstreifen auf, obwohl weit und breit keine Erde lag.
        #
        # Richtig ist die Mehrheit der Nachbarn: eine Uebergangskachel liegt
        # zwischen ihren beiden Boeden, also gehoert sie zu einem davon.
        #
        # Transition tiles have no family of their own. Assigning them wholesale
        # to the map's most common family was wrong: a rock-sand border consists
        # of `santoroc` tiles, and all of them thereby became dirt. Painting next
        # to it made a dirt strip appear exactly there although no dirt was
        # anywhere near.
        #
        # The majority of the neighbours is right: a transition tile lies between
        # its two grounds, so it belongs to one of them.
        fam = np.where(known, fam, -1)
        for _ in range(4):
            open_ = fam < 0
            if not open_.any():
                break
            counter = np.zeros((len(self.tm.families),) + fam.shape, dtype=np.int16)
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                v = np.roll(np.roll(fam, dy, axis=0), dx, axis=1)
                for k in range(len(self.tm.families)):
                    counter[k] += (v == k)
            best = np.argmax(counter, axis=0)
            has_neighbor = counter.max(axis=0) > 0
            fam = np.where(open_ & has_neighbor, best, fam)
        fam = np.where(fam < 0, preset, fam)
        # Den Boden der Bibliothek je Zelle uebernehmen, wo sie einen kennt.
        # Sonst rechnen Ebene und Bibliothek mit verschiedenen Boeden, und der
        # naechste Strich malt Zellen neu, die er gar nicht beruehrt.
        # Take the library's ground per cell where it knows one, otherwise
        # layer and library disagree and the next stroke repaints cells it
        # never touched. Ground index == family index.
        bm = maplib.blend_map(self.map, tile_list)
        lib = maplib.ground_field(bm, 0, 0, w - 1, h - 1)
        fam = np.where(lib >= 0, lib, fam)
        self.family_ = fam.astype(np.int16)

    # ------------------------------------------------------------------
    def stroke_begin(self) -> None:
        """Vor dem Strich festhalten, wo Klippen stehen.

        Am Ende kann so unterschieden werden, ob der Strich eine Wand
        durchschnitten hat oder nur daneben gemalt -- nur im ersten Fall
        werden die Enden neu geloest.
        Remember where cliffs stand, to tell a cut from painting next to a wall.
        """
        zt = self._raw_grid() & CELL_TYPE_MASK
        self.stroke_was_cliff = np.isin(zt, CLIFF_CELLS)

    def stroke_finish(self) -> tuple[int, int, int, int] | None:
        """Schutz aufheben und den Bereich des Strichs zurueckgeben.

        Waehrend des Strichs sind alle beruehrten Zellen geschuetzt, damit der
        Pinsel wirklich reinen Boden malt. Genau dieser Schutz verhindert aber
        auch eine Uebergangskachel auf der INNENSEITE der neuen Grenze --
        gemessen bekamen 76 von 76 geschuetzten Grenzzellen keinen Uebergang,
        waehrend aussen 56 % einen bekamen. Eine einseitig geblendete Grenze
        ist genau die harte Kante.

        Deshalb gibt der Strichabschluss seinen Bereich zurueck: der Aufrufer
        rechnet ihn ohne Schutz noch einmal, und dann darf der Rand nachgeben.
        Die Familie bleibt dabei unantastbar, es aendern sich nur die Kacheln.

        Release the protection and return the area of the stroke. While drawing,
        every touched cell is protected so the brush really paints pure ground.
        But that same protection also prevents a transition tile on the INSIDE
        of the new border -- measured, 76 of 76 protected border cells got no
        transition while 56 % of the outer ones did. A border blended on one
        side only is exactly the hard edge.

        So the stroke end returns its area: the caller recomputes it without
        protection, and then the rim may give way. The family stays inviolable
        there; only the tiles change.
        """
        if not self.painted.any():
            return None
        ys, xs = np.nonzero(self.painted)
        area = (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))
        self.last_stroke = self.painted.copy()
        self.last_was_cliff = self.stroke_was_cliff
        self.stroke_was_cliff = None
        self.painted[:, :] = False
        return area

    def cliff_draw(self, points, high_side: str, wall_height=None
                        ) -> list[tuple[int, int, int, int]]:
        """Eine gezeichnete Klippenlinie setzen -> [(x, y, Kachel, Zelltyp)].

        Anders als der Flaechenpinsel wird hier die KANTE angegeben, nicht das
        Hochland: eine Punktfolge und die Seite, auf der es hoch geht. Damit
        steht fest, was die Bloecke brauchen, und nichts muss aus einer
        gemalten Flaeche zurueckgerechnet werden -- daran war der Flaechenweg
        gescheitert.

        Die Hoehenebene wird anschliessend nachgezogen, damit Overlay und
        spaetere Striche wissen, wo jetzt Hochland liegt.

        Unlike the area brush this takes the EDGE, not the highland: a sequence
        of points and the side where the ground rises. The height layer is
        updated afterwards so the overlay and later strokes know where the
        highland now is.
        """
        change_list, mask, cell_list = self.cliff_compute(points, high_side,
                                                           wall_height)
        if not change_list:
            return []
        self._height_from_cliff(mask, cell_list)
        if not (len(points) > 2 and tuple(points[0]) == tuple(points[-1])):
            for p in (points[0], points[-1]):
                if tuple(p) not in self.cliffs_ends:
                    self.cliffs_ends.append((int(p[0]), int(p[1])))
        return change_list

    def cliff_compute(self, points, high_side: str, wall_height=None):
        """Die Klippe ausrechnen, OHNE etwas zu veraendern.

        -> (aenderungen, maske, zellen). Fuer die Live-Vorschau: sie ruft das
        bei jeder Mausbewegung, also darf hier weder Hoehe noch Enden noch der
        Zufallsstand weiterlaufen. Der Zufall kommt deshalb aus den Punkten
        selbst -- dieselbe Linie gibt dieselbe Wand, und was die Vorschau
        zeigt, ist genau das, was "Setzen" schreibt.

        `wandhoehe` in Zellen; None heisst "wie die Karte": gemessen an den
        Klippen um die Linie, sonst auf der ganzen Karte, sonst 3
        (`wandhoehe_vor_ort`). Was genommen wurde, steht danach in
        `letzte_wandhoehe`. Die Kacheln setzt OP2MappingLib (`draw_cliff`).

        Compute the cliff WITHOUT changing anything. The random state is seeded
        from the points, so the preview shows exactly what "Set" will write.
        `wandhoehe` None means: measured from the cliffs on the map.
        """
        empty_ = ([], None, None)
        self.last_cliff_replacement = None
        if len(points) < 2:
            return empty_
        h, w = self.height_.shape
        raw = self._raw_grid()
        grid = ((raw >> CELL_TYPE_BITS) & MAPPING_INDEX_MASK).astype(np.int32)
        if wall_height is None:
            wall_height = wall_height_before_place(raw & CELL_TYPE_MASK, points)
        self.last_wall_height = float(wall_height)
        x0, y0 = points[0]
        fi = int(self.family_[max(0, min(h - 1, y0)), max(0, min(w - 1, x0))])
        seed_ = zlib.crc32(repr(([tuple(map(int, p)) for p in points],
                                high_side)).encode())
        return self._cliff_lib(grid, points, high_side, wall_height, seed_, fi)

    def _cliff_lib(self, grid, points, high_side, wall_height, seed_, fi):
        """Die Klippe mit OP2MappingLib rechnen -> wie `klippe_berechnen`.

        Kann die Bibliothek es nicht (unbekannte Seite, keine Klippenkacheln
        im Profil), bleibt das Ergebnis leer und der Aufrufer meldet "keine
        Klippe gesetzt". Die Bibliothek nimmt die Klippenfamilie selbst vom
        Boden am ersten Punkt und springt auf Boeden ohne eigene Klippen mit
        mud ein; den Erdrand darum legt der Editor (`letzte_klippe_ersatz`).

        Compute the cliff with OP2MappingLib. If it cannot (unknown side, no
        cliff tiles), the result is empty. The library picks the cliff family
        from the ground at the first point and falls back to mud; the editor
        lays the mud rim around it.
        """
        empty_ = ([], None, None)
        side = maplib.SIDES.get(high_side)
        if side is None:
            return empty_
        p = maplib.profile_()
        g = int(self._lib_ground[fi]) if 0 <= fi < len(self._lib_ground) else -1
        own_list = p.cliff_ground(g if g >= 0 else p.find_ground(CLIFFS_REPLACEMENT))
        if own_list < 0:
            return empty_
        self.last_cliff_replacement = (self.tm.families[fi]
                                     if own_list == 0 and g >= 0 else None)
        bm = maplib.blend_map(self.map, grid)
        try:
            changes = bm.draw_cliff([(int(x), int(y)) for x, y in points], side,
                                    float(wall_height), seed_)
        except maplib.module().Op2MapLibError:
            changes = []                  # z.B. Punkte ausserhalb der Karte
        if not changes:
            return [], None, None
        mask = np.zeros(grid.shape, dtype=bool)
        cell_list = np.full(grid.shape, -1, dtype=np.int16)
        change_list = []
        for c in changes:
            mask[c.y, c.x] = True
            zt = c.cell_type if c.cell_type >= 0 else self._cell_type(c.new_mapping, c.x, c.y)
            cell_list[c.y, c.x] = zt
            change_list.append((c.x, c.y, c.new_mapping, int(zt)))
        return change_list, mask, cell_list

    def _cell_type(self, tile: int, x: int, y: int) -> int:
        """Ueblicher Zelltyp der Kachel, sonst der bisherige der Zelle."""
        zt = celltypes.default_cell_type(tile)
        return int(zt) if zt is not None else int(self.map.cell_type(x, y))

    def _synth_lib(self, x0: int, y0: int, x1: int, y1: int):
        """Den Bereich mit OP2MappingLib rechnen -> Aenderungen oder None.

        Gemalt werden die Zellen dieses Strichs (`gemalt`) und alle, deren
        Familie nicht mehr zum Boden der Bibliothek passt (Glaettung, Vulkan,
        Erdrand). Danach waehlt die Bibliothek die Kacheln im Bereich samt
        Uebergaengen. Klippen und andere feste Kacheln bleiben, ausser der
        Strich selbst hat sie uebermalt.

        Zellen, deren Boden die Bibliothek nicht malen kann (keine
        Fuellkacheln, etwa Lava), bleiben, wie sie sind.

        Compute the region with OP2MappingLib. Paints the stroke's cells and all
        cells whose family no longer matches the library's ground, then lets
        the library pick the tiles and transitions. Cliffs stay unless the
        stroke itself painted over them. Cells whose ground the library cannot
        paint (no fill tiles, e.g. lava) stay as they are.
        """
        grid = self._tile_grid()
        bm = maplib.blend_map(self.map, grid)
        lib = maplib.ground_field(bm, x0, y0, x1, y1)
        wanted = self._lib_ground[self.family_[y0:y1 + 1, x0:x1 + 1]]
        paint = self.painted[y0:y1 + 1, x0:x1 + 1] | ((lib >= 0) & (lib != wanted))
        paint &= wanted >= 0
        if not paint.any():
            return []
        for g in np.unique(wanted[paint]):
            ys, xs = np.nonzero(paint & (wanted == g))
            bm.paint(int(g), [(int(x) + x0, int(y) + y0) for y, x in zip(ys, xs)])
        seed_ = int(self.rng.integers(0, 2 ** 63))
        changes = bm.resolve(seed_, region=(x0, y0, x1 - x0 + 1, y1 - y0 + 1))
        return [(c.x, c.y, c.new_mapping,
                 c.cell_type if c.cell_type >= 0 else self._cell_type(c.new_mapping, c.x, c.y))
                for c in changes]

    def cliffs_cuts_close(self):
        """Wo der letzte Strich eine Klippe durchschnitten hat: Enden schliessen.

        -> (aenderungen, bereich) -- bereich ist das Rechteck, das danach noch
        einmal ohne Schutz gerechnet werden sollte, oder None. Ohne das bliebe
        die Wand am Pinselrand offen abgeschnitten; so laufen beide Seiten
        sauber aus -- Boden quer ueber eine Wand malen ergibt eine Auffahrt.
        Das Loesen uebernimmt OP2MappingLib (`close_cliff_cut`); eine aeltere
        Bibliothek ohne diese Funktion laesst den Schnitt offen.

        Where the last stroke cut through a cliff, let both ends finish
        cleanly (OP2MappingLib close_cliff_cut) -- painting ground across a
        wall makes a ramp. An older library without it leaves the cut open.
        """
        stroke, was = self.last_stroke, self.last_was_cliff
        self.last_was_cliff = None
        if stroke is None or was is None or not was.any():
            return [], None
        cliff = np.isin(self._raw_grid() & CELL_TYPE_MASK, CLIFF_CELLS)
        # Nur, was der Strich tatsaechlich von Klippe zu Boden gemacht hat --
        # ein Strich, der bloss NEBEN einer Wand malt, schneidet nichts.
        # Only what the stroke actually turned from cliff into ground.
        removed = stroke & was & ~cliff
        if not removed.any():
            return [], None
        bm = maplib.blend_map(self.map, self._tile_grid())
        if not hasattr(bm, "close_cliff_cut"):
            return [], None
        changes = bm.close_cliff_cut(removed.astype(np.uint8), int(self.rng.integers(0, 2 ** 63)))
        change_list = [(c.x, c.y, c.new_mapping,
                        c.cell_type if c.cell_type >= 0 else self._cell_type(c.new_mapping, c.x, c.y))
                       for c in changes]
        if not change_list:
            return [], None
        h, w = stroke.shape
        xs = [x for x, _y, _k, _z in change_list] + [int(v) for v in np.nonzero(stroke)[1]]
        ys = [y for _x, y, _k, _z in change_list] + [int(v) for v in np.nonzero(stroke)[0]]
        area = (max(0, min(xs) - 1), max(0, min(ys) - 1), min(w - 1, max(xs) + 1), min(h - 1, max(ys) + 1))
        return change_list, area

    def transitions_cleanup(self) -> list[tuple[int, int, int, int]]:
        """Alle Uebergangskacheln der Karte neu bestimmen -> Aenderungen.

        OP2MappingLibs Aufraeum-Durchgang (`resolve_all`).
        Recompute every transition tile: OP2MappingLib's clean-up pass.
        """
        bm = maplib.blend_map(self.map, self._tile_grid())
        changes = bm.resolve_all(int(self.rng.integers(0, 2 ** 63)))
        return [(c.x, c.y, c.new_mapping,
                 c.cell_type if c.cell_type >= 0 else self._cell_type(c.new_mapping, c.x, c.y))
                for c in changes]

    def _tile_grid(self):
        """Die Kachelindizes der Karte als Feld (eine frische Kopie)."""
        return ((self._raw_grid() >> CELL_TYPE_BITS)
                & MAPPING_INDEX_MASK).astype(np.int32)

    def _raw_grid(self):
        """Die rohen Kachelwerte (Zelltyp + Kachel) als Feld (h, w).

        Ueber eine gemerkte Indextabelle statt Zelle fuer Zelle: die
        Live-Vorschau braucht das bei jeder Mausbewegung (11 ms -> unter 1 ms
        auf 128x128).
        """
        h, w = self.height_.shape
        item_key = (w, h)
        if getattr(self, "_raw_index", (None,))[0] != item_key:
            ys, xs = np.mgrid[0:h, 0:w]
            idx = ((xs >> 5) * h + ys) * 32 + (xs & 0x1F)
            self._raw_index = (item_key, idx)
        return np.asarray(self.map.tiles, dtype=np.int64)[self._raw_index[1]]

    def cliffs_anchor(self, x: int, y: int, radius_: int = 5, except_=()):
        """Naechstes offenes Klippenende im Umkreis -> (x, y) oder None.

        Die selbst gezeichneten Enden stehen kachelgenau, die aus der Karte
        abgeleiteten sitzen auf einem Dreierraster und verfehlen den
        tatsaechlichen Endpunkt um bis zu zwei Kacheln. Deshalb gewinnen die
        gemerkten, sobald ueberhaupt einer in Reichweite ist -- **nicht** der
        naechstliegende von beiden.

        Genau das stand hier zwar als Absicht im Kommentar, war aber nicht so
        gebaut: die Listenreihenfolge half nichts, weil `min` nach Abstand
        sortiert. Gemessen an einer Wand mit Ende bei (26,16) rastete ein Klick
        auf (29,16) auf den abgeleiteten Ring (28,16) ein -- zwei Kacheln hinter
        dem Ende, und die Fortsetzung setzte am falschen Block an.

        The self-drawn ends are tile-exact while the map-derived ones sit on a
        three-cell grid and miss the real end by up to two tiles, so a remembered
        one wins as soon as any is in range -- NOT whichever is nearest. That was
        the stated intent here but not what was built: list order did not help,
        because `min` sorts by distance. Measured on a wall ending at (26,16), a
        click at (29,16) snapped to the derived ring (28,16) -- two tiles past the
        end, and the continuation attached to the wrong block.
        """
        path = {tuple(p) for p in except_}

        def next_(points):
            near = [(abs(ax - x) + abs(ay - y), ax, ay) for ax, ay in points
                   if (ax, ay) not in path
                   and abs(ax - x) <= radius_ and abs(ay - y) <= radius_]
            if not near:
                return None
            _d, ax, ay = min(near)
            return ax, ay

        # ZUERST `offene_enden` -- der Aufruf wirft die gemerkten Enden weg, an
        # denen keine Klippe mehr steht. Ohne ihn liest die Zeile darunter die
        # rohe Liste, und ein wegradiertes Ende rastet weiter ein.
        # `offene_enden` FIRST: that call discards remembered ends with no cliff
        # left at them. Without it the line below reads the raw list and an
        # erased end keeps snapping.
        derived = self.open_ends()
        return (next_(self.cliffs_ends)
                or next_(p for p in derived
                             if p not in self.cliffs_ends)
                or self.cliffs_wall_point(x, y))

    def cliffs_wall_point(self, x: int, y: int, radius_: int = 3):
        """Naechste Klippenzelle im Umkreis -> (x, y) oder None.

        Damit laesst sich auch MITTEN auf eine Wand zielen, nicht nur auf ihre
        Enden. Ein eigener Ring je Wandstueck kam nicht in Frage: gemessen waeren
        das auf `cm04` 1017 statt 51 Ringe, auf `cm02` 804 statt 34 -- Faktor 16
        bis 24, und die Karte verschwindet darunter. Stattdessen zeigt der Editor
        EINEN Ring unter dem Zeiger, und der kommt von hier.

        Gefragt werden die Zelltypen in einem kleinen Fenster, nicht das
        Kachelgitter: das ist billig genug fuer jede Mausbewegung.

        Nearest cliff cell within the radius, so one can aim at the MIDDLE of a
        wall, not only at its ends. A ring per wall segment was no option --
        measured, `cm04` would show 1017 rings instead of 51, `cm02` 804 instead
        of 34, and the map disappears beneath them. The editor shows ONE ring
        under the cursor instead, fed from here. Cell types in a small window are
        asked rather than the tile grid: cheap enough for every mouse move.
        """
        h, w = self.height_.shape
        near = []
        for py in range(max(0, y - radius_), min(h, y + radius_ + 1)):
            for px in range(max(0, x - radius_), min(w, x + radius_ + 1)):
                if self.map.cell_type(px, py) in CLIFF_CELLS:
                    near.append((abs(px - x) + abs(py - y), px, py))
        if not near:
            return None
        _d, px, py = min(near)
        return px, py

    def open_ends(self) -> list[tuple[int, int]]:
        """Enden aller Klippen der KARTE, nicht nur der selbst gezeichneten.

        Aus der Karte abgeleitet statt gemerkt, und das aus zwei Gruenden:
        Klippen einer geladenen oder erzeugten Karte bekommen so ebenfalls
        Ankerpunkte, und ein Rueckgaengig laesst die Ringe von selbst
        verschwinden -- eine gemerkte Liste wuesste davon nichts.

        Ein Ende ist eine Klippenzelle, deren Klippenumgebung in nur EINE
        Richtung weitergeht. Ein Stueck mittendrin hat zwei, eine Ecke auch.

        Ends of ALL the map's cliffs, derived from the map rather than
        remembered: cliffs of a loaded or generated map get anchors too, and an
        undo makes the rings disappear by itself. An end is a cliff cell whose
        cliff surroundings continue in only ONE direction.
        """
        # Fingerabdruck der Karte. Die Stichprobe allein reicht nicht: eine
        # frisch gezeichnete Klippe traf keine der abgetasteten Kacheln, und
        # der Zwischenspeicher gab die Liste von davor zurueck -- das Einrasten
        # fand das neue Ende dann nicht.
        #
        # Deshalb dicht abtasten. Bei Schrittweite 97 trifft ein oertlicher
        # Strich von rund 60 Kacheln die Stichprobe nur mit etwa jeder zweiten
        # Kachel gar nicht -- dann bleibt der Zwischenspeicher stehen und mit
        # ihm die toten Anker. Schrittweite 17 kostet ein paar hundert
        # Additionen und ist immer noch ein Vielfaches billiger als der
        # Zelltyp-Durchlauf darunter.
        #
        # Map fingerprint. The sample alone is not enough, and it has to be
        # dense: at stride 97 a local stroke of some 60 tiles misses the sample
        # about half the time, leaving the cache -- and the dead anchors with it
        # -- in place. Stride 17 costs a few hundred additions and is still far
        # cheaper than the cell-type sweep below.
        state = (int(self.map.width), int(self.map.height),
                 len(self.cliffs_ends),
                 sum(int(self.map.tiles[i])
                     for i in range(0, len(self.map.tiles), 17)))
        if getattr(self, "_ends_state", None) == state:
            return self._ends
        h, w = self.height_.shape
        zt = np.array([[self.map.cell_type(x, y) for x in range(w)]
                       for y in range(h)], dtype=np.int32)
        cliff = np.isin(zt, CLIFF_CELLS)
        ends: list[tuple[int, int]] = []
        if cliff.any():
            # Grob rastern: je 3x3-Feld eine Marke, sonst meldet jede
            # ausgefranste Kante ein Ende.
            # Coarse 3x3 grid, otherwise every frayed edge reports an end.
            gh, gw = (h + 2) // 3, (w + 2) // 3
            coarse = np.zeros((gh, gw), dtype=bool)
            for gy in range(gh):
                for gx in range(gw):
                    coarse[gy, gx] = cliff[gy * 3:gy * 3 + 3,
                                          gx * 3:gx * 3 + 3].any()
            for gy, gx in np.argwhere(coarse):
                n = sum(1 for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0))
                        if 0 <= gy + dy < gh and 0 <= gx + dx < gw
                        and coarse[gy + dy, gx + dx])
                if n == 1:
                    ends.append((int(gx) * 3 + 1, int(gy) * 3 + 1))
        # Ein gemerktes Ende, an dem keine Klippe mehr steht, wird WEGGEWORFEN --
        # nicht nur nicht angezeigt. Es blieb bisher in der Liste liegen und
        # rastete weiter ein, obwohl dort nichts mehr war: `offene_enden` prueft
        # auf eine Klippe im Umfeld, `klippen_anker` griff aber direkt auf die
        # rohe Liste zu. Gemessen: Klippe gezeichnet, mit Tiefland wegradiert --
        # null Klippenzellen, null Ringe, und ein Klick daneben rastete trotzdem
        # auf das alte Ende ein. Seit gemerkte Enden Vorrang haben (7.4) gewann
        # dieser tote Punkt sogar gegen jeden echten in der Naehe.
        #
        # A remembered end with no cliff left at it is DISCARDED, not merely
        # hidden. It used to stay in the list and keep snapping although nothing
        # was there: `offene_enden` checked for a nearby cliff, but
        # `klippen_anker` read the raw list. Measured: draw a cliff, erase it
        # with lowland -- zero cliff cells, zero rings, and a click nearby still
        # snapped to the old end. Since remembered ends take priority (7.4) that
        # dead point even beat every live one nearby.
        def alive(ax, ay) -> bool:
            return bool(cliff[max(0, ay - 2):ay + 3, max(0, ax - 2):ax + 3].any())

        self.cliffs_ends = [(ax, ay) for ax, ay in self.cliffs_ends
                              if alive(ax, ay)]
        # Gemerkte Enden sind genau (der gezeichnete Punkt), die gerasterten
        # nur auf drei Zellen genau. Liegt ein gerastertes daneben, ist es
        # dasselbe Ende -- sonst standen an jedem Ende zwei Ringe.
        # A remembered end is exact; a grid end next to it is the same end.
        for ax, ay in self.cliffs_ends:
            ends = [(bx, by) for bx, by in ends
                     if max(abs(bx - ax), abs(by - ay)) > 3]
        ends.extend(self.cliffs_ends)
        # Der Fingerabdruck traegt die Laenge der Liste -- nach dem Aufraeumen
        # also neu bilden, sonst rechnet der naechste Aufruf alles noch einmal.
        # The fingerprint carries the list length, so rebuild it after pruning.
        state = (state[0], state[1], len(self.cliffs_ends), state[3])
        self._ends, self._ends_state = ends, state
        return ends

    def _height_from_cliff(self, mask, cell_list) -> None:
        """Hochland aus dem Zelltypfeld der gesetzten Bloecke uebernehmen."""
        high = (cell_list == celltypes.CLIFFS_HIGH_SIDE) & mask
        self.height_[high] = 1

    def male(self, brush: str, cell_list) -> tuple[int, int, int, int] | None:
        """Pinselstrich in die Ebenen eintragen, Rechteck zurueckgeben."""
        if not cell_list:
            return None
        h, w = self.height_.shape
        # Nur die Zellen melden, die sich WIRKLICH geaendert haben. Beim
        # Ziehen ueberlappen sich die Pinselabdruecke stark -- neu ist nur eine
        # schmale Sichel. Den ganzen Abdruck neu zu rechnen kostet ein
        # Vielfaches und ist der Unterschied zwischen live und ruckeln.
        # Report only the cells that ACTUALLY changed. While dragging the brush
        # footprints overlap heavily -- only a narrow crescent is new.
        # Recomputing the whole footprint costs a multiple and is the
        # difference between live and stuttering.
        xs: list[int] = []
        ys: list[int] = []

        def remembered(x, y):
            xs.append(x)
            ys.append(y)

        for x, y in cell_list:
            if not (0 <= x < w and 0 <= y < h):
                continue
            # Geschuetzt ist jede BERUEHRTE Zelle, nicht nur die veraenderte.
            # Sonst bleibt eine Zelle ungeschuetzt, deren Ebene schon stimmte,
            # deren Kachel aber noch eine Mischkachel war -- und genau die
            # bekommt dann wieder den falschen Boden. Der neu zu rechnende
            # Bereich richtet sich weiterhin nur nach den Aenderungen, sonst
            # waere das Live-Malen wieder langsam.
            # Protected is every TOUCHED cell, not only the changed one.
            # Otherwise a cell whose layer was already right but whose tile was
            # still a blend tile stays unprotected -- and that is exactly the
            # one that gets the wrong ground again. The region to recompute
            # still follows the changes only, otherwise live painting would be
            # slow again.
            if brush in FAMILIES_BRUSH or brush in (B_DEEP, B_BUILD):
                self.painted[y, x] = True
            if brush == B_DEEP:
                if self.height_[y, x]:
                    self.height_[y, x] = 0
                    remembered(x, y)
            elif brush in FAMILIES_BRUSH:
                if brush in self.tm.families:
                    new_fam = self.tm.families.index(brush)
                    if self.family_[y, x] != new_fam:
                        self.family_[y, x] = new_fam
                        remembered(x, y)
            elif brush == B_LAVA:
                if not self.lava[y, x]:
                    self.lava[y, x] = True
                    remembered(x, y)
            elif brush == B_BUILD:
                # Baugelaende: eben, ohne Klippen -- darauf soll gebaut werden.
                # Building ground: flat, no cliffs -- you build on it.
                if not self.construction[y, x] or self.height_[y, x]:
                    self.construction[y, x] = True
                    self.height_[y, x] = 0
                    remembered(x, y)
        if brush == B_VOLCANO:
            mx, my = int(np.mean(xs)), int(np.mean(ys))
            self.volcano_list.append((mx, my))
            rock = self.tm.families.index("roc") if "roc" in self.tm.families else 0
            ys_, xs_ = np.ogrid[:h, :w]
            surroundings = ((xs_ - mx) ** 2 + (ys_ - my) ** 2) <= 12 * 12
            self.family_[surroundings] = rock
            self.height_[surroundings] = 0
            return (max(0, mx - 14), max(0, my - 14),
                    min(w - 1, mx + 14), min(h - 1, my + 14))
        if not xs:
            return None
        rect_ = (max(0, min(xs)), max(0, min(ys)),
                    min(w - 1, max(xs)), min(h - 1, max(ys)))
        if brush in FAMILIES_BRUSH or brush == B_DEEP:
            self._outline_smooth(brush, rect_)
        return rect_

    def _outline_smooth(self, brush: str, rect_) -> None:
        """Zacken und Kerben aus dem gemalten Umriss nehmen.

        Der Pinsel rastert einen Kreis Zelle fuer Zelle; an der Kante bleiben
        einzelne Vorspruenge und Kerben stehen, die man deutlich sieht. Ein
        Mehrheitsentscheid ueber das 3x3-Umfeld raeumt beides weg.

        Ein Zacken IST eine gemalte Zelle -- die Glaettung muss sie also
        entfernen duerfen. Nur der Kern des Strichs bleibt unantastbar, damit
        ein kleiner Pinsel nicht ganz wegerodiert.

        Take spikes and notches out of the painted outline. The brush
        rasterises a circle cell by cell, leaving visible protrusions and
        notches along the edge; a majority vote over the 3x3 neighbourhood
        removes both. A spike IS a painted cell, so the smoothing has to be
        allowed to remove it -- only the core of the stroke stays untouchable
        so a small brush is not eroded away entirely.
        """
        if int(self.painted.sum()) < 9:
            return                      # zu klein zum Glaetten
        for _ in range(SMOOTH_ROUND):
            self._one_smoothing(brush, rect_)

    def _one_smoothing(self, brush: str, rect_) -> None:
        h, w = self.height_.shape
        x0 = max(1, rect_[0] - 2)
        y0 = max(1, rect_[1] - 2)
        x1 = min(w - 2, rect_[2] + 2)
        y1 = min(h - 2, rect_[3] + 2)
        if x1 - x0 < 2 or y1 - y0 < 2:
            return
        field_ = self.height_ if brush == B_DEEP else self.family_
        value_ = 0 if brush == B_DEEP else self.tm.families.index(brush)

        output = field_[y0 - 1:y1 + 2, x0 - 1:x1 + 2]
        inner = (output == value_)
        neighbors = np.zeros(inner.shape, dtype=np.int16)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                neighbors += np.roll(np.roll(inner, dy, axis=0), dx, axis=1)
        majority = neighbors[1:-1, 1:-1] >= 5

        # Kern des Strichs: Zellen, deren vier Nachbarn ebenfalls gemalt sind.
        # Core of the stroke: cells whose four neighbours are painted too.
        gem = self.painted[y0 - 1:y1 + 2, x0 - 1:x1 + 2]
        core = gem[1:-1, 1:-1].copy()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            core &= np.roll(np.roll(gem, dy, axis=0), dx, axis=1)[1:-1, 1:-1]

        target_ = field_[y0:y1 + 1, x0:x1 + 1]
        painted_here = self.painted[y0:y1 + 1, x0:x1 + 1]
        # Zacken wegnehmen: gemalt, aber ohne Mehrheit und nicht im Kern.
        # Remove spikes: painted, but without a majority and not in the core.
        most_common = self._most_common_env(field_, x0, y0, x1, y1, value_)
        path = painted_here & ~majority & ~core
        target_[path] = most_common[path]
        painted_here[path] = False
        # Kerben fuellen: nicht gemalt, aber ringsum Mehrheit.
        # Fill notches: not painted, but a majority all around.
        extra = ~painted_here & majority
        target_[extra] = value_
        painted_here[extra] = True

    @staticmethod
    def _most_common_env(field_, x0, y0, x1, y1, except_):
        """Haeufigster Nachbarwert je Zelle, ohne den eigenen."""
        output = field_[y0 - 1:y1 + 2, x0 - 1:x1 + 2]
        values_ = np.unique(output)
        values_ = values_[values_ != except_]
        if not len(values_):
            return np.full((y1 - y0 + 1, x1 - x0 + 1), except_, dtype=field_.dtype)
        best = np.zeros((y1 - y0 + 1, x1 - x0 + 1), dtype=np.int16)
        best_count = np.zeros(best.shape, dtype=np.int16)
        for v in values_:
            actual = (output == v)
            number = np.zeros(actual.shape, dtype=np.int16)
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    number += np.roll(np.roll(actual, dy, axis=0), dx, axis=1)
            z = number[1:-1, 1:-1]
            better = z > best_count
            best[better] = v
            best_count[better] = z[better]
        return best.astype(field_.dtype)

    # ------------------------------------------------------------------
    def synth_region(self, rect_) -> list[tuple[int, int, int, int]]:
        """Kacheln im bemalten Bereich neu ableiten -> [(x, y, kachel, zelltyp)].

        Erst wird der Umriss der Familienebene geglaettet, dann malt
        OP2MappingLib die Boeden und waehlt Kacheln und Uebergaenge
        (`_synth_lib`). Was ausserhalb des Bereichs liegt, bleibt; die
        Bibliothek faedelt das Neue an den Nachbarn ein.

        The family layer's outline is smoothed first, then OP2MappingLib paints
        the grounds and picks tiles and transitions (`_synth_lib`). Everything
        outside the region stays; the library threads the new tiles into their
        neighbours.
        """
        h, w = self.height_.shape
        x0 = max(0, rect_[0] - EDGE)
        y0 = max(0, rect_[1] - EDGE)
        x1 = min(w - 1, rect_[2] + EDGE)
        y1 = min(h - 1, rect_[3] + EDGE)
        bh, bw = y1 - y0 + 1, x1 - x0 + 1
        if bh < 3 or bw < 3:
            return []

        # Erst glaetten, dann Kacheln waehlen -- genau die Reihenfolge, die der
        # Generator benutzt. Ohne das wird die Pinselform 1:1 uebernommen: ein
        # gemaltes Rechteck bleibt ein Rechteck mit rechten Winkeln, und seine
        # Kante hat nichts, woran ein Uebergangsband ansetzen koennte.
        #
        # Ein Mehrheitsfilter mit Radius 1 laesst grosse Flaechen stehen und
        # rundet nur Ecken und Einzelzacken ab -- die gemalte Absicht bleibt
        # also erhalten, sie bekommt nur einen natuerlichen Umriss.
        #
        # Smooth first, then choose tiles -- exactly the order the generator
        # uses. Without it the brush shape is taken over one to one: a painted
        # rectangle stays a rectangle with right angles, and its edge has nothing
        # for a transition band to attach to. A majority filter of radius 1
        # leaves large areas untouched and only rounds corners and single jags,
        # so the painted intent survives and merely gets a natural outline.
        if SMOOTH_ROUND > 0:
            smoothed = majority_smooth(
                self.family_[y0:y1 + 1, x0:x1 + 1].astype(np.int16),
                SMOOTH_ROUND, radius=1)
            self.family_[y0:y1 + 1, x0:x1 + 1] = smoothed
        return self._synth_lib(x0, y0, x1, y1)

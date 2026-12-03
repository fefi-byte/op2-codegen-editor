"""Detail-Pakete: fertige Bausaetze aus Detailkacheln (Wrackteile, Steine,
Krater, Risse, Schutt) mit fester Anordnung.

Ein Paket speichert nur die Details, nicht den Boden darunter -- gesetzt wird
es auf vorhandenen Boden derselben Art (Erde, Fels oder Sand). Drehen und
Spiegeln geht nicht: die Kacheln haben Licht und Schatten von einer festen
Seite.

Quellen:
- `pakete.json`: aus den Originalkarten ausgeschnittene Gruppen (Absturz-
  stellen, Steinfelder, Kraterfelder ...), erzeugt mit
  `python packages.py <Spielordner>`.
- `pakete_eigene.json` neben der config.ini: selbst gebaute Pakete aus dem
  Editor ("Bereich als Paket speichern").

Detail packages: ready-made assemblies of detail tiles with a fixed layout.
A package stores only the details, never the ground; it is placed on
existing ground of the same kind. No rotation or mirroring -- the tiles are
lit from one side.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

import tile_groups as kg

PATH = Path(__file__).with_name("pakete.json")

WRACK, STONE, CRATER, CRACK, RUIN = "wrack", "stein", "krater", "riss", "ruine"
KINDS = (WRACK, STONE, CRATER, CRACK, RUIN)
GROUNDS = ("mud", "roc", "san")


@dataclass
class Package:
    name: str
    kind_name: str
    ground: str
    width_: int
    height_: int
    parts: list = field(default_factory=list)      # [(dx, dy, kachel)]
    source_name: str = ""
    own_: bool = False

    def as_dict(self) -> dict:
        return {"name": self.name, "art": self.kind_name, "boden": self.ground,
                "breite": self.width_, "hoehe": self.height_,
                "teile": [list(t) for t in self.parts], "quelle": self.source_name}

    @classmethod
    def from_dict(cls, d: dict, own_: bool = False) -> "Paket":
        return cls(str(d["name"]), str(d.get("art", STONE)), str(d.get("boden", "mud")),
                   int(d["breite"]), int(d["hoehe"]),
                   [tuple(int(v) for v in t) for t in d.get("teile", [])],
                   str(d.get("quelle", "")), own_)

    def raster(self) -> np.ndarray:
        """(hoehe, breite) mit Kachelnummern, -1 = Boden bleibt."""
        r = np.full((self.height_, self.width_), -1, dtype=np.int32)
        for dx, dy, k in self.parts:
            r[dy, dx] = k
        return r


# ---------------------------------------------------------------------------
# Welche Kachel ist ein Detail, und welcher Art? / which tile is a detail

_THEME: dict[int, str] | None = None


def _kind_from_name(name: str) -> str | None:
    rest = name.lower()
    for prefix in ("snow", "snw", "mud", "roc", "san"):
        if rest.startswith(prefix):
            rest = rest[len(prefix):]
            break
    else:
        return None
    if rest.startswith("wrk"):
        return WRACK
    if rest.startswith(("crk", "crac")):
        return CRACK
    if rest.startswith("crat"):
        return CRATER
    if rest.startswith(("rock", "roc", "rok")):
        return STONE
    if rest.startswith(("rub", "burn", "doz")):
        return RUIN
    return None


def themes() -> dict[int, str]:
    """Kachelnummer -> Art, fuer alle Detailkacheln."""
    global _THEME
    if _THEME is None:
        _THEME = {}
        for name, block in kg.all_items().items():
            kind_name = _kind_from_name(name)
            if kind_name is None or name.lower().startswith(("snow", "snw")):
                continue
            for k in np.asarray(block).ravel():
                _THEME.setdefault(int(k), kind_name)
    return _THEME


def is_detail(tile: int) -> bool:
    return int(tile) in themes()


def _main_kind(kinds: list[str]) -> str:
    from collections import Counter
    c = Counter(kinds)
    if c.get(WRACK, 0) >= max(2, len(kinds) // 4):
        return WRACK                  # Wrackteile praegen eine Stelle sofort
    return c.most_common(1)[0][0]


# ---------------------------------------------------------------------------
# Bibliothek / library

def _own_path() -> Path:
    try:
        import appconfig
        return appconfig.base_dir() / "pakete_eigene.json"
    except Exception:
        return Path(__file__).resolve().parent.parent / "pakete_eigene.json"


def load_data() -> list[Package]:
    """Eingebaute und eigene Pakete."""
    out = []
    for file_path, own_ in ((PATH, False), (_own_path(), True)):
        try:
            for d in json.loads(file_path.read_text("utf-8")):
                out.append(Package.from_dict(d, own_))
        except (OSError, ValueError, KeyError):
            pass
    return out


def own_save(package: Package) -> Path:
    file_path = _own_path()
    try:
        data_ = json.loads(file_path.read_text("utf-8"))
    except (OSError, ValueError):
        data_ = []
    data_ = [d for d in data_ if d.get("name") != package.name]
    data_.append(package.as_dict())
    file_path.write_text(json.dumps(data_, indent=1, ensure_ascii=False), "utf-8")
    return file_path


def own_delete(name: str) -> bool:
    file_path = _own_path()
    try:
        data_ = json.loads(file_path.read_text("utf-8"))
    except (OSError, ValueError):
        return False
    rest = [d for d in data_ if d.get("name") != name]
    if len(rest) == len(data_):
        return False
    file_path.write_text(json.dumps(rest, indent=1, ensure_ascii=False), "utf-8")
    return True


# ---------------------------------------------------------------------------
# Aus einem Kartenausschnitt / from a map area

def from_area(tile_list: np.ndarray, family_from, name: str = "",
                source_name: str = "") -> Package | None:
    """Detailkacheln eines Ausschnitts als Paket. `familie_von(kachel)` liefert
    den Boden ("mud"/"roc"/"san"/...) einer Kachel; der Boden des Pakets ist
    die Mehrheit der NICHT-Details im Ausschnitt.

    Detail tiles of a map area as a package; its ground is the majority of
    the non-detail tiles in the area."""
    from collections import Counter
    th = themes()
    ys, xs = np.nonzero(np.vectorize(lambda k: int(k) in th)(tile_list))
    if len(xs) == 0:
        return None
    x0, y0, x1, y1 = xs.min(), ys.min(), xs.max(), ys.max()
    rest = [family_from(int(k)) for k in tile_list.ravel() if int(k) not in th]
    ground = Counter(f for f in rest if f in GROUNDS).most_common(1)
    if not ground:
        # Nur Details im Ausschnitt: der Boden der Detailkacheln selbst
        ground = Counter(family_from(int(tile_list[y, x])) for y, x in zip(ys, xs)
                        if family_from(int(tile_list[y, x])) in GROUNDS).most_common(1)
    ground = ground[0][0] if ground else "mud"
    parts = [(int(x - x0), int(y - y0), int(tile_list[y, x])) for y, x in zip(ys, xs)]
    kind_name = _main_kind([th[k] for _, _, k in parts])
    return Package(name or kind_name, kind_name, ground, int(x1 - x0 + 1), int(y1 - y0 + 1), parts, source_name, True)


# ---------------------------------------------------------------------------
# Aus den Originalkarten / from the stock maps

def read_out(game_folder, tm, max_per_kind: int = 10) -> list[Package]:
    """Zusammenhaengende Detailgruppen der Originale als Pakete.

    `tm` ordnet Kacheln Boeden zu (`families`, `family_of`), im Editor die
    Boeden aus dem Profil von OP2MappingLib (`app.grounds`)."""
    from collections import Counter, defaultdict
    from scipy import ndimage as ndi
    from op2map import Op2Map
    th = themes()
    name_list = tm.families

    def family_from(k):
        f = int(tm.family_of[k]) if 0 <= k < len(tm.family_of) else -1
        return name_list[f] if 0 <= f < len(name_list) else ""

    seen = set()
    candidates = defaultdict(list)
    for file_path in sorted(Path(game_folder).rglob("*.map")):
        if "backups" in str(file_path).lower() or file_path.stem.lower().startswith("klippentest"):
            continue
        m = Op2Map(file_path.read_bytes())
        g = np.array([[m.tile_mapping_index(x, y) for x in range(m.width)]
                      for y in range(m.height)], dtype=np.int32)
        detail = np.isin(g, list(th))
        lab, n = ndi.label(ndi.binary_dilation(detail, iterations=2))
        for i in range(1, n + 1):
            part = (lab == i) & detail
            num = int(part.sum())
            if num < 4:
                continue
            ys, xs = np.nonzero(part)
            x0, y0, x1, y1 = xs.min(), ys.min(), xs.max(), ys.max()
            if x1 - x0 > 26 or y1 - y0 > 26 or x0 < 2 or y0 < 2 \
                    or x1 > m.width - 3 or y1 > m.height - 3:
                continue
            crop = g[y0:y1 + 1, x0:x1 + 1]
            mask = part[y0:y1 + 1, x0:x1 + 1]
            ground = Counter(family_from(int(k)) for k in crop[~mask].ravel())
            ground_name, ground_n = (ground.most_common(1) or [("", 0)])[0]
            if ground_name not in GROUNDS or ground_n < 0.8 * max(1, (~mask).sum()):
                continue                       # gemischter Boden: kein sauberes Paket
            parts = [(int(x - x0), int(y - y0), int(g[y, x])) for y, x in zip(ys, xs)]
            item_key = frozenset(parts)
            if item_key in seen:
                continue                       # Eden/Plymouth teilen Karten
            seen.add(item_key)
            if num < 10 and num / float((x1 - x0 + 1) * (y1 - y0 + 1)) < 0.05:
                continue                       # zu duenn: das ist Streugut, kein Bausatz
            groups = len({k for _, _, k in parts})
            kind_name = _main_kind([th[k] for _, _, k in parts])
            candidates[(ground_name, kind_name)].append(
                (num * min(groups, 6), Package(
                    "", kind_name, ground_name, int(x1 - x0 + 1), int(y1 - y0 + 1), parts,
                    f"{file_path.stem} ({x0},{y0})")))
    def similar(a: Package, b: Package) -> bool:
        """Fast dieselbe Gruppe, nur verschoben ausgeschnitten?"""
        ka = Counter(k for _, _, k in a.parts)
        kb = Counter(k for _, _, k in b.parts)
        common = sum((ka & kb).values())
        return common >= 0.7 * min(sum(ka.values()), sum(kb.values()))

    packages = []
    for (ground_name, kind_name), item_list in sorted(candidates.items()):
        item_list.sort(key=lambda t: -t[0])
        chosen: list[Package] = []
        for _, p in item_list:
            if any(similar(p, q) for q in chosen):
                continue
            chosen.append(p)
            if len(chosen) >= max_per_kind:
                break
        for no, p in enumerate(chosen, 1):
            p.name = f"{ground_name}-{kind_name}-{no:02d}"
            packages.append(p)
    return packages


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "editor"))
    # Boeden aus dem Profil von OP2MappingLib (wie im Editor).
    # Grounds from OP2MappingLib's profile, as in the editor.
    from app.grounds import grounds
    packages = read_out(sys.argv[1], grounds())
    PATH.write_text(json.dumps([p.as_dict() for p in packages], indent=1), "utf-8")
    from collections import Counter
    print(len(packages), "Pakete:", dict(Counter((p.ground, p.kind_name) for p in packages)))

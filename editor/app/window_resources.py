"""Ressourcen automatisch setzen (editor#51): Erz-Baken, Magmaschlote, Fumarolen.

Die Fundorte rechnet OP2MappingLib (oml#25): erreichbar von allen
Startpunkten, mit Platz fuer Mine, Magma Well bzw. Geothermie-Kraftwerk,
Bodenregel (Schlote nur Fels/Lavafels, Fumarolen nie Sand). Der Editor setzt
sie als ganz normale Objekte (Art "beacon") -- sichtbar, verschiebbar,
loeschbar, mit Rueckgaengig. Automatisch gesetzte tragen ``params["auto"]``;
nur diese ersetzt ein neues Wuerfeln, von Hand gesetzte bleiben stehen und
gelten beim Wuerfeln als belegt.

Automatically placed resources: OP2MappingLib computes the sites; the editor
places them as ordinary objects. Auto-placed ones carry ``params["auto"]``;
only those get replaced by a new roll, hand-placed ones stay and count as
occupied.
"""
from __future__ import annotations

import numpy as np

from .common import *
from . import maplib
from .placed_object import PlacedObject

# Art der Bibliothek -> (map_id, Anzeigename, Erzart). Library kind -> object.
_KINDS = {
    maplib.RESOURCE_COMMON: ("mapMiningBeacon", "Mining Beacon", 0),
    maplib.RESOURCE_RARE: ("mapMiningBeacon", "Mining Beacon", 1),
    maplib.RESOURCE_VENT: ("mapMagmaVent", "Magma Vent", None),
    maplib.RESOURCE_FUMAROLE: ("mapFumarole", "Fumarole", None),
}


def lib_settings(s: dict) -> dict:
    """Einstellungen des Editors ([ressourcen]) -> Schluessel der Bibliothek.

    Erz normal und Seltenerz zaehlt die Bibliothek gemeinsam (ore_count) mit
    einem Seltenerz-Anteil; Dichte und Reichhaltigkeit gelten fuer beide
    Erzarten. Magmaschlote und Fumarolen haben im Spiel keinen Ertrag, also
    nur Haeufigkeit und Dichte.

    Editor settings -> library keys. Both ores share density and richness;
    vents and fumaroles have no yield in the game."""
    common = max(0, int(s.get("erz_anzahl", 0)))
    rare = max(0, int(s.get("selten_anzahl", 0)))
    ore = common + rare
    fair = 1 if s.get("fair", 1) else 0
    return {
        "ore_count": ore,
        "rare_share": rare / ore if ore else 0.0,
        "vents_count": max(0, int(s.get("schlote_anzahl", 0))),
        "fumaroles_count": max(0, int(s.get("fumarolen_anzahl", 0))),
        "ore_cluster": int(s.get("erz_dichte", 30)) / 100.0,
        "vents_cluster": int(s.get("schlote_dichte", 20)) / 100.0,
        "fumaroles_cluster": int(s.get("fumarolen_dichte", 20)) / 100.0,
        "ore_richness": int(s.get("erz_reich", 50)) / 100.0,
        "fair": fair,
        # Ohne Erz einer Art auch keine fairen Fundorte dieser Art.
        # No fair sites of a kind that is switched off.
        "fair_common": 2 if common else 0,
        "fair_rare": 1 if rare else 0,
    }


class _ResourcesMixin:
    """Ressourcen setzen, ersetzen und neu wuerfeln. Place and reroll resources."""

    def resource_settings(self) -> dict:
        """Einstellungen: aus dem Projekt, sonst aus der config.ini.
        Settings: from the project, else from config.ini."""
        own = getattr(self, "resource_settings_project", None)
        if own:
            merged = dict(appconfig.RESOURCE_DEFAULTS)
            merged.update(own)
            return merged
        return appconfig.resource_settings()

    def set_resource_settings(self, values: dict) -> None:
        """Einstellungen merken (config.ini und Projekt). Keep the settings."""
        self.resource_settings_project = dict(values)
        appconfig.set_resource_settings(values)

    def auto_resources(self) -> list:
        """Automatisch gesetzte Ressourcen-Objekte. Auto-placed resource objects."""
        return [o for o in self.objects if o.kind == "beacon" and (o.params or {}).get("auto")]

    def _resource_blocked(self, extra_cells=()) -> np.ndarray:
        """Zellen ohne Bauplatz: Lavafelder, um Vulkane, von Hand gesetzte
        Objekte (mit einer Zelle Rand). Cells without room."""
        w, h = self.map.width, self.map.height
        blk = np.zeros((h, w), dtype=bool)
        for x, y in list(getattr(self, "lava_fields", [])) + list(extra_cells):
            if 0 <= x < w and 0 <= y < h:
                blk[y, x] = True
        for vx, vy in getattr(self, "volcano_points", []):
            blk[max(0, vy - 2):vy + 3, max(0, vx - 2):vx + 3] = True
        for o in self.objects:
            if o.kind == "beacon" and (o.params or {}).get("auto"):
                continue
            fw, fh = o.footprint
            x0, y0 = o.tile_x - fw // 2 - 1, o.tile_y - fh // 2 - 1
            blk[max(0, y0):max(0, y0 + fh + 2), max(0, x0):max(0, x0 + fw + 2)] = True
        return blk

    def resources_compute(self, seed: int, settings: dict | None = None, extra_cells=()):
        """Fundorte rechnen und als neue Objekte liefern (noch nicht gesetzt).
        Compute the sites; returns (objects, stats) without placing them."""
        s = settings or self.resource_settings()
        sites, stats = maplib.place_resources(
            self.map, getattr(self, "spawn_points", []), self._resource_blocked(extra_cells),
            seed, lib_settings(s))
        by_difficulty = bool(s.get("nach_schwierigkeit", 0))
        objs = []
        for site in sites:
            mid, disp, ore = _KINDS[site.kind]
            params = {"auto": True}
            if ore is not None:
                params["ore_type"] = ore
                params["yield_bars"] = int(site.yield_)
                if by_difficulty:
                    params["yield_by_difficulty"] = True
            objs.append(PlacedObject("beacon", int(site.x), int(site.y), mid, (1, 1), disp, 0,
                                     params, self._new_object_uid()))
        return objs, stats

    def resources_swap(self, remove: list, add: list) -> None:
        """Objekte ohne Rueckgaengig-Eintrag tauschen. Swap objects silently."""
        for o in remove:
            self._delete_object_silent(o)
        for o in add:
            self._restore_object_silent(o)
        self._refresh_overview()

    def resources_reroll(self, seed: int | None = None) -> dict | None:
        """Menue "Ressourcen neu wuerfeln": automatisch gesetzte Ressourcen der
        aktuellen Karte ersetzen (neuer Zufall, Einstellungen wie im Panel
        Neue Karte), ein Rueckgaengig-Schritt. Von Hand gesetzte bleiben.

        Menu "Reroll resources": replace the auto-placed resources of the
        current map, one undo step. Hand-placed ones stay."""
        if self.map is None:
            return None
        if not maplib.resources_available():
            QMessageBox.warning(self, tr("ressourcen.titel"), maplib.missing_text())
            return None
        if seed is None:
            seed = int(np.random.default_rng().integers(1, 2 ** 31))
        old = self.auto_resources()
        try:
            new, stats = self.resources_compute(seed)
        except Exception as e:                     # noqa: BLE001
            QMessageBox.warning(self, tr("ressourcen.titel"), f"{type(e).__name__}: {e}")
            return None
        self.resources_swap(old, new)
        self._push_undo("ressourcen", {"weg": old, "neu": new})
        self.statusBar().showMessage(self.resources_text(stats))
        return stats

    def resources_text(self, stats: dict) -> str:
        """Kurzer Bericht: gesetzt je Art, fehlende. Short report."""
        text = tr("ressourcen.status",
                  erz=int(stats.get("placed_common", 0)), selten=int(stats.get("placed_rare", 0)),
                  schlote=int(stats.get("placed_vents", 0)),
                  fumarolen=int(stats.get("placed_fumaroles", 0)))
        missing = int(stats.get("missing", 0))
        if missing > 0:
            text += " · " + tr("ressourcen.status_fehlen", n=missing)
        if not stats.get("spawns_connected", 1):
            text += " · " + tr("ressourcen.status_getrennt")
        return text

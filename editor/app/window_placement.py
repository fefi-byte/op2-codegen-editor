from __future__ import annotations

from .common import *
from .mapview import MapView
from .placed_object import PlacedObject
from .dialogs.object_edit import ObjectEditDialog
from . import resource_marks


class _PlacementMixin:
    # --- Undo/Redo fuer Platzieren & Loeschen ---
    # --- Undo/redo for placing & removing ---
    def _init_undo(self):
        self._undo_stack: list[tuple[str, PlacedObject]] = []
        self._redo_stack: list[tuple[str, PlacedObject]] = []

    def _push_undo(self, op: str, obj: PlacedObject):
        if not hasattr(self, "_undo_stack"):
            self._init_undo()
        self._undo_stack.append((op, obj))
        if len(self._undo_stack) > 200:
            self._undo_stack.pop(0)
        self._redo_stack.clear()
        self._history_refresh()

    def _clear_undo(self):
        if hasattr(self, "_undo_stack"):
            self._undo_stack.clear()
            self._redo_stack.clear()
            self._history_refresh()

    def undo(self):
        if not self._undo_stack:
            self.statusBar().showMessage(tr("window.status_nothing_to_undo"))
            return
        op, obj = self._undo_stack.pop()
        self._apply_inverse(op, obj)
        self._redo_stack.append((op, obj))
        self.cliffs_anchor_refresh()
        self._history_refresh()

    def redo(self):
        if not self._redo_stack:
            self.statusBar().showMessage(tr("window.status_nothing_to_redo"))
            return
        op, obj = self._redo_stack.pop()
        self._apply_forward(op, obj)
        self._undo_stack.append((op, obj))
        self._history_refresh()

    def _apply_inverse(self, op: str, obj):
        if op == "terrain":
            self._apply_terrain_changes(obj, forward=False)
            self.statusBar().showMessage(tr("terrain.status_undo", n=len(obj.changes)))
            return
        if op == "bereich":
            self._area_apply(obj, back=True)
            self._refresh_overview()
            return
        if op == "ressourcen":
            self.resources_swap(obj["neu"], obj["weg"])
            return
        if op == "place":
            self._delete_object_silent(obj)
            self.statusBar().showMessage(tr("window.status_undo_place", display=obj.display))
        else:  # "remove" rueckgaengig -> Objekt wiederherstellen
            self._restore_object_silent(obj)
            self.statusBar().showMessage(tr("window.status_undo_remove", display=obj.display))
        self._refresh_overview()

    def _apply_forward(self, op: str, obj):
        if op == "terrain":
            self._apply_terrain_changes(obj, forward=True)
            self.statusBar().showMessage(tr("terrain.status_redo", n=len(obj.changes)))
            return
        if op == "bereich":
            self._area_apply(obj, back=False)
        elif op == "ressourcen":
            self.resources_swap(obj["weg"], obj["neu"])
            return
        elif op == "place":
            self._restore_object_silent(obj)
        else:
            self._delete_object_silent(obj)
        self._refresh_overview()

    def _delete_object_silent(self, obj: PlacedObject):
        if obj in self.objects:
            for item in obj.items:
                self.scene.removeItem(item)
            self.objects.remove(obj)
            if self._selection and self._selection[0] == "object":
                self._selection = None

    def _restore_object_silent(self, obj: PlacedObject):
        if obj not in self.objects:
            self._draw(obj)
            self.objects.append(obj)

    def _direction_rotate(self, step: int = 1):
        """R / Umschalt+R: Blickrichtung des naechsten Fahrzeugs drehen.
        R / Shift+R: turn the facing of the next vehicle."""
        if self.direction_row.isHidden():
            return
        c = self.direction_combo
        c.setCurrentIndex((c.currentIndex() + step) % c.count())

    def _direction_changed(self, *_):
        tile = getattr(self, "_hover_tile", None)
        if self._placement_active and tile is not None:
            self._draw_placement_preview(*tile)

    def _clear_placement_preview(self):
        for item in self._placement_preview_items:
            self.scene.removeItem(item)
        self._placement_preview_items = []

    def _draw_placement_preview(self, tx, ty):
        self._clear_placement_preview()
        if not self._placement_active:
            return
        sel = self._selected()
        if not sel:
            return
        kind, display, _map_id, footprint = sel
        if self.map is None or not (0 <= tx < self.map.width and 0 <= ty < self.map.height):
            return
        color = WALL_COLOR
        if kind == "beacon":
            color = BEACON_COLOR
        elif kind in ("structure", "vehicle"):
            color = PLAYER_COLORS[self.player_spin.value() % len(PLAYER_COLORS)]
        footprint_w, footprint_h = footprint
        x0 = (tx - footprint_w // 2) * SCENE_TILE
        y0 = (ty - footprint_h // 2) * SCENE_TILE
        rect = QGraphicsRectItem(
            x0, y0, footprint_w * SCENE_TILE, footprint_h * SCENE_TILE)
        rect.setPen(QPen(color, 2, Qt.DashLine))
        rect.setBrush(QBrush(QColor(color.red(), color.green(), color.blue(), 55)))
        rect.setZValue(1050)
        self.scene.addItem(rect)
        if kind in ("structure", "vehicle"):
            weapon = self.weapon_combo.currentData() if self.weapon_row.isVisible() else None
            direction = self.direction_combo.currentData() if kind == "vehicle" else None
            ghost = self._sprite_item(_map_id, self.player_spin.value(), tx, ty, alpha=0.75,
                                      weapon=weapon, fw=footprint_w, fh=footprint_h,
                                      direction=direction)
            if ghost is not None:
                ghost.setZValue(1049)
                rect.setBrush(Qt.NoBrush)
                self._placement_preview_items.append(ghost)
            if kind == "structure":
                place = self._level_item(_map_id, tx, ty, footprint_w, footprint_h, alpha=0.8)
                if place is not None:
                    place.setZValue(1048)
                    self._placement_preview_items.append(place)
        label = QGraphicsSimpleTextItem(display.split()[0][:10])
        label.setBrush(QBrush(Qt.white))
        label.setPos(x0 + 2, y0 + 1)
        # Vorschau-Beschriftung immer lesbar: feste Bildschirmgroesse,
        # unabhaengig vom Zoom (der Rahmen zeigt die echte Groesse).
        # Preview label always readable: constant screen size, independent of
        # zoom (the frame shows the real footprint).
        label.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
        label.setZValue(1051)
        self.scene.addItem(label)
        # Anhaengen, nicht ersetzen: Geisterbild und Planierflaeche stehen
        # schon in der Liste. Vorher fielen sie hier heraus, wurden beim
        # naechsten Mausschritt nicht entfernt und blieben als Spur aus
        # halbtransparenten Gebaeuden auf der Karte stehen (editor#33).
        # Append, do not replace: the ghost sprite and the bulldozed ground are
        # already in the list. Before they were dropped here, never removed on
        # the next mouse move and left a trail of buildings (editor#33).
        self._placement_preview_items += [rect, label]

    def _on_tile_hover(self, tx, ty):
        self._hover_tile = (tx, ty)
        self.coord_label.setText(f"Tile: {tx}, {ty}")
        if self._terrain_active:
            self._update_terrain_preview(tx, ty)
            return
        if self._action_pick is not None and self._action_pick.get("kind") == "lava_paint":
            self._lava_update_brush_cursor(tx, ty)
        # Footprint-Vorschau am Cursor: auch fuer den "primary"-Pick der
        # recordBuilding-/createUnit-/assignToGroup-Formulare (dort kommt
        # der Gebaeudetyp aus der Aktion, siehe _draw_action_building_preview).
        # Footprint preview at the cursor: also for the "primary" pick of
        # the recordBuilding/createUnit/assignToGroup forms (the building
        # type comes from the action there).
        hover_building_pick = (
            self._action_pick
            and (self._action_pick["kind"] in ("recordBuilding", "assignToGroup")
                 or (self._action_pick["kind"] == "action_field"
                     and self._action_pick.get("field") == "primary"
                     and getattr(self._action_pick.get("action"), "kind", "")
                     in ("recordBuilding", "createUnit", "assignToGroup")))
        )
        if hover_building_pick:
            if self.map is not None and 0 <= tx < self.map.width and 0 <= ty < self.map.height:
                self._draw_action_building_preview(tx, ty)
            else:
                self._clear_action_preview()
            self._clear_placement_preview()
        elif self._placement_active:
            self._draw_placement_preview(tx, ty)
        else:
            self._clear_placement_preview()

    def _object_at(self, tx, ty):
        for obj in reversed(self.objects):
            if obj.covers(tx, ty):
                return obj
        return None

    def _sprites(self):
        """Spielgrafik (lazy). None, wenn op2_art.prt/OP2_ART.BMP fehlen."""
        if getattr(self, "_sprite_set", None) is None:
            from .sprites import SpriteSet
            self._sprite_set = SpriteSet(OP2_DIR)
        return self._sprite_set if self._sprite_set.is_available else None

    def _is_plymouth(self, player_: int) -> bool:
        if 0 <= player_ < len(self.players):
            return self.players[player_].colony == Colony.Plymouth
        return False

    def _sprite_item(self, map_id, player_, tx, ty, alpha=1.0, weapon=None, fw=1, fh=1,
                     direction=None):
        """QGraphicsPixmapItem mit der echten Grafik -- Eden oder Plymouth je
        nach Kolonie des Spielers, in seiner Spielerfarbe. None ohne Grafik."""
        set_ = self._sprites()
        if set_ is None:
            return None
        b = set_.img_(map_id, self._is_plymouth(player_), player_, weapon, direction)
        if b is None:
            return None
        pm, off = b
        it = QGraphicsPixmapItem(pm)
        # Bezugspunkt der Spielgrafik ist die MITTE DER BELEGTEN FLAECHE, nicht
        # die Mitte der Bezugskachel -- bei gerader Breite/Hoehe liegt sie auf
        # einer Kachelgrenze (Auswahlrechtecke der Animationen bestaetigen
        # das, z.B. Standard Lab 3x2: -48..48 / -32..32). Vorher sassen solche
        # Gebaeude 16 px zu weit rechts bzw. unten.
        # The sprite origin is the centre of the footprint, not of the anchor
        # tile -- on a tile edge for even sizes (was 16 px off before).
        mx = (tx - fw // 2 + fw / 2) * SCENE_TILE
        my = (ty - fh // 2 + fh / 2) * SCENE_TILE
        it.setPos(mx + off.x(), my + off.y())
        # Weiter unten stehende Einheiten verdecken die oberen (wie im Spiel).
        it.setZValue(5 + ty * 0.001)
        it.setOpacity(alpha)
        self.scene.addItem(it)
        return it

    # Im Spiel haben ALLE Gebaeude planierten Untergrund -- auch Minen und
    # Magmaquelle. / In the game every building has bulldozed ground.
    _WITHOUT_LEVELING: set = set()

    def _level_item(self, map_id, tx, ty, fw, fh, alpha=1.0):
        """Planierte Flaeche um ein Gebaeude -- nur als Bild auf der Karte,
        die Karte selbst bleibt unveraendert (das Spiel planiert beim Bau).

        Wie im Spiel: belegte Kacheln plus ein Rand von einer Kachel. Je
        Kachel die planierte Variante des Untergrunds (TerrainType der Karte,
        acht Varianten, je Position fest gewaehlt).
        Bulldozed area around a building -- drawn only, the map stays as is."""
        if self.map is None or map_id in self._WITHOUT_LEVELING:
            return None
        import struct as _st
        types = []
        for tt in self.map.terrain_types:
            a, b, doz = _st.unpack_from("<3H", tt, 0)
            if doz:
                types.append((a, b, doz))
        if not types:
            return None
        x0, y0 = tx - fw // 2 - 1, ty - fh // 2 - 1
        bw, bh = fw + 2, fh + 2
        img_ = QPixmap(bw * SCENE_TILE, bh * SCENE_TILE)
        img_.fill(Qt.transparent)
        p = QPainter(img_)
        painted = False
        for dy in range(bh):
            for dx in range(bw):
                x, y = x0 + dx, y0 + dy
                if not (0 <= x < self.map.width and 0 <= y < self.map.height):
                    continue
                idx = self.map.tile_mapping_index(x, y)
                for a, b, doz in types:
                    if a <= idx <= b:
                        # Feste "zufaellige" Variante je Kachel (0..7).
                        var = (x * 7 + y * 13 + (x * y) % 5) % 8
                        pm = self._tile_pixmap(doz + var)
                        if pm is not None:
                            p.drawPixmap(dx * SCENE_TILE, dy * SCENE_TILE, pm)
                            painted = True
                        break
        p.end()
        if not painted:
            return None
        it = QGraphicsPixmapItem(img_)
        it.setPos(x0 * SCENE_TILE, y0 * SCENE_TILE)
        it.setZValue(1)                      # ueber der Karte, unter allem anderen
        it.setOpacity(alpha)
        self.scene.addItem(it)
        return it

    def _objects_new_draw(self):
        """Alle Objekte neu zeichnen -- z.B. wenn ein Spieler die Kolonie
        (Eden/Plymouth) wechselt."""
        for o in self.objects:
            self._redraw_object(o)
        self._update_label_zoom()

    def _redraw_object(self, obj: PlacedObject):
        for item in obj.items:
            self.scene.removeItem(item)
        self._draw(obj)

    def _edit_object_at(self, tx, ty):
        obj = self._object_at(tx, ty)
        if obj is None:
            return
        if obj.kind not in ("structure", "vehicle"):
            self.statusBar().showMessage(tr("window.status_no_unit_params", display=obj.display))
            return
        # Ein Doppelklick liefert zwei Klick-Ereignisse; ohne diese Sperre
        # oeffnet sich der Dialog zweimal hintereinander.
        # A double-click delivers two click events; without this guard the
        # dialog opens twice in a row.
        if self._object_dialog_open:
            return
        self._object_dialog_open = True
        try:
            dlg = ObjectEditDialog(self, obj, len(self.players))
            if dlg.exec() == QDialog.Accepted:
                old_value = obj.unit_name
                dlg.apply_to(obj)
                self._redraw_object(obj)
                self._unit_renamed(obj, old_value)
                label = obj.unit_name or obj.display
                self.statusBar().showMessage(tr("window.status_updated", label=label))
        finally:
            self._object_dialog_open = False

    def _unit_renamed(self, obj, old_value):
        """Neuer Einheitenname -> Verweise (unitCmd, Bedingungen, Mine/Smelter
        der Mining-Gruppen) mitziehen, sofern der alte Name eindeutig war.
        Follow a unit rename in unit_ref/target_unit/mine_ref/smelter_ref."""
        new_value = obj.unit_name
        field_list = ("unit_ref", "target_unit", "mine_ref", "smelter_ref")
        if not old_value or old_value == new_value:
            return
        if any(o is not obj and o.unit_name == old_value for o in self.objects):
            return              # alter Name weiter vergeben -> Verweise stimmen
        if not new_value:
            # Name geloescht: haengen noch Verweise daran, fragen statt sie
            # ins Leere zeigen zu lassen. alt -> alt zaehlt nur.
            # Name cleared: if references remain, ask instead of leaving them
            # dangling. Renaming alt -> alt only counts them.
            n = self._refs_rename(field_list, old_value, old_value)
            if not n:
                return
            if self._name_delete_ask(old_value, n):
                self._refs_rename(field_list, old_value, "")
                self.statusBar().showMessage(tr("window.status_unit_refs_cleared", old_value=old_value, n=n))
            else:
                obj.unit_name = old_value
                self._redraw_object(obj)
                self.statusBar().showMessage(tr("window.status_unit_name_kept", old_value=old_value))
                return
            self.trigger_panel.refresh_actions()
            self.conditions_panel.load()
            self.groups_panel.load()
            self._refresh_overview()
            return
        if any(o is not obj and o.unit_name == new_value for o in self.objects):
            return
        n = self._refs_rename(field_list, old_value, new_value)
        if n:
            self.trigger_panel.refresh_actions()
            self.conditions_panel.load()
            self.groups_panel.load()
            self._refresh_overview()
            self.statusBar().showMessage(tr("outline.status_renamed_unit", old_value=old_value, new_value=new_value, n=n))

    def _name_delete_ask(self, old_value, n) -> bool:
        """True = Verweise leeren, False = Namen behalten."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle(tr("window.unit_name_cleared_title"))
        box.setText(tr("window.unit_name_cleared_text", old_value=old_value, n=n))
        keep = box.addButton(tr("window.unit_name_keep"), QMessageBox.RejectRole)
        box.addButton(tr("window.unit_refs_clear"), QMessageBox.DestructiveRole)
        box.setDefaultButton(keep)
        box.exec()
        return box.clickedButton() is not keep

    def on_place(self, tx, ty):
        if self._action_pick and self._action_pick.get("kind") == "lava_paint":
            self._lava_stamp(tx, ty, add=True)
            return
        # Startpunkt eines Spielers (editor#60): nahe an einem Startpunkt der
        # Karte (<= 3 Kacheln) -> diesen nehmen, sonst neuen Startpunkt anlegen.
        # Player start point: near a map start (<= 3 tiles) -> take it,
        # otherwise add a new start point.
        if self._action_pick and self._action_pick["kind"] == "player_start":
            if self.map is None or not (0 <= tx < self.map.width and 0 <= ty < self.map.height):
                return
            i = int(self._action_pick.get("player", 0))
            spawns = getattr(self, "spawn_points", None)
            if spawns is None:
                spawns = self.spawn_points = []
            near = [(max(abs(x - tx), abs(y - ty)), (x, y)) for x, y in (p[:2] for p in spawns)]
            near = [n for n in near if n[0] <= 3]
            if near:
                sx, sy = min(near)[1]
            else:
                sx, sy = tx, ty
                spawns.append([sx, sy])
            if 0 <= i < len(self.players):
                self.players[i].start_x, self.players[i].start_y = int(sx), int(sy)
            self._draw_spawn_points()
            self.statusBar().showMessage(tr("window.status_player_start_set", i=i, x=sx, y=sy))
            self._end_action_pick()
            return
        # Sieg-/Niederlage-Bedingung: Punkt per Klick setzen (point-Kind).
        # Victory/defeat condition: set the point via click (point kind).
        if self._action_pick and self._action_pick["kind"] == "cond_field" \
                and self._action_pick.get("field") == "point":
            if self.map is None or not (0 <= tx < self.map.width and 0 <= ty < self.map.height):
                return
            cond = self._action_pick["cond"]
            cond.x, cond.y = tx, ty
            self.statusBar().showMessage(tr("window.status_cond_point_set", x=tx, y=ty))
            self._end_action_pick()
            return
        # Generischer "auf Karte setzen"-Pfad fuer Action-Felder (vom Card-Editor).
        if self._action_pick and self._action_pick["kind"] == "action_field":
            field = self._action_pick["field"]
            if field == "rect":
                return
            if self.map is None or not (0 <= tx < self.map.width and 0 <= ty < self.map.height):
                return
            action = self._action_pick["action"]
            if field == "primary":
                if getattr(action, "kind", "") == "createDisaster":
                    action.x_expr, action.y_expr = tx, ty
                else:
                    action.x, action.y = tx, ty
                if getattr(action, "kind", "") == "createUnit":
                    # Der Klick setzt die Einheit direkt in die Liste -- vorher
                    # landeten nur X/Y in der Eingabezeile, und das "+" dazu
                    # lag im schmalen Seitenbereich ausserhalb des Sichtfelds.
                    # The click adds the unit to the list right away.
                    item_list = list(getattr(action, "unit_list", None) or [])
                    item_list.append({"unit_type": action.unit_type or "mapLynx",
                                  "weapon_type": getattr(action, "weapon_type", "") or "mapNone",
                                  "x": tx, "y": ty})
                    action.unit_list = item_list
            elif field == "secondary":
                if (getattr(action, "kind", "") == "createDisaster"
                        and getattr(action, "disaster_type", "meteor") in {"storm", "vortex"}):
                    action.x2_expr, action.y2_expr = tx, ty
                else:
                    action.x2, action.y2 = tx, ty
            elif field == "attack1":
                action.attack_x, action.attack_y = tx, ty
            elif field == "attack2":
                action.attack_x2, action.attack_y2 = tx, ty
            elif field == "patrol_point":
                # Mehrere Klicks erlaubt; Rechtsklick beendet den Pick.
                # Multiple clicks allowed; right-click ends the pick.
                pts = list(getattr(action, "patrol_points", None) or [])
                if len(pts) < 8:
                    pts.append([tx, ty])
                    action.patrol_points = pts
                    self.statusBar().showMessage(
                        f"Wegpunkt {len(pts)}/8 gesetzt: ({tx},{ty}) — Rechtsklick beendet")
                return  # Pick aktiv lassen / keep pick active
            self.statusBar().showMessage(tr("window.status_action_added", summary=action_summary(action)))
            self._pending_trigger_index = self._action_pick.get("trigger_index", 0)
            self._pending_action_index = self._action_pick.get("action_index", -1)
            self._end_action_pick()
            return
        if self._action_pick and self._action_pick["kind"] == "recordBuilding":
            if self.map is None or not (0 <= tx < self.map.width and 0 <= ty < self.map.height):
                return
            action = TriggerAction(
                kind="recordBuilding",
                group_name=self._action_pick["group_name"],
                building_type=self._action_pick["building_type"],
                x=tx, y=ty)
            self._add_action_from_pick(action)
            self.statusBar().showMessage(tr("window.status_action_added", summary=action_summary(action)))
            self._end_action_pick()
            return
        if self._action_pick and self._action_pick["kind"] == "assignToGroup":
            if self.map is None or not (0 <= tx < self.map.width and 0 <= ty < self.map.height):
                return
            action = TriggerAction(
                kind="assignToGroup",
                group_name=self._action_pick["group_name"],
                building_type=self._action_pick["building_type"],
                player=self._action_pick.get("player", 0),
                x=tx, y=ty)
            self._add_action_from_pick(action)
            self.statusBar().showMessage(tr("window.status_action_added", summary=action_summary(action)))
            self._end_action_pick()
            return
        if self.map is None or not (0 <= tx < self.map.width and 0 <= ty < self.map.height):
            return
        if not self._placement_active:
            self._map_click(tx, ty)
            return
        sel = self._selected()
        if not sel:
            return
        kind, disp, mid, fp = sel
        params = {}
        if mid == "mapCargoTruck":
            raw_cargo = self.cargo_combo.currentData() or "truckEmpty"
            if ":" in raw_cargo:
                truck_cargo, part = raw_cargo.split(":", 1)
                params["truck_cargo"] = truck_cargo
                params["truck_amount"] = part
            else:
                params["truck_cargo"] = raw_cargo
                params["truck_amount"] = self.cargo_amount.value()
        elif mid == "mapConVec":
            convec_kit = self.kit_combo.currentData()
            if convec_kit:
                params["convec_kit"] = convec_kit
        elif mid == "mapMiningBeacon":
            params["ore_type"] = ORE_TYPES[self.ore_combo.currentData()]
            params["yield_bars"] = YIELDS[self.yield_combo.currentData()]
        if mid in WEAPON_UNITS:
            params["weapon"] = self.weapon_combo.currentData()
        if kind == "vehicle":
            params["rotation"] = int(self.direction_combo.currentData() or 0)
        player = self.player_spin.value() if kind in ("structure", "vehicle") else 0
        unit_name = self.unit_name_edit.text().strip() if kind in ("structure", "vehicle") else ""
        obj = PlacedObject(kind, tx, ty, mid, fp, disp, player, params, self._new_object_uid(), unit_name)
        self._draw(obj)
        self.objects.append(obj)
        self._push_undo("place", obj)
        self._refresh_overview()
        label = unit_name or disp
        self.statusBar().showMessage(tr("window.status_placed", label=label, x=tx, y=ty, n=len(self.objects)))

    def on_remove(self, tx, ty):
        if self._terrain_active:
            self._terrain_pick(tx, ty)
            return
        if self._action_pick is not None and self._action_pick.get("kind") == "lava_paint":
            self._lava_stamp(tx, ty, add=False)
            return
        if self._action_pick is not None:
            self._end_action_pick()
            self.statusBar().showMessage(tr("window.status_action_canceled"))
            return
        # Rechtsklick entfernt das Objekt unter dem Zeiger -- auch waehrend
        # des Platzierens. Frueher brach jeder Rechtsklick zuerst den
        # Platziermodus ab; der Katalogeintrag blieb dabei markiert, sodass
        # die Oberflaeche weiter "scharf" aussah, Linksklicks aber nur noch
        # den Objekt-Editor oeffneten.
        # Right-click removes the object under the cursor -- while placing,
        # too. Previously every right-click cancelled placement first, leaving
        # the catalog entry highlighted so the UI still looked armed while
        # left-clicks only opened the object editor.
        obj = self._object_at(tx, ty)
        if obj is None:
            # Auf leerer Flaeche passiert bewusst NICHTS mehr. Frueher brach
            # der Rechtsklick hier den Platziermodus ab -- ein Klick daneben
            # beendete das Platzieren, ohne dass man es sah. Abbrechen macht
            # jetzt Esc.
            # On empty ground nothing happens on purpose. This right-click used
            # to cancel placement -- one click beside the target ended placing
            # invisibly. Esc is the cancel now.
            if self._placement_active:
                self.statusBar().showMessage(tr("window.status_nothing_to_remove"))
            return
        if obj is not None:
            for item in obj.items:
                self.scene.removeItem(item)
            self.objects.remove(obj)
            # Objekt-Auswahl laeuft ueber den Index -- nach dem Entfernen
            # zeigte sie sonst auf das naechste Objekt.
            # Object selection is by index; it would now point at the next one.
            if self._selection and self._selection[0] == "object":
                self._selection = None
            self._push_undo("remove", obj)
            self._refresh_overview()
            self.statusBar().showMessage(tr("window.status_removed", display=obj.display, n=len(self.objects)))

    def _draw(self, obj: PlacedObject):
        if obj.kind == "beacon":
            color = BEACON_COLOR
        elif obj.kind == "wall":
            color = WALL_COLOR
        else:
            color = PLAYER_COLORS[obj.player % len(PLAYER_COLORS)]
        fw, fh = obj.footprint
        x0 = (obj.tile_x - fw // 2) * SCENE_TILE
        y0 = (obj.tile_y - fh // 2) * SCENE_TILE
        rect = QGraphicsRectItem(x0, y0, fw * SCENE_TILE, fh * SCENE_TILE)
        sprite = self._sprite_item(obj.map_id, obj.player, obj.tile_x, obj.tile_y,
                                   weapon=(obj.params or {}).get("weapon"), fw=fw, fh=fh,
                                   direction=int((obj.params or {}).get("rotation", 0) or 0)
                                   if obj.kind == "vehicle" else None) \
            if obj.kind in ("structure", "vehicle") else None
        if sprite is not None:
            # Echte Grafik: das Rechteck bleibt nur als feiner Rahmen der
            # belegten Kacheln in Spielerfarbe.
            # Real graphics: the rect stays as a thin footprint outline.
            pen = QPen(QColor(color.red(), color.green(), color.blue(), 150), 1)
            pen.setCosmetic(True)
            rect.setPen(pen)
            rect.setBrush(Qt.NoBrush)
        else:
            rect.setPen(QPen(color, 2))
            rect.setBrush(QBrush(QColor(color.red(), color.green(), color.blue(), 120)))
        rect.setZValue(2)                    # ueber der planierten Flaeche
        self.scene.addItem(rect)
        text = obj.unit_name or obj.display.split()[0]
        label = QGraphicsSimpleTextItem(text[:10])
        label.setBrush(QBrush(Qt.black if obj.kind == "beacon" else Qt.white))
        label.setPos(x0 + 2, y0 + 1)
        self._style_map_label(label)
        if sprite is not None and not obj.unit_name:
            # Mit echter Grafik ist der Typ zu sehen -- Beschriftung nur fuer
            # benannte Einheiten. / With real graphics only named units get a label.
            label.setData(1, "ohne")
            label.setVisible(False)
        self.scene.addItem(label)
        # Weit herausgezoomt: Punkt in Spielerfarbe in fester Bildschirmgroesse,
        # damit Objekte nicht zu Kruemeln werden.
        # Zoomed far out: a constant-size dot in the player colour.
        mark = QGraphicsEllipseItem(-5, -5, 10, 10)
        mark.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
        mark.setPos(obj.tile_x * SCENE_TILE + SCENE_TILE / 2,
                     obj.tile_y * SCENE_TILE + SCENE_TILE / 2)
        mark.setBrush(QBrush(color))
        mark.setPen(QPen(QColor(17, 17, 27), 1.5))
        mark.setZValue(1090)
        mark.setData(0, "marke")
        self.scene.addItem(mark)
        res_kind = resource_marks.kind_of(obj) if getattr(self, "_resource_icons", True) else None
        if res_kind is not None:
            # Ressource (editor#57): eigenes Symbol je Art, farbige Unterlegung,
            # Ertrag als Balken, Tooltip; Rahmen nur fein, Name im Tooltip.
            # Resource: own icon per kind, coloured underlay, yield bars, tooltip.
            extra, res_mark = resource_marks.scene_items(obj, SCENE_TILE)
            self.scene.removeItem(mark)
            mark = res_mark
            self.scene.addItem(mark)
            for it in extra:
                self.scene.addItem(it)
            rect.setPen(Qt.NoPen)
            rect.setBrush(Qt.NoBrush)
            rect.setToolTip(mark.toolTip())
            label.setData(1, "ohne")
            label.setVisible(False)
            sprite = None
            obj.items = [rect, label, mark] + extra
        else:
            obj.items = [rect, label, mark] + ([sprite] if sprite is not None else [])
        if obj.kind == "structure":
            leveled = self._level_item(obj.map_id, obj.tile_x, obj.tile_y, fw, fh)
            if leveled is not None:
                obj.items.append(leveled)
        on_ = self._objects_visible
        for it in obj.items:
            it.setVisible(on_ and it.isVisible())
        mark.setVisible(on_ and self.view.tile_screen_px() < MapView.LABEL_MIN_TILE_PX)

    # --- Beschriftungen auf der Karte / map labels ---------------------

    def _style_map_label(self, label):
        """Beschriftung in fester Bildschirmgroesse zeichnen und bei starkem
        Herauszoomen ausblenden (sonst unlesbare Kruemel bzw. Ueberlappung).

        Draw the label at a constant screen size and hide it when zoomed far
        out (otherwise unreadable specks resp. overlapping text)."""
        label.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
        label.setZValue(1100)
        label.setVisible(self.view.tile_screen_px() >= MapView.LABEL_MIN_TILE_PX)

    def _update_label_zoom(self, *_args):
        """Sichtbarkeit aller Kartenbeschriftungen an den Zoom anpassen.

        Update the visibility of all map labels for the current zoom."""
        visible = self.view.tile_screen_px() >= MapView.LABEL_MIN_TILE_PX
        on_ = self._objects_visible
        for obj in self.objects:
            for item in obj.items:
                if isinstance(item, QGraphicsSimpleTextItem):
                    item.setVisible(on_ and visible and item.data(1) != "ohne")
                elif item.data(0) == "marke":
                    item.setVisible(on_ and not visible)

    def _toggle_resource_icons(self, on: bool):
        """Ansicht > Ressourcen-Symbole (editor#57): alle Ressourcen neu
        zeichnen. View > resource icons: redraw all resources."""
        self._resource_icons = bool(on)
        appconfig.set_show_resource_icons(bool(on))
        for obj in self.objects:
            if obj.kind == "beacon":
                self._redraw_object(obj)
        self._update_label_zoom()

    def _toggle_resource_legend(self, on: bool):
        """Ansicht > Ressourcen-Legende (editor#57). View > resource legend."""
        appconfig.set_show_resource_legend(bool(on))
        if on and self.view.bottom_right is None:
            self.view.bottom_right = resource_marks.ResourceLegend(self.view)
        if self.view.bottom_right is not None:
            self.view.bottom_right.setVisible(bool(on))
        self.view.corners_place()

    def clear_objects_ask(self):
        """Alle Objekte und Gruppen loeschen -- erst nach Rueckfrage."""
        n = len(self.objects)
        g = (len(self.building_groups) + len(self.reinforce_groups)
             + len(self.fight_groups) + len(self.mining_groups))
        if QMessageBox.question(
                self, tr("window.clear_confirm_title"),
                tr("window.clear_confirm_text", n=n, g=g),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self.clear_objects()

    def clear_objects(self):
        self._editor_close()
        for obj in self.objects:
            for it in obj.items:
                self.scene.removeItem(it)
        self.objects.clear()
        self._clear_undo()
        self.building_groups.clear()
        self.reinforce_groups.clear()
        self.fight_groups.clear()
        self.mining_groups.clear()      # fehlte: Mining-Gruppen blieben stehen
        self.groups_panel.load()
        self._refresh_overview()
        self.statusBar().showMessage(tr("window.status_objects_cleared"))

"""Ressourcen auf der Karte erkennbar machen (editor#57).

Erz-Baken (normal, Seltenerz, Erzart zufaellig), Magmaschlote und Fumarolen
bekommen je ein eigenes kleines Symbol in ihrer Farbe (wie in den
OML-Vorschaubildern: gelb Erz, magenta Seltenerz, orange Schlot, cyan
Fumarole), eine farbige Unterlegung des Fundorts, den Ertrag als 1-3 kleine
Balken und einen Tooltip (Art, Ertrag, automatisch/von Hand gesetzt). Gilt
fuer automatisch und von Hand gesetzte Objekte. Nur Anzeige -- Mission und
Karte bleiben unveraendert.

Make resources recognisable on the map: one small icon per kind in its
colour (matching the OML preview images), a coloured underlay of the site,
the yield as 1-3 small bars and a tooltip. Display only.
"""
from __future__ import annotations

from .common import *

# Arten / kinds
ERZ, SELTEN, ERZ_ZUFALL, SCHLOT, FUMAROLE = "erz", "selten", "erz_zufall", "schlot", "fumarole"
KINDS = (ERZ, SELTEN, ERZ_ZUFALL, SCHLOT, FUMAROLE)

# Farben wie die OML-Vorschaubilder. Colours as in the OML previews.
COLORS = {
    ERZ: QColor(255, 210, 40),          # gelb / yellow
    SELTEN: QColor(235, 60, 225),       # magenta
    ERZ_ZUFALL: QColor(175, 175, 165),  # grau / grey (Erzart offen)
    SCHLOT: QColor(255, 120, 20),       # orange
    FUMAROLE: QColor(40, 225, 245),     # cyan
}
_OUTLINE = QColor(17, 17, 27)

# Kleinste Bildschirmgroesse des Symbols beim Herauszoomen (px).
# Smallest on-screen icon size when zoomed out (px).
MARK_PX = 20
# Symbol in Szenengroesse: 1,5 Kacheln, mittig auf der Kachel. Scene icon size.
ICON_TILES = 1.5


def kind_of(obj) -> str | None:
    """Ressourcen-Art eines Objekts oder None. Resource kind of an object."""
    if getattr(obj, "kind", "") != "beacon":
        return None
    mid = getattr(obj, "map_id", "") or ""
    if mid.endswith("MagmaVent"):
        return SCHLOT
    if mid.endswith("Fumarole"):
        return FUMAROLE
    if mid.endswith("MiningBeacon"):
        ore = int((obj.params or {}).get("ore_type", -1))
        return {0: ERZ, 1: SELTEN}.get(ore, ERZ_ZUFALL)
    return None


def bars_of(obj) -> int | None:
    """Ertrag in Balken (1-3), None = zufaellig bzw. ohne Ertrag (Schlot,
    Fumarole). Kodierung wie im Spiel: 0 = 3 Balken, 1 = 2, 2 = 1.

    Yield in bars (1-3), None = random or no yield."""
    if kind_of(obj) not in (ERZ, SELTEN, ERZ_ZUFALL):
        return None
    y = int((obj.params or {}).get("yield_bars", -1))
    return 3 - y if y in (0, 1, 2) else None


def tooltip(obj) -> str:
    """Tooltip: Art, Ertrag, automatisch/von Hand. Tooltip text."""
    kind = kind_of(obj)
    if kind is None:
        return ""
    p = obj.params or {}
    lines = [tr(f"ressourcen.art_{kind}")]
    if kind in (ERZ, SELTEN, ERZ_ZUFALL):
        bars = bars_of(obj)
        yld = tr("ressourcen.ertrag_balken", n=bars) if bars else tr("ressourcen.ertrag_zufall")
        if p.get("yield_by_difficulty"):
            yld = tr("ressourcen.ertrag_schwierigkeit", ertrag=yld)
        lines.append(tr("ressourcen.ertrag", ertrag=yld))
    lines.append(tr("ressourcen.auto") if p.get("auto") else tr("ressourcen.hand"))
    lines.append(tr("ressourcen.ort", x=obj.tile_x, y=obj.tile_y))
    return "\n".join(lines)


def _shape(kind: str, s: float) -> QPainterPath:
    """Umriss des Symbols in einem Quadrat der Kantenlaenge s.
    Icon outline in an s x s square."""
    path = QPainterPath()
    if kind in (ERZ, ERZ_ZUFALL):
        # Erzbrocken: unregelmaessiges Vieleck. Ore nugget.
        pts = [(0.18, 0.42), (0.36, 0.16), (0.66, 0.14), (0.86, 0.36),
               (0.84, 0.66), (0.60, 0.86), (0.28, 0.82), (0.12, 0.62)]
        path.addPolygon(QPolygonF([QPointF(x * s, y * s) for x, y in pts]))
        path.closeSubpath()
    elif kind == SELTEN:
        # Kristall: Raute. Crystal: rhombus.
        pts = [(0.5, 0.06), (0.86, 0.42), (0.5, 0.94), (0.14, 0.42)]
        path.addPolygon(QPolygonF([QPointF(x * s, y * s) for x, y in pts]))
        path.closeSubpath()
    elif kind == SCHLOT:
        # Vulkankegel mit Krater. Cone with crater.
        pts = [(0.06, 0.88), (0.38, 0.30), (0.62, 0.30), (0.94, 0.88)]
        path.addPolygon(QPolygonF([QPointF(x * s, y * s) for x, y in pts]))
        path.closeSubpath()
    else:
        # Fumarole: flache Kuppe unten. Low mound at the bottom.
        path.addEllipse(QRectF(0.12 * s, 0.56 * s, 0.76 * s, 0.38 * s))
    return path


def _paint_icon(p: QPainter, kind: str, s: float, bars: int | None, by_diff: bool) -> None:
    color = COLORS[kind]
    w = max(1.0, s / 14.0)
    # Heller Saum + dunkler Rand: lesbar auf hellem und dunklem Boden.
    # Light halo + dark rim: readable on light and dark ground.
    shape = _shape(kind, s)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(255, 255, 255, 170), w * 3.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(shape)
    p.setPen(QPen(_OUTLINE, w * 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(QBrush(color))
    p.drawPath(shape)
    thin = QPen(_OUTLINE, w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    if kind == SELTEN:
        # Facetten / facets
        p.setPen(thin)
        p.drawLine(QPointF(0.14 * s, 0.42 * s), QPointF(0.86 * s, 0.42 * s))
        p.drawLine(QPointF(0.5 * s, 0.42 * s), QPointF(0.5 * s, 0.94 * s))
    elif kind == ERZ:
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor(255, 250, 200)))
        p.drawEllipse(QRectF(0.34 * s, 0.30 * s, 0.16 * s, 0.14 * s))
    elif kind == ERZ_ZUFALL:
        f = QFont()
        f.setBold(True)
        f.setPixelSize(max(6, int(0.5 * s)))
        p.setFont(f)
        p.setPen(_OUTLINE)
        p.drawText(QRectF(0, 0.06 * s, s, 0.86 * s), Qt.AlignCenter, "?")
    elif kind == SCHLOT:
        # Gluehender Krater und Funken. Glowing crater and sparks.
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor(200, 20, 10)))
        p.drawEllipse(QRectF(0.36 * s, 0.24 * s, 0.28 * s, 0.13 * s))
        p.setBrush(QBrush(QColor(255, 230, 90)))
        p.drawEllipse(QRectF(0.30 * s, 0.06 * s, 0.11 * s, 0.11 * s))
        p.drawEllipse(QRectF(0.56 * s, 0.02 * s, 0.10 * s, 0.10 * s))
    else:
        # Dampfwolken ueber der Kuppe. Steam puffs above the mound.
        steam = QPen(QColor(255, 255, 255), w * 2.2, Qt.SolidLine, Qt.RoundCap)
        rim = QPen(_OUTLINE, w * 3.6, Qt.SolidLine, Qt.RoundCap)
        for pen in (rim, steam):
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            for x0 in (0.30, 0.50, 0.70):
                path = QPainterPath(QPointF(x0 * s, 0.54 * s))
                path.cubicTo(QPointF((x0 - 0.12) * s, 0.42 * s), QPointF((x0 + 0.12) * s, 0.28 * s),
                             QPointF(x0 * s, 0.10 * s))
                p.drawPath(path)
    if bars:
        # Ertrag: 1-3 Balken unten rechts. Yield bars bottom right.
        bw, gap = 0.11 * s, 0.04 * s
        x = s - 3 * bw - 2 * gap - 0.02 * s
        for i in range(3):
            h = (0.16 + 0.09 * i) * s
            r = QRectF(x + i * (bw + gap), s - h - 0.02 * s, bw, h)
            p.setPen(QPen(_OUTLINE, w))
            if i < bars:
                p.setBrush(QBrush(QColor(255, 255, 255)))
            else:
                p.setBrush(QBrush(QColor(60, 60, 70, 160)))
            p.drawRect(r)
        if by_diff:
            # Nach Schwierigkeit: kleiner Pfeil hoch/runter. By difficulty: arrows.
            p.setPen(QPen(_OUTLINE, w * 1.2))
            p.setBrush(QBrush(QColor(255, 255, 255)))
            cx, top = x - 0.09 * s, s - 0.40 * s
            p.drawPolygon(QPolygonF([QPointF(cx, top), QPointF(cx - 0.07 * s, top + 0.12 * s),
                                     QPointF(cx + 0.07 * s, top + 0.12 * s)]))
            p.drawPolygon(QPolygonF([QPointF(cx, s - 0.03 * s),
                                     QPointF(cx - 0.07 * s, s - 0.15 * s),
                                     QPointF(cx + 0.07 * s, s - 0.15 * s)]))


_cache: dict = {}


def icon_pixmap(kind: str, size: int, bars: int | None = None, by_diff: bool = False) -> QPixmap:
    """Symbol als Pixmap (zwischengespeichert). Icon pixmap (cached)."""
    key = (kind, int(size), bars, bool(by_diff))
    pm = _cache.get(key)
    if pm is None:
        pm = QPixmap(int(size), int(size))
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        _paint_icon(p, kind, float(size), bars, by_diff)
        p.end()
        _cache[key] = pm
    return pm


def icon_for(obj, size: int) -> QPixmap | None:
    kind = kind_of(obj)
    if kind is None:
        return None
    return icon_pixmap(kind, size, bars_of(obj), bool((obj.params or {}).get("yield_by_difficulty")))


def scene_items(obj, scene_tile: int) -> tuple[list, QGraphicsItem]:
    """Grafik-Elemente einer Ressource: Unterlegung (3x3 Kacheln, weich),
    Symbol in Szenengroesse (eine Kachel) und die zoomfeste Marke fuer weites
    Herauszoomen (data(0) = "marke"). Liefert (Elemente, Marke).

    Items of one resource: underlay, scene-sized icon and the zoom-fixed mark
    for far zoom-out. Returns (items, mark)."""
    kind = kind_of(obj)
    color = COLORS[kind]
    tip = tooltip(obj)
    cx = obj.tile_x * scene_tile + scene_tile / 2
    cy = obj.tile_y * scene_tile + scene_tile / 2
    # Unterlegung: weicher Kreis ueber den Fundort (Platz fuer Mine/Werk).
    # Underlay: soft disc over the site.
    r = 1.5 * scene_tile
    under = QGraphicsEllipseItem(cx - r, cy - r, 2 * r, 2 * r)
    pen = QPen(QColor(color.red(), color.green(), color.blue(), 200), 1.5, Qt.DashLine)
    pen.setCosmetic(True)
    under.setPen(pen)
    under.setBrush(QBrush(QColor(color.red(), color.green(), color.blue(), 70)))
    under.setZValue(1.5)
    under.setData(0, "ress_unterlage")
    # Symbol in Szenengroesse (1,5 Kacheln, mittig), scharf gerendert (2x).
    # Scene-sized icon (1.5 tiles, centred), rendered at 2x.
    side = int(ICON_TILES * scene_tile)
    big = icon_for(obj, side * 2)
    icon = QGraphicsPixmapItem(big)
    icon.setTransformationMode(Qt.SmoothTransformation)
    icon.setScale(0.5)
    icon.setPos(cx - side / 2, cy - side / 2)
    icon.setZValue(3)
    icon.setData(0, "ress_symbol")
    # Zoomfeste Marke: gleiches Symbol, MARK_PX gross. Zoom-fixed mark.
    small = icon_for(obj, MARK_PX * 2)
    mark = QGraphicsPixmapItem(small)
    mark.setTransformationMode(Qt.SmoothTransformation)
    mark.setScale(0.5)
    mark.setOffset(-MARK_PX, -MARK_PX)
    mark.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
    mark.setPos(cx, cy)
    mark.setZValue(1090)
    mark.setData(0, "marke")
    for it in (under, icon, mark):
        it.setToolTip(tip)
    return [under, icon], mark


class ResourceLegend(QFrame):
    """Kleine Legende unten rechts in der Kartenansicht.
    Small legend in the bottom-right corner of the map view."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ressourcen_legende")
        self.setStyleSheet(
            "#ressourcen_legende { background: rgba(17,17,27,215); border: 1px solid #45475a;"
            " border-radius: 6px; } #ressourcen_legende QLabel { color: #cdd6f4;"
            " background: transparent; }")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSpacing(2)
        title = QLabel("<b>" + tr("ressourcen.legende_titel") + "</b>")
        lay.addWidget(title)
        for kind in KINDS:
            row = QHBoxLayout()
            row.setSpacing(6)
            ic = QLabel()
            pm = icon_pixmap(kind, 36, 3 if kind in (ERZ, SELTEN) else None)
            pm.setDevicePixelRatio(2.0)
            ic.setPixmap(pm)
            ic.setFixedSize(20, 20)
            row.addWidget(ic)
            row.addWidget(QLabel(tr(f"ressourcen.art_{kind}")))
            row.addStretch(1)
            lay.addLayout(row)
        hint = QLabel(tr("ressourcen.legende_balken"))
        hint.setStyleSheet("color: #a6adc8; font-size: 10px;")
        lay.addWidget(hint)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.adjustSize()

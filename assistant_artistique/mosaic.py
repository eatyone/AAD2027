"""Mosaïque de vectorisations : l'image est découpée en rectangles, et chaque
rectangle reçoit au hasard une des vectorisations déjà calculées."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .geometry import Drawing

Rect = tuple[float, float, float, float]          # x0, y0, x1, y1


def equal_tiles(x0: float, y0: float, x1: float, y1: float, n: int) -> list[Rect]:
    """`n` rectangles de même surface qui pavent le rectangle : des rangées de
    hauteur proportionnelle à leur nombre de cases (une rangée de c cases a la
    hauteur H·c/n, chaque case la largeur W/c : surface W·H/n)."""
    n = max(1, int(n))
    w, h = x1 - x0, y1 - y0
    rows = max(1, int(round(np.sqrt(n * h / max(w, 1e-9)))))
    rows = min(rows, n)
    counts = [n // rows + (1 if i < n % rows else 0) for i in range(rows)]
    out: list[Rect] = []
    y = y0
    for c in counts:
        rh = h * c / n
        for j in range(c):
            out.append((x0 + w * j / c, y, x0 + w * (j + 1) / c, y + rh))
        y += rh
    return out


def random_tiles(x0: float, y0: float, x1: float, y1: float, n: int,
                 rng: np.random.Generator) -> list[Rect]:
    """`n` rectangles de tailles variées : on coupe plusieurs fois au hasard
    (de préférence les grands, le long de leur plus grand côté)."""
    rects: list[Rect] = [(x0, y0, x1, y1)]
    while len(rects) < max(1, int(n)):
        area = np.array([(r[2] - r[0]) * (r[3] - r[1]) for r in rects])
        i = int(rng.choice(len(rects), p=area ** 1.5 / (area ** 1.5).sum()))
        a, b, c, d = rects.pop(i)
        t = rng.uniform(0.3, 0.7)
        vertical = (c - a) > (d - b) if rng.random() < 0.8 else rng.random() < 0.5
        if vertical:
            m = a + (c - a) * t
            rects += [(a, b, m, d), (m, b, c, d)]
        else:
            m = b + (d - b) * t
            rects += [(a, b, c, m), (a, m, c, d)]
    rects.sort(key=lambda r: (round(r[1], 3), r[0]))
    return rects


def assign(kinds: list[str], n: int, rng: np.random.Generator) -> list[str]:
    """Une vectorisation par case, au hasard mais équilibré : chacune apparaît
    au moins une fois s'il y a assez de cases."""
    kinds = list(kinds)
    out: list[str] = []
    while len(out) < n:
        bag = kinds[:]
        rng.shuffle(bag)
        out += bag
    out = out[:n]
    rng.shuffle(out)
    return out


def clip_to_rect(drawing: Drawing, rect: Rect) -> Drawing:
    """Garde les morceaux de tracé dans le rectangle."""
    import shapely
    x0, y0, x1, y1 = rect
    if x1 <= x0 or y1 <= y0:
        return []
    out: Drawing = []
    for p in drawing:
        p = np.asarray(p, float)
        if len(p) < 2:
            continue
        if (p[:, 0].min() >= x0 and p[:, 0].max() <= x1 and
                p[:, 1].min() >= y0 and p[:, 1].max() <= y1):
            out.append(p)
            continue
        if (p[:, 0].max() < x0 or p[:, 0].min() > x1 or
                p[:, 1].max() < y0 or p[:, 1].min() > y1):
            continue
        g = shapely.clip_by_rect(shapely.LineString(p), x0, y0, x1, y1)
        for part in getattr(g, "geoms", [g]):
            if part.geom_type == "LineString" and len(part.coords) > 1:
                out.append(np.asarray(part.coords))
    return out


def rotate(points: np.ndarray, center, angle_deg: float) -> np.ndarray:
    """Tourne des points autour de `center` (degrés, sens horaire à l'écran)."""
    if not angle_deg:
        return np.asarray(points, float)
    t = np.radians(angle_deg)
    c, s_ = np.cos(t), np.sin(t)
    q = np.asarray(points, float) - center
    return np.column_stack([q[:, 0] * c - q[:, 1] * s_, q[:, 0] * s_ + q[:, 1] * c]) + center


def _clip_lines(drawing: Drawing, region) -> Drawing:
    import shapely
    from shapely.prepared import prep
    if region.is_empty:
        return []
    pr = prep(region)
    out: Drawing = []
    for p in drawing:
        if len(p) < 2:
            continue
        ln = shapely.LineString(p)
        if pr.contains(ln):
            out.append(np.asarray(p))
            continue
        g = ln.intersection(region)
        for part in getattr(g, "geoms", [g]):
            if part.geom_type == "LineString" and len(part.coords) > 1:
                out.append(np.asarray(part.coords))
    return out


@dataclass
class Tile:
    rect: Rect                 # rectangle avant rotation (espace compris)
    kind: str                  # vectorisation affectée
    angle: float               # rotation (degrés)

    @property
    def center(self) -> np.ndarray:
        x0, y0, x1, y1 = self.rect
        return np.array([(x0 + x1) / 2, (y0 + y1) / 2])

    def polygon(self) -> np.ndarray:
        x0, y0, x1, y1 = self.rect
        sq = np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], float)
        return rotate(sq, self.center, self.angle)


def mosaic(parts: dict[str, Drawing], area: Rect, n: int, sizes: str = "equal",
           gap: float = 0.0, frames: bool = False, seed: int = 0,
           max_angle: float = 0.0, angles: dict | None = None
           ) -> tuple[Drawing, list[Tile]]:
    """Assemble la mosaïque. `parts` : tracés par vectorisation (mêmes
    coordonnées) ; `area` : rectangle à paver ; `sizes` : "equal" ou "random" ;
    `gap` : espace entre deux cases ; `frames` : trace le bord de chaque case ;
    `max_angle` : chaque case tourne au hasard de ±max_angle degrés ;
    `angles` : {numéro de case: angle} imposés (rotation à la souris).
    Une case tournée qui déborde sur sa voisine passe dessus (comme des photos
    posées) : les cases sont empilées, la dernière au-dessus, et les cases
    tournées à la main par-dessus toutes les autres.
    Renvoie le tracé et les cases."""
    import shapely
    rng = np.random.default_rng(int(seed))
    x0, y0, x1, y1 = area
    rects = equal_tiles(x0, y0, x1, y1, n) if sizes == "equal" else \
        random_tiles(x0, y0, x1, y1, n, rng)
    kinds = assign(sorted(parts), len(rects), rng)
    turn = rng.uniform(-1.0, 1.0, len(rects))       # tirés à part : même forme si l'on
    angles = {int(k): float(v) for k, v in (angles or {}).items()}   # change l'angle max
    g = max(float(gap), 0.0) / 2
    tiles = []
    for i, (r, k) in enumerate(zip(rects, kinds)):
        inner = (r[0] + g, r[1] + g, r[2] - g, r[3] - g)
        ang = angles.get(i, float(turn[i]) * float(max_angle))
        tiles.append(Tile(inner, k, ang))
    polys = [shapely.Polygon(t.polygon()) if t.rect[2] > t.rect[0] and t.rect[3] > t.rect[1]
             else shapely.Polygon() for t in tiles]
    # empilement : les cases tournées à la main passent au-dessus (la dernière
    # retouchée tout en haut)
    manual = [i for i in angles if 0 <= i < len(tiles)]
    order = [i for i in range(len(tiles)) if i not in angles] + manual
    rank = {i: z for z, i in enumerate(order)}
    drawing: Drawing = []
    for i in order:
        t = tiles[i]
        if polys[i].is_empty:
            continue
        content = clip_to_rect(parts[t.kind], t.rect)
        if frames:
            a, b, c, d = t.rect
            content.append(np.array([[a, b], [c, b], [c, d], [a, d], [a, b]], float))
        if t.angle:
            content = [rotate(p, t.center, t.angle) for p in content]
        above = [polys[j] for j in order[rank[i] + 1:]
                 if not polys[j].is_empty and polys[j].intersects(polys[i])]
        if above:
            visible = polys[i].difference(shapely.union_all(above)).buffer(0)
            content = _clip_lines(content, visible.buffer(1e-6))
        drawing += content
    return drawing, tiles


def tile_at(tiles: list[Tile], x: float, y: float, order=None) -> int | None:
    """Numéro de la case sous le point (celle du dessus), ou None. `order` :
    ordre d'empilement (du dessous vers le dessus)."""
    import shapely
    pt = shapely.Point(x, y)
    for i in reversed(list(order) if order is not None else range(len(tiles))):
        if shapely.Polygon(tiles[i].polygon()).buffer(1e-6).contains(pt):
            return i
    return None

"""Pointillisme adaptatif (« adaptive stippling ») : cercles, carrés ou triangles.

Méthode : *weighted Voronoi stippling* (A. Secord, 2002).

1. La densité de noir de l'image donne une carte de poids (0 = blanc, 1 = noir).
2. Des points sont semés au hasard, plus nombreux là où l'image est sombre.
3. Relaxation de Lloyd pondérée : chaque point est déplacé au centre de gravité
   (pondéré par la densité) de sa cellule de Voronoï. Après quelques
   itérations, les points sont régulièrement espacés tout en suivant les tons.
4. Chaque point devient un cercle dont le rayon augmente avec la densité locale
   (« adaptatif »). En option, le rayon est limité pour que deux cercles voisins
   ne se touchent pas.
5. Chaque point devient un cercle, un carré ou un triangle inscrit dans ce
   cercle (rotation fixe ou aléatoire), vide (contour seul) ou hachuré. Les hachures sont reliées
   en zigzag au contour : un seul trait par cercle, donc un seul baisser de stylo.

Les coordonnées sont en pixels du cadre de travail ; les tailles (rayons,
écart des hachures, épaisseur du stylo) arrivent en pixels, déjà converties
depuis les millimètres par l'appelant.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np
from scipy.spatial import cKDTree

from .config import FRAME
from .geometry import Drawing

# Points par pixel de la grille de calcul : la relaxation est faite sur une
# version réduite de l'image quand elle a beaucoup plus de pixels que nécessaire.
GRID_PIXELS_PER_POINT = 40
CIRCLE_SEGMENT_PX = 1.0       # longueur visée d'un segment de cercle


@dataclass
class Stipples:
    """Résultat intermédiaire : centres (N, 2) et rayons (N,) en pixels de l'image."""
    centers: np.ndarray
    radii: np.ndarray
    density: np.ndarray       # densité aux centres (0..1)


def density_map(gray: np.ndarray, gamma: float = 1.0) -> np.ndarray:
    """Densité de noir 0..1. gamma > 1 éclaircit les tons moyens (moins de
    points), gamma < 1 les assombrit."""
    if gray.ndim == 3:
        gray = gray[..., 0]
    d = 1.0 - gray.astype(np.float64) / 255.0
    return np.clip(d, 0.0, 1.0) ** max(gamma, 1e-3)


def seed_points(density: np.ndarray, n: int, rng: np.random.Generator) -> np.ndarray:
    """Tire n points au hasard, avec une probabilité proportionnelle à la densité."""
    flat = density.ravel()
    total = flat.sum()
    if total <= 0 or n <= 0:
        return np.empty((0, 2))
    idx = rng.choice(flat.size, size=n, p=flat / total)
    h, w = density.shape
    y, x = np.divmod(idx, w)
    return np.column_stack([x, y]).astype(np.float64) + rng.random((n, 2))


def lloyd_relax(points: np.ndarray, density: np.ndarray, iterations: int,
                rng: np.random.Generator) -> np.ndarray:
    """Relaxation de Lloyd pondérée par la densité (sur la grille `density`)."""
    if iterations <= 0 or len(points) == 0:
        return points
    h, w = density.shape
    ys, xs = np.mgrid[0:h, 0:w]
    px = np.column_stack([xs.ravel() + 0.5, ys.ravel() + 0.5])
    wgt = density.ravel()
    keep = wgt > 1e-6                      # les pixels blancs ne comptent pas
    px, wgt = px[keep], wgt[keep]
    pts = points.copy()
    for _ in range(iterations):
        _, owner = cKDTree(pts).query(px, workers=-1)
        mass = np.bincount(owner, weights=wgt, minlength=len(pts))
        cx = np.bincount(owner, weights=wgt * px[:, 0], minlength=len(pts))
        cy = np.bincount(owner, weights=wgt * px[:, 1], minlength=len(pts))
        moved = mass > 0
        pts[moved, 0] = cx[moved] / mass[moved]
        pts[moved, 1] = cy[moved] / mass[moved]
        # un point sans masse (perdu dans le blanc) est ressemé ailleurs
        lost = ~moved
        if lost.any():
            pts[lost] = seed_points(density, int(lost.sum()), rng)
    return pts


def lbg_relax(points: np.ndarray, density: np.ndarray, iterations: int,
              rng: np.random.Generator, hysteresis: float = 0.6,
              hysteresis_step: float = 0.02) -> np.ndarray:
    """Pointillisme LBG (Deussen et al. 2017, « Linde-Buzo-Gray Stippling »).

    Comme Lloyd, chaque point va au centre de gravité de sa cellule de Voronoï,
    mais chaque point a une capacité : la masse moyenne m = masse totale / N.
    Une cellule trop légère (< m·(1 − h/2)) perd son point, une cellule trop
    lourde (> m·(1 + h/2)) est coupée en deux points. Le nombre de points se
    stabilise autour de N et chacun « porte » la même quantité d'encre : la
    répartition est plus régulière (bruit bleu), sans grappes ni trous. La
    tolérance h augmente à chaque passe pour converger."""
    if len(points) == 0:
        return points
    h, w = density.shape
    ys, xs = np.mgrid[0:h, 0:w]
    px = np.column_stack([xs.ravel() + 0.5, ys.ravel() + 0.5])
    wgt = density.ravel()
    keep = wgt > 1e-6
    px, wgt = px[keep], wgt[keep]
    if len(px) == 0:
        return points[:0]
    target = float(wgt.sum()) / len(points)
    pts = points.copy()
    hyst = hysteresis
    for _ in range(max(1, iterations)):
        _, owner = cKDTree(pts).query(px, workers=-1)
        n = len(pts)
        mass = np.bincount(owner, weights=wgt, minlength=n)
        cx = np.bincount(owner, weights=wgt * px[:, 0], minlength=n)
        cy = np.bincount(owner, weights=wgt * px[:, 1], minlength=n)
        sxx = np.bincount(owner, weights=wgt * px[:, 0] ** 2, minlength=n)
        syy = np.bincount(owner, weights=wgt * px[:, 1] ** 2, minlength=n)
        sxy = np.bincount(owner, weights=wgt * px[:, 0] * px[:, 1], minlength=n)
        ok = mass > 0
        cen = pts.copy()
        cen[ok, 0] = cx[ok] / mass[ok]
        cen[ok, 1] = cy[ok] / mass[ok]
        low, high = target * (1 - hyst / 2), target * (1 + hyst / 2)
        stay = (mass >= low) & (mass <= high)
        split = mass > high
        new = [cen[stay]]
        if split.any():
            # coupe le long de l'axe principal de la cellule (covariance pondérée)
            m = mass[split]
            mx, my = cen[split, 0], cen[split, 1]
            vxx = sxx[split] / m - mx ** 2
            vyy = syy[split] / m - my ** 2
            vxy = sxy[split] / m - mx * my
            ang = 0.5 * np.arctan2(2 * vxy, vxx - vyy)
            spread = np.sqrt(np.maximum(vxx + vyy, 1e-6)) * 0.5
            d = np.column_stack([np.cos(ang), np.sin(ang)]) * spread[:, None]
            new += [cen[split] + d, cen[split] - d]
        merged = np.vstack(new)
        changed = (~stay).sum()
        pts = merged if len(merged) else pts
        hyst += hysteresis_step
        if changed == 0:
            break
    # finition : quelques passes de Lloyd sans ajout ni retrait
    return lloyd_relax(pts, density, 3, rng)


def stipple(gray: np.ndarray, n_points: int = 4000, iterations: int = 20,
            gamma: float = 1.0, r_min: float = 1.0, r_max: float = 4.0,
            no_overlap: bool = True, gap: float = 0.0, seed: int = 0,
            method: str = "lloyd") -> Stipples:
    """Place les points et calcule les rayons (tailles en pixels de l'image).

    `gap` : espace minimal entre deux cercles voisins quand `no_overlap` est
    actif (en pratique l'épaisseur du stylo, pour que les traits ne se touchent pas).
    """
    rng = np.random.default_rng(seed)
    dens = density_map(gray, gamma)
    h, w = dens.shape

    # grille de calcul réduite si l'image a beaucoup plus de pixels que nécessaire
    scale = min(1.0, math.sqrt(GRID_PIXELS_PER_POINT * max(n_points, 1) / (w * h)))
    if scale < 1.0:
        grid = cv2.resize(dens, (max(1, round(w * scale)), max(1, round(h * scale))),
                          interpolation=cv2.INTER_AREA)
    else:
        grid = dens
    sx, sy = w / grid.shape[1], h / grid.shape[0]

    pts = seed_points(grid, n_points, rng)
    if method == "lbg":
        pts = lbg_relax(pts, grid, max(iterations, 10), rng)
    else:
        pts = lloyd_relax(pts, grid, iterations, rng)
    pts = pts * [sx, sy]
    if len(pts) == 0:
        return Stipples(np.empty((0, 2)), np.empty(0), np.empty(0))

    # densité locale autour de chaque point (image un peu floutée) -> rayon
    k = max(3, int(2 * round(r_max) + 1))
    local = cv2.GaussianBlur(dens.astype(np.float32), (k | 1, k | 1), 0)
    ix = np.clip(pts[:, 0].astype(int), 0, w - 1)
    iy = np.clip(pts[:, 1].astype(int), 0, h - 1)
    d = local[iy, ix].astype(np.float64)
    radii = r_min + (r_max - r_min) * d

    if no_overlap and len(pts) > 1:
        dist, _ = cKDTree(pts).query(pts, k=2)
        limit = np.maximum(dist[:, 1] / 2 - gap / 2, 0.25)
        radii = np.minimum(radii, limit)
    return Stipples(pts, radii, d)


# --------------------------------------------------------------------------
# Cercles -> tracés
# --------------------------------------------------------------------------

def circle_polyline(c: np.ndarray, r: float, start_angle: float = 0.0) -> np.ndarray:
    n = max(8, int(math.ceil(2 * math.pi * r / CIRCLE_SEGMENT_PX)))
    a = start_angle + np.linspace(0.0, 2 * math.pi, n + 1)
    return np.column_stack([c[0] + r * np.cos(a), c[1] - r * np.sin(a)])


def hatch_zigzag(c: np.ndarray, r: float, spacing: float, angle_deg: float) -> np.ndarray:
    """Hachures parallèles dans un disque, reliées en zigzag (un seul trait)."""
    if r <= 0 or spacing <= 0:
        return np.empty((0, 2))
    th = math.radians(angle_deg)
    d = np.array([math.cos(th), -math.sin(th)])      # direction des hachures
    nrm = np.array([math.sin(th), math.cos(th)])     # perpendiculaire
    n = max(1, int(math.floor(2 * r / spacing)))
    offsets = (np.arange(n) - (n - 1) / 2) * spacing
    offsets = offsets[np.abs(offsets) < r]
    if len(offsets) == 0:
        offsets = np.array([0.0])
    half = np.sqrt(np.maximum(r * r - offsets ** 2, 0.0))
    pts = []
    for i, (o, h) in enumerate(zip(offsets, half)):
        a, b = c + nrm * o - d * h, c + nrm * o + d * h
        pts.extend((a, b) if i % 2 == 0 else (b, a))
    return np.array(pts)


SHAPES = ("circle", "square", "triangle")
_SIDES = {"square": 4, "triangle": 3}


def polygon_vertices(c: np.ndarray, r: float, sides: int, rotation_deg: float) -> np.ndarray:
    """Sommets d'un polygone régulier inscrit dans le cercle (c, r).

    Rotation 0 : carré posé à plat, triangle pointe en haut. Sens trigonométrique.
    """
    base = math.pi / 2 if sides == 3 else math.pi / 4      # pointe en haut / côté à plat
    a = base + math.radians(rotation_deg) + 2 * math.pi * np.arange(sides) / sides
    return np.column_stack([c[0] + r * np.cos(a), c[1] - r * np.sin(a)])


def hatch_polygon(poly: np.ndarray, spacing: float, angle_deg: float) -> np.ndarray:
    """Hachures dans un polygone convexe, reliées en zigzag (un seul trait)."""
    if len(poly) < 3 or spacing <= 0:
        return np.empty((0, 2))
    th = math.radians(angle_deg)
    d = np.array([math.cos(th), -math.sin(th)])
    nrm = np.array([math.sin(th), math.cos(th)])
    proj = poly @ nrm
    lo, hi = proj.min(), proj.max()
    n = max(1, int(math.floor((hi - lo) / spacing)))
    offsets = lo + (hi - lo) / 2 + (np.arange(n) - (n - 1) / 2) * spacing
    nxt = np.roll(poly, -1, axis=0)
    pts, k = [], 0
    for o in offsets:
        s0, s1 = proj - o, nxt @ nrm - o
        cross = (s0 * s1) < 0
        if cross.sum() < 2:
            continue
        t = s0[cross] / (s0[cross] - s1[cross])
        hits = poly[cross] + (nxt[cross] - poly[cross]) * t[:, None]
        along = hits @ d
        a, b = hits[along.argmin()], hits[along.argmax()]
        pts.extend((a, b) if k % 2 == 0 else (b, a))
        k += 1
    return np.array(pts) if pts else np.empty((0, 2))


def stipple_drawing(st: Stipples, fill: str = "empty", hatch_spacing: float = 2.0,
                    hatch_angle: float = 45.0, pen: float = 0.0,
                    offset: tuple[float, float] = (0.0, 0.0), shape: str = "circle",
                    rotation: float = 0.0, random_rotation: bool = False,
                    seed: int = 0, tsp_time: float = 0.0) -> Drawing:
    """Convertit les points en formes (cercles, carrés ou triangles), triées pour
    limiter les trajets à vide.

    Chaque forme est inscrite dans le cercle de rayon r du point : la règle
    « sans contact » reste donc valable quelle que soit la rotation.
    fill = "empty" (contour seul) ou "hatched" (contour + hachures en zigzag).
    `pen` : épaisseur du stylo (px) ; les hachures restent à l'intérieur du contour.
    """
    if shape not in SHAPES:
        raise ValueError(f"Forme inconnue : {shape} (choix : {', '.join(SHAPES)})")
    order = tsp_path(st.centers, time_limit=tsp_time) if tsp_time > 0 else \
        serpentine_order(st.centers, st.radii)
    off = np.asarray(offset, dtype=np.float64)
    rng = np.random.default_rng(seed + 1)
    angles = rng.uniform(0, 360, len(st.centers)) if random_rotation else \
        np.full(len(st.centers), float(rotation))
    drawing: Drawing = []
    for i in order:
        c, r = st.centers[i], float(st.radii[i])
        if r <= 0:
            continue
        if shape == "circle":
            if fill == "hatched":
                zz = hatch_zigzag(c, r - pen / 2, hatch_spacing, hatch_angle)
                if len(zz):
                    # le contour commence au plus près du début des hachures
                    v = zz[0] - c
                    ring = circle_polyline(c, r, math.atan2(-v[1], v[0]))
                    drawing.append(np.vstack([ring, zz]) + off)
                    continue
            drawing.append(circle_polyline(c, r) + off)
            continue

        sides = _SIDES[shape]
        verts = polygon_vertices(c, r, sides, angles[i])
        if fill == "hatched":
            # polygone intérieur : bords reculés d'une demi-épaisseur de stylo
            inr = r * math.cos(math.pi / sides)
            k = max(inr - pen / 2, 0.0) / inr
            zz = hatch_polygon(c + (verts - c) * k, hatch_spacing, hatch_angle)
            if len(zz):
                start = int(np.argmin(np.hypot(*(verts - zz[0]).T)))
                ring = np.roll(verts, -start, axis=0)
                drawing.append(np.vstack([ring, ring[:1], zz]) + off)
                continue
        drawing.append(np.vstack([verts, verts[:1]]) + off)
    return drawing


def serpentine_order(centers: np.ndarray, radii: np.ndarray) -> np.ndarray:
    """Ordre de tracé : bandes horizontales parcourues en aller-retour."""
    if len(centers) == 0:
        return np.empty(0, dtype=int)
    band = max(2.0, 4.0 * float(np.median(radii)))
    row = np.floor(centers[:, 1] / band).astype(int)
    x = np.where(row % 2 == 0, centers[:, 0], -centers[:, 0])
    return np.lexsort((x, row))


def stipple_zones(gray: np.ndarray, mask: np.ndarray, zone: dict, rest: dict,
                  no_overlap: bool = True, gap: float = 0.0) -> tuple[Stipples, Stipples]:
    """Points en deux niveaux de détail : l'encre de l'image est partagée selon
    `mask` (1 : zone de détail, 0 : reste). `zone` et `rest` sont les réglages
    de `stipple` (n_points, iterations, gamma, r_min, r_max, method, seed) de
    chaque part ; n_points est le nombre de points qu'aurait toute l'image avec
    ces réglages, chaque part en reçoit selon sa part d'encre."""
    g = np.asarray(gray, np.float32)
    if g.ndim == 3:
        g = cv2.cvtColor(g.astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    dark = 255.0 - g
    m = np.clip(np.asarray(mask, np.float32), 0, 1)
    g8 = np.clip(g, 0, 255).astype(np.uint8)
    empty = Stipples(np.empty((0, 2)), np.empty(0), np.empty(0))
    out = []
    for kw, wgt in ((zone, m), (rest, 1 - m)):
        dm = density_map(g8, kw.get("gamma", 1.0))
        share = float((dm * wgt).sum()) / max(float(dm.sum()), 1e-9)
        n = int(round(int(kw.get("n_points", 0)) * share))
        if n <= 0:
            out.append(empty)
            continue
        out.append(stipple((255.0 - dark * wgt).astype(np.uint8),
                           **dict(kw, n_points=n, no_overlap=False)))
    zs, rs = out
    if no_overlap and len(zs.centers) + len(rs.centers) > 1:
        pts = np.vstack([zs.centers, rs.centers])
        dist, _ = cKDTree(pts).query(pts, k=2)
        lim = np.maximum(dist[:, 1] / 2 - gap / 2, 0.25)
        k = len(zs.centers)
        zs = Stipples(zs.centers, np.minimum(zs.radii, lim[:k]), zs.density)
        rs = Stipples(rs.centers, np.minimum(rs.radii, lim[k:]), rs.density)
    return zs, rs


# --------------------------------------------------------------------------
# Parcours du voyageur de commerce (TSP) : un seul trait continu
# --------------------------------------------------------------------------

def hilbert_order(points: np.ndarray) -> np.ndarray:
    """Ordre des points le long d'une courbe de Hilbert (bon point de départ)."""
    if len(points) < 2:
        return np.arange(len(points))
    lo = points.min(0)
    span = max(float((points.max(0) - lo).max()), 1e-9)
    order_bits = 16
    n = 1 << order_bits
    x = ((points[:, 0] - lo[0]) / span * (n - 1)).astype(np.int64)
    y = ((points[:, 1] - lo[1]) / span * (n - 1)).astype(np.int64)
    d = np.zeros(len(points), np.int64)
    s_ = n >> 1
    while s_ > 0:
        rx = (x & s_) > 0
        ry = (y & s_) > 0
        d += s_ * s_ * ((3 * rx) ^ ry)
        # rotation du quadrant
        flip = ~ry
        swap_x = np.where(flip & rx, s_ - 1 - x, x)
        swap_y = np.where(flip & rx, s_ - 1 - y, y)
        x = np.where(flip, swap_y, x)
        y = np.where(flip, swap_x, y)
        s_ >>= 1
    return np.argsort(d, kind="stable")


def greedy_tour(points: np.ndarray, neighbours: int = 10) -> np.ndarray:
    """Tournée de départ « greedy edge » : on prend les arêtes les plus courtes
    d'abord (entre voisins proches), sans dépasser deux arêtes par point ni
    fermer de boucle ; les morceaux sont ensuite reliés bout à bout au plus près.
    ~15–20 % au-dessus de l'optimum, bien mieux qu'une courbe de Hilbert."""
    n = len(points)
    if n < 4:
        return np.arange(n)
    k = min(neighbours, n - 1)
    dist, nb = cKDTree(points).query(points, k=k + 1)
    i = np.repeat(np.arange(n), k)
    j = nb[:, 1:].ravel()
    dd = dist[:, 1:].ravel()
    keep = i < j
    i, j, dd = i[keep], j[keep], dd[keep]
    order = np.argsort(dd, kind="stable")
    deg = np.zeros(n, np.int8)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    adj = [[] for _ in range(n)]
    for e in order.tolist():
        u, v = int(i[e]), int(j[e])
        if deg[u] >= 2 or deg[v] >= 2:
            continue
        ru, rv = find(u), find(v)
        if ru == rv:
            continue
        parent[ru] = rv
        deg[u] += 1
        deg[v] += 1
        adj[u].append(v)
        adj[v].append(u)
    # morceaux (chemins) : on les parcourt puis on les enchaîne au plus près
    seen = np.zeros(n, bool)
    frags = []
    for start in range(n):
        if seen[start] or deg[start] == 2:
            continue
        path, prev, cur = [], -1, start
        while True:
            path.append(cur)
            seen[cur] = True
            nxt = [x for x in adj[cur] if x != prev]
            if not nxt:
                break
            prev, cur = cur, nxt[0]
        frags.append(path)
    ends = np.array([[f[0], f[-1]] for f in frags])
    alive = np.ones(len(frags), bool)
    tree = cKDTree(points[ends.ravel()])
    tour = list(frags[0])
    alive[0] = False
    left = len(frags) - 1
    while left:
        q = points[tour[-1]]
        kk = 8
        while True:
            _, idx = tree.query(q, k=min(kk, 2 * len(frags)))
            idx = np.atleast_1d(idx)
            cand = [x for x in idx if alive[x // 2]]
            if cand or kk >= 2 * len(frags):
                break
            kk *= 4
        if not cand:
            cand = [int(np.flatnonzero(np.repeat(alive, 2))[0])]
        x = int(cand[0])
        f = frags[x // 2]
        tour.extend(f if x % 2 == 0 else f[::-1])
        alive[x // 2] = False
        left -= 1
    return np.asarray(tour, np.int64)


def two_opt(points: np.ndarray, tour: np.ndarray, neighbours: int = 10,
            time_limit: float = 5.0) -> np.ndarray:
    """Améliore une tournée (fermée) par 2-opt et Or-opt avec listes de voisins.

    2-opt : quand deux arêtes a→b et c→d sont plus longues que a→c et b→d (elles
    se croisent souvent), on inverse le tronçon b…c. Or-opt : un petit groupe
    de 1 à 3 points est déplacé entre deux autres points plus proches. Seuls les
    voisins proches sont essayés, et un point qui n'a rien donné n'est revu que
    si l'on a touché à ses voisins (« don't look bits »)."""
    import time
    n = len(tour)
    if n < 8:
        return np.asarray(tour)
    k = min(neighbours, n - 1)
    _, nb = cKDTree(points).query(points, k=k + 1)
    nb = nb[:, 1:].tolist()
    P = points.tolist()
    tour = np.asarray(tour, np.int64).copy()
    pos = np.empty(n, np.int64)
    pos[tour] = np.arange(n)
    queue = tour[::-1].tolist()
    queued = np.ones(n, bool)
    t_end = time.monotonic() + time_limit

    def dist(i, j):
        pi, pj = P[i], P[j]
        return math.hypot(pi[0] - pj[0], pi[1] - pj[1])

    def reverse(i, j):
        """Inverse tour[i..j] (positions, circulaire) par le côté le plus court."""
        inner = (j - i) % n + 1
        if inner * 2 > n:
            i, j = (j + 1) % n, (i - 1) % n
            inner = n - inner
        if inner <= 1:
            return
        if i + inner <= n:
            seg = tour[i:i + inner][::-1].copy()
            tour[i:i + inner] = seg
            pos[seg] = np.arange(i, i + inner)
        else:
            idx = (i + np.arange(inner)) % n
            seg = tour[idx][::-1]
            tour[idx] = seg
            pos[seg] = idx

    def push(*vs):
        for v in vs:
            if not queued[v]:
                queued[v] = True
                queue.append(v)

    def try_2opt(a):
        pa = int(pos[a])
        for direction in (1, -1):
            b = int(tour[(pa + direction) % n])
            dab = dist(a, b)
            for c in nb[a]:
                dac = dist(a, c)
                if dac >= dab:
                    break
                pc = int(pos[c])
                d = int(tour[(pc + direction) % n])
                if d == a or c == b:
                    continue
                if dac + dist(b, d) - dab - dist(c, d) < -1e-9:
                    if direction == 1:
                        reverse((pa + 1) % n, pc)
                    else:
                        reverse(pc, (pa - 1) % n)
                    push(a, b, c, d)
                    return True
        return False

    def try_oropt(a):
        nonlocal tour
        pa = int(pos[a])
        for L in (1, 2, 3):
            if L + 3 > n:
                break
            seg_pos = [(pa + t) % n for t in range(L)]
            seg = [int(tour[q]) for q in seg_pos]
            p_ = int(tour[(pa - 1) % n])
            nx = int(tour[(pa + L) % n])
            gain = dist(p_, seg[0]) + dist(seg[-1], nx) - dist(p_, nx)
            if gain <= 1e-9:
                continue
            best = None
            for end, other in ((seg[0], seg[-1]), (seg[-1], seg[0])):
                for c in nb[end]:
                    if c in seg:
                        continue
                    dc = dist(c, end)
                    if dc >= gain:
                        break
                    pc = int(pos[c])
                    for e in (int(tour[(pc + 1) % n]), int(tour[(pc - 1) % n])):
                        if e in seg:
                            continue
                        cost = dc + dist(e, other) - dist(c, e)
                        if cost < gain - 1e-9 and (best is None or cost < best[0]):
                            best = (cost, c, e, end)
            if best is None:
                continue
            _, c, e, end = best
            # retire le groupe puis l'insère entre c et e (c touche `end`)
            rest = np.delete(tour, seg_pos)
            pr = np.empty(n, np.int64)
            pr[rest] = np.arange(len(rest))
            pc, pe = int(pr[c]), int(pr[e])
            m = len(rest)
            if (pc + 1) % m == pe:              # c puis e : on insère après c
                ins = seg if end == seg[0] else seg[::-1]
                at = pc + 1
            else:                               # e puis c : on insère après e
                ins = seg[::-1] if end == seg[0] else seg
                at = pe + 1
            tour = np.concatenate([rest[:at], np.asarray(ins, np.int64), rest[at:]])
            pos[tour] = np.arange(n)
            push(p_, nx, c, e, *seg)
            return True
        return False

    steps = 0
    while queue:
        steps += 1
        if steps % 128 == 0 and time.monotonic() > t_end:
            break
        a = queue.pop()
        queued[a] = False
        if try_2opt(a) or try_oropt(a):
            continue
    return tour


def tsp_path(points: np.ndarray, time_limit: float = 5.0) -> np.ndarray:
    """Ordre de visite court de tous les points : arêtes gloutonnes puis 2-opt
    et Or-opt,
    et la tournée est ouverte à sa plus longue arête (un trait, pas une boucle)."""
    n = len(points)
    if n < 3:
        return np.arange(n)
    tour = two_opt(points, greedy_tour(points), time_limit=time_limit)
    seg = np.hypot(*(points[np.roll(tour, -1)] - points[tour]).T)
    cut = int(np.argmax(seg))
    return np.roll(tour, -(cut + 1))


def path_length(points: np.ndarray, order: np.ndarray) -> float:
    q = points[order]
    return float(np.hypot(*np.diff(q, axis=0).T).sum())


def chaikin(line: np.ndarray, passes: int) -> np.ndarray:
    """Arrondit une ligne brisée (coupe des coins de Chaikin), extrémités gardées."""
    for _ in range(max(0, passes)):
        if len(line) < 3:
            break
        a, b = line[:-1], line[1:]
        q, r = 0.75 * a + 0.25 * b, 0.25 * a + 0.75 * b
        mid = np.empty((2 * len(a), 2))
        mid[0::2], mid[1::2] = q, r
        line = np.vstack([line[:1], mid[1:-1], line[-1:]])
    return line


# --------------------------------------------------------------------------
# Voronoï et triangulation de Delaunay à partir des mêmes points
# --------------------------------------------------------------------------

def _merge_segments(segs: list) -> Drawing:
    """Assemble des segments en lignes continues (moins de levers de stylo)."""
    if not segs:
        return []
    import shapely
    ml = shapely.line_merge(shapely.MultiLineString([np.asarray(s_) for s_ in segs]))
    geoms = getattr(ml, "geoms", [ml])
    return [np.asarray(g.coords) for g in geoms if len(g.coords) > 1]


def _voronoi_regions(centers: np.ndarray, w: float, h: float):
    """Cellules de Voronoï (polygones shapely) découpées au rectangle de l'image."""
    import shapely
    from shapely.geometry import MultiPoint, box
    rect = box(0, 0, w, h)
    cells = shapely.voronoi_polygons(MultiPoint(centers), extend_to=rect)
    out = []
    for poly in cells.geoms:
        c = poly.intersection(rect)
        if not c.is_empty:
            out.append(c)
    return out


def voronoi_edges(centers: np.ndarray, w: float, h: float) -> Drawing:
    """Arêtes du diagramme de Voronoï (chaque arête une seule fois)."""
    import shapely
    if len(centers) < 3:
        return []
    cells = _voronoi_regions(centers, w, h)
    edges = shapely.voronoi_polygons(shapely.MultiPoint(centers), only_edges=True,
                                     extend_to=shapely.box(0, 0, w, h))
    edges = edges.intersection(shapely.box(0, 0, w, h))
    segs = [np.asarray(g.coords) for g in getattr(edges, "geoms", [edges])
            if hasattr(g, "coords") and len(g.coords) > 1]
    # bord de l'image : le contour du rectangle ferme les cellules
    del cells
    segs.append(np.array([[0, 0], [w, 0], [w, h], [0, h], [0, 0]], float))
    return _merge_segments(segs)


def voronoi_cells(centers: np.ndarray, w: float, h: float, inset: float,
                  fill: str = "empty", hatch_spacing: float = 2.0,
                  hatch_angle: float = 45.0, max_size: float = 0.0) -> Drawing:
    """Cellules de Voronoï séparées : chaque cellule rétrécie de `inset` (px),
    vide ou hachurée. `max_size` : ignore les cellules plus larges (0 = toutes)."""
    if len(centers) < 3:
        return []
    out: Drawing = []
    for cell in _voronoi_regions(centers, w, h):
        if max_size > 0:
            x0, y0, x1, y1 = cell.bounds
            if max(x1 - x0, y1 - y0) > max_size:
                continue
        g = cell.buffer(-inset, join_style="mitre") if inset > 0 else cell
        for poly in getattr(g, "geoms", [g]):
            if poly.is_empty or poly.geom_type != "Polygon":
                continue
            ring = np.asarray(poly.exterior.coords)
            if len(ring) < 4:
                continue
            if fill == "hatched":
                zz = hatch_polygon(ring[:-1], hatch_spacing, hatch_angle)
                if len(zz):
                    start = int(np.argmin(np.hypot(*(ring[:-1] - zz[0]).T)))
                    r2 = np.roll(ring[:-1], -start, axis=0)
                    out.append(np.vstack([r2, r2[:1], zz]))
                    continue
            out.append(ring)
    return out


def delaunay_edges(centers: np.ndarray, max_edge: float = 0.0) -> Drawing:
    """Arêtes de la triangulation de Delaunay (chaque arête une fois). Les arêtes
    plus longues que `max_edge` (px, 0 = toutes) sont retirées : pas de grands
    triangles dans les zones claires."""
    from scipy.spatial import Delaunay
    if len(centers) < 3:
        return []
    tri = Delaunay(centers)
    e = np.vstack([tri.simplices[:, [0, 1]], tri.simplices[:, [1, 2]],
                   tri.simplices[:, [2, 0]]])
    e = np.unique(np.sort(e, axis=1), axis=0)
    if max_edge > 0:
        L = np.hypot(*(centers[e[:, 0]] - centers[e[:, 1]]).T)
        e = e[L <= max_edge]
    return _merge_segments([centers[[i, j]] for i, j in e])


RENDERS = ("circle", "square", "triangle", "tsp", "voronoi", "cells", "delaunay")


def stipple_image(gray: np.ndarray, frame: int = FRAME, fill: str = "empty",
                  hatch_spacing: float = 2.0, hatch_angle: float = 45.0,
                  pen: float = 0.0, shape: str = "circle", rotation: float = 0.0,
                  random_rotation: bool = False, seed: int = 0, tsp_time: float = 0.0,
                  tsp_smooth: int = 0, cell_inset: float = 0.0, max_edge: float = 0.0,
                  zone_mask: np.ndarray | None = None, rest: dict | None = None,
                  **kw) -> tuple[Drawing, Stipples]:
    """Tout-en-un : points + rendu, centrés dans le cadre de travail.

    shape : "circle", "square", "triangle" (formes à chaque point), "tsp" (un
    seul trait continu qui passe par tous les points), "voronoi" (arêtes des
    cellules), "cells" (cellules séparées, rétrécies de `cell_inset`) ou
    "delaunay" (triangulation, arêtes ≤ `max_edge`).
    tsp_time : secondes d'optimisation du parcours (formes : ordre de tracé)."""
    if shape not in RENDERS:
        raise ValueError(f"Rendu inconnu : {shape} (choix : {', '.join(RENDERS)})")
    h, w = gray.shape[:2]
    off = np.array(((frame - w) // 2, (frame - h) // 2), float)
    parts = None
    if zone_mask is None:
        st = stipple(gray, gap=pen, seed=seed, **kw)
    else:
        rest = dict(rest or {})
        render_rest = {k: rest.pop(k) for k in ("rotation", "hatch_spacing", "hatch_angle")
                       if k in rest}
        no_ov = kw.pop("no_overlap", True)
        zkw = dict(kw, seed=seed)
        rkw = dict(kw, seed=seed + 7919, **rest)
        zs, rs = stipple_zones(gray, zone_mask, zkw, rkw, no_overlap=no_ov, gap=pen)
        st = Stipples(np.vstack([zs.centers, rs.centers]),
                      np.concatenate([zs.radii, rs.radii]),
                      np.concatenate([zs.density, rs.density]))
        parts = (zs, rs, render_rest)
    c = st.centers
    if shape == "tsp":
        if len(c) < 2:
            return [], st
        line = chaikin(c[tsp_path(c, max(tsp_time, 0.5))], tsp_smooth)
        return [line + off], st
    if shape == "voronoi":
        return [p + off for p in voronoi_edges(c, w, h)], st
    if shape == "cells":
        # cellules toujours vides : hachées, elles couvriraient toute l'image
        return [p + off for p in voronoi_cells(c, w, h, cell_inset, "empty",
                                               max_size=max_edge)], st
    if shape == "delaunay":
        return [p + off for p in delaunay_edges(c, max_edge)], st
    if parts is not None:
        # formes : chaque part avec ses propres rotation et hachures
        zs, rs, rr = parts
        d = stipple_drawing(zs, fill, hatch_spacing, hatch_angle, pen, tuple(off), shape,
                            rotation, random_rotation, seed, tsp_time) if len(zs.centers) \
            else []
        if len(rs.centers):
            d += stipple_drawing(rs, fill, rr.get("hatch_spacing", hatch_spacing),
                                 rr.get("hatch_angle", hatch_angle), pen, tuple(off), shape,
                                 rr.get("rotation", rotation), random_rotation, seed + 1,
                                 tsp_time)
        return d, st
    return stipple_drawing(st, fill, hatch_spacing, hatch_angle, pen, tuple(off), shape,
                           rotation, random_rotation, seed, tsp_time), st

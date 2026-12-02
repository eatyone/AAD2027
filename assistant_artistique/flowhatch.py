"""Hachures « en flux » : des lignes qui suivent des guides tracés à la main.

L'utilisateur dessine dans une surface une ou plusieurs courbes directrices
(lissées en splines). Elles définissent en tout point une direction : celle du
guide le plus proche, mélangée en douceur entre plusieurs guides. Les hachures
sont tracées *perpendiculairement* à cette direction (elles traversent les
guides à angle droit), ou parallèlement si on le demande.

Les lignes sont des lignes de courant espacées régulièrement (méthode de
Jobard et Lefer) : chaque ligne part d'un point graine, avance dans le champ
dans les deux sens et s'arrête au bord de la surface ou quand elle s'approche
trop d'une ligne déjà tracée ; de nouvelles graines sont posées de part et
d'autre de chaque ligne, à l'écart voulu. L'écart reste ainsi à peu près
constant même quand les lignes s'évasent ou se resserrent.

Toutes les coordonnées sont en mm sur la feuille ; la surface est un masque
de pixels de `res` mm (celui des hachures ordinaires).
"""
from __future__ import annotations

import math
from collections import deque

import numpy as np

Drawing = list


# ------------------------------------------------------------------ guides
def smooth_guide(points, spacing: float = 1.0) -> np.ndarray:
    """Spline lissée passant près des points d'un tracé à main levée,
    rééchantillonnée régulièrement (environ tous les `spacing` mm)."""
    p = np.asarray(points, float)
    if len(p) < 2:
        return p
    keep = np.r_[True, np.hypot(*np.diff(p, axis=0).T) > 1e-6]
    p = p[keep]
    length = float(np.hypot(*np.diff(p, axis=0).T).sum())
    if len(p) < 2 or length < 1e-6:
        return p[:1]
    n = max(2, int(math.ceil(length / max(spacing, 0.05))) + 1)
    if len(p) >= 4:
        try:
            from scipy.interpolate import splprep, splev
            # lissage : environ 1/3 mm d'écart toléré par point du tracé
            s = len(p) * (0.35 ** 2)
            tck, _ = splprep([p[:, 0], p[:, 1]], s=s, k=min(3, len(p) - 1))
            x, y = splev(np.linspace(0, 1, n), tck)
            return np.column_stack([x, y])
        except Exception:  # noqa: BLE001
            pass
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    t = np.linspace(0, d[-1], n)
    return np.column_stack([np.interp(t, d, p[:, 0]), np.interp(t, d, p[:, 1])])


def center_guide(g: np.ndarray, labels: np.ndarray, res: float, max_mm: float = 150.0,
                 passes: int = 3) -> np.ndarray:
    """Recentre un guide à mi-chemin entre les deux bords de la surface qu'il
    traverse (ligne médiane d'une forme allongée : un trait de lettre, une
    branche…). En chaque point, on cherche le bord de part et d'autre, perpendi-
    culairement au guide, et on déplace le point au milieu ; les déplacements
    sont lissés le long du guide, et l'opération est répétée quelques fois."""
    from scipy.ndimage import gaussian_filter1d
    g = np.asarray(g, float)
    if len(g) < 3:
        return g
    h, w = labels.shape
    steps = np.arange(1, int(max_mm / (res / 2)) + 1) * (res / 2)

    def lab_at(pts):
        ix = np.round(pts[..., 0] / res).astype(int)
        iy = np.round(pts[..., 1] / res).astype(int)
        out = np.zeros(ix.shape, labels.dtype)
        ok = (ix >= 0) & (ix < w) & (iy >= 0) & (iy < h)
        out[ok] = labels[iy[ok], ix[ok]]
        return out

    import cv2
    from scipy.ndimage import distance_transform_edt
    labs0 = lab_at(g)
    if not (labs0 > 0).any():
        return g
    # la forme visée : celle où passe la plus grande partie du guide ; les points
    # tombés dehors (sur un trait, à côté) y sont ramenés au plus près
    vals, counts = np.unique(labs0[labs0 > 0], return_counts=True)
    target = int(vals[np.argmax(counts)])
    ys, xs = np.nonzero(labels == target)
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    gx0 = min(x0, int(np.floor(g[:, 0].min() / res)) - 2)
    gy0 = min(y0, int(np.floor(g[:, 1].min() / res)) - 2)
    gx1 = max(x1, int(np.ceil(g[:, 0].max() / res)) + 3)
    gy1 = max(y1, int(np.ceil(g[:, 1].max() / res)) + 3)
    gx0, gy0 = max(gx0, 0), max(gy0, 0)
    gx1, gy1 = min(gx1, w), min(gy1, h)
    off = labs0 != target
    if off.any():
        sub = labels[gy0:gy1, gx0:gx1] != target
        _, (iy, ix) = distance_transform_edt(sub, return_indices=True)
        jx = np.clip(np.round(g[off, 0] / res).astype(int) - gx0, 0, gx1 - gx0 - 1)
        jy = np.clip(np.round(g[off, 1] / res).astype(int) - gy0, 0, gy1 - gy0 - 1)
        g = g.copy()
        g[off] = np.c_[ix[jy, jx] + gx0, iy[jy, jx] + gy0] * res
        g = smooth_guide(g, max(res * 5, 0.5)) if len(g) > 3 else g
        if len(g) < 3:
            return g
    # carte des distances au bord de la forme (cadrée autour)
    dts = {}
    sub = (labels[max(y0 - 1, 0):y1 + 1, max(x0 - 1, 0):x1 + 1] == target).astype(np.uint8)
    dts[target] = (cv2.distanceTransform(sub, cv2.DIST_L2, 5), max(x0 - 1, 0), max(y0 - 1, 0))
    for k in range(passes):
        tan = np.gradient(g, axis=0)
        tan /= np.maximum(np.hypot(*tan.T), 1e-12)[:, None]
        nrm = np.c_[-tan[:, 1], tan[:, 0]]
        lab = lab_at(g)
        dist = []
        for sgn in (1, -1):
            ray = g[:, None, :] + sgn * nrm[:, None, :] * steps[None, :, None]
            diff = lab_at(ray) != lab[:, None]                     # sorti de la surface
            hit = diff.any(axis=1)
            first = np.where(hit, diff.argmax(axis=1), -1)
            dist.append(np.where(hit, steps[np.maximum(first, 0)], np.nan))
        shift = (dist[0] - dist[1]) / 2
        # affinage : sur la même perpendiculaire, le point le plus loin des bords
        # (crête de la carte des distances) est le vrai milieu, même dans un virage
        if dts is not None:
            span = np.nan_to_num(np.fmax(dist[0], dist[1]), nan=0.0)
            for i in np.nonzero((lab == target) & np.isfinite(shift))[0]:
                dt = dts.get(int(lab[i]))
                if dt is None:
                    continue
                arr, ox, oy = dt
                ts = np.arange(-dist[1][i], dist[0][i] + res / 4, res / 2)
                q = g[i] + nrm[i] * ts[:, None]
                jx = np.round(q[:, 0] / res).astype(int) - ox
                jy = np.round(q[:, 1] / res).astype(int) - oy
                ok = (jx >= 0) & (jx < arr.shape[1]) & (jy >= 0) & (jy < arr.shape[0])
                if ok.sum() < 2 or span[i] <= 0:
                    continue
                v = np.full(len(ts), -1.0)
                v[ok] = arr[jy[ok], jx[ok]]
                best = np.flatnonzero(v >= v.max() - res / 2)     # plateau : son milieu
                shift[i] = ts[best].mean()
        valid = (lab == target) & np.isfinite(shift)
        if not valid.any():
            break
        # points sans mesure : interpolés entre leurs voisins
        idx = np.arange(len(g))
        shift = np.interp(idx, idx[valid], shift[valid])
        shift = gaussian_filter1d(shift, max(1.0, len(g) / 40), mode="nearest")
        g = g + nrm * shift[:, None]
    return g


def _guide_samples(guides, step: float):
    """Points des guides et leur direction (angle doublé : un guide n'a pas de
    sens, seule sa direction compte)."""
    pts, c2, s2 = [], [], []
    for g in guides:
        g = np.asarray(g, float)
        if len(g) < 2:
            continue
        d = np.r_[0, np.cumsum(np.hypot(*np.diff(g, axis=0).T))]
        if d[-1] <= 1e-9:
            continue
        t = np.arange(0, d[-1] + step / 2, step)
        x, y = np.interp(t, d, g[:, 0]), np.interp(t, d, g[:, 1])
        q = np.column_stack([x, y])
        tan = np.gradient(q, axis=0) if len(q) > 1 else np.diff(g[:2], axis=0)
        a = np.arctan2(tan[:, 1], tan[:, 0])
        pts.append(q)
        c2.append(np.cos(2 * a))
        s2.append(np.sin(2 * a))
    if not pts:
        return None
    return np.vstack(pts), np.concatenate(c2), np.concatenate(s2)


class GuideField:
    """Direction des hachures en tout point, précalculée sur une grille."""

    def __init__(self, guides, bounds, cell: float, perpendicular: bool = True,
                 falloff: float = 2.0):
        x0, y0, x1, y1 = bounds
        self.cell = cell
        self.x0, self.y0 = x0, y0
        self.nx = max(2, int(math.ceil((x1 - x0) / cell)) + 2)
        self.ny = max(2, int(math.ceil((y1 - y0) / cell)) + 2)
        smp = _guide_samples(guides, max(cell / 2, 0.2))
        if smp is None:
            raise ValueError("Aucun guide.")
        P, C, S = smp
        gx, gy = np.meshgrid(x0 + np.arange(self.nx) * cell, y0 + np.arange(self.ny) * cell)
        G = np.column_stack([gx.ravel(), gy.ravel()])
        cc = np.zeros(len(G))
        ss = np.zeros(len(G))
        # mélange pondéré par l'inverse de la distance (par paquets : mémoire)
        eps = (cell * 0.5) ** 2
        for i in range(0, len(G), 4096):
            d2 = ((G[i:i + 4096, None, :] - P[None, :, :]) ** 2).sum(-1)
            w = 1.0 / (d2 + eps) ** falloff
            cc[i:i + 4096] = w @ C
            ss[i:i + 4096] = w @ S
        ang = 0.5 * np.arctan2(ss, cc)                  # direction des guides
        if perpendicular:
            ang = ang + math.pi / 2
        self.ux = np.cos(ang).reshape(self.ny, self.nx)
        self.uy = np.sin(ang).reshape(self.ny, self.nx)

    def at(self, x: float, y: float):
        """Direction (vecteur unitaire, au signe près) en (x, y), interpolée."""
        fx = (x - self.x0) / self.cell
        fy = (y - self.y0) / self.cell
        i = min(max(int(fx), 0), self.nx - 2)
        j = min(max(int(fy), 0), self.ny - 2)
        tx, ty = min(max(fx - i, 0.0), 1.0), min(max(fy - j, 0.0), 1.0)
        ux, uy = self.ux, self.uy
        # les quatre directions sont alignées sur la première avant le mélange
        ax, ay = ux[j, i], uy[j, i]
        acc_x = acc_y = 0.0
        for (jj, ii, w) in ((j, i, (1 - tx) * (1 - ty)), (j, i + 1, tx * (1 - ty)),
                            (j + 1, i, (1 - tx) * ty), (j + 1, i + 1, tx * ty)):
            vx, vy = ux[jj, ii], uy[jj, ii]
            if vx * ax + vy * ay < 0:
                vx, vy = -vx, -vy
            acc_x += w * vx
            acc_y += w * vy
        n = math.hypot(acc_x, acc_y)
        if n < 1e-9:
            return ax, ay
        return acc_x / n, acc_y / n


# ------------------------------------------------------------------ lignes
def flow_hatch_mask(mask: np.ndarray, res: float, guides, spacing: float,
                    perpendicular: bool = True, min_length: float | None = None,
                    max_points: int = 400_000, connect: bool = True) -> Drawing:
    """Hachures en flux dans `mask` (pixels de `res` mm), guidées par `guides`
    (courbes en mm). Écart entre les lignes : `spacing` mm. Avec `connect`, les
    lignes voisines sont reliées bout à bout par de petites courbes qui restent
    dans la surface : un trait presque continu, sans lever le stylo."""
    ys, xs = np.nonzero(mask)
    guides = [np.asarray(g, float) for g in guides if len(g) >= 2]
    if len(xs) == 0 or spacing <= 0 or not guides:
        return []
    h, w = mask.shape
    x0, x1 = xs.min() * res - spacing, (xs.max() + 1) * res + spacing
    y0, y1 = ys.min() * res - spacing, (ys.max() + 1) * res + spacing
    dsep = float(spacing)
    dtest = 0.6 * dsep
    step = max(min(dsep * 0.4, 1.0), res * 0.75)
    lag = int(math.ceil(1.5 * dtest / step)) + 1     # points récents ignorés (sa propre ligne)
    min_length = 2 * dsep if min_length is None else min_length
    field = GuideField(guides, (x0, y0, x1, y1), max(dsep, 1.5 * res, 0.5), perpendicular)
    m = mask.astype(bool)

    def inside(x, y):
        ix, iy = int(x / res), int(y / res)
        return 0 <= ix < w and 0 <= iy < h and m[iy, ix]

    # grille d'occupation : points des lignes déjà tracées
    cs = dsep
    gw = int(math.ceil((x1 - x0) / cs)) + 2
    grid: dict[int, list] = {}

    def key(x, y):
        return int((y - y0) / cs) * gw + int((x - x0) / cs)

    def near(x, y, d, g=None):
        g = grid if g is None else g
        kx, ky = int((x - x0) / cs), int((y - y0) / cs)
        d2 = d * d
        for jy in (ky - 1, ky, ky + 1):
            for jx in (kx - 1, kx, kx + 1):
                for (px, py) in g.get(jy * gw + jx, ()):
                    if (px - x) ** 2 + (py - y) ** 2 < d2:
                        return True
        return False

    budget = [max_points]

    def trace(sx, sy, sign):
        """Avance depuis la graine dans un sens ; s'arrête au bord, près d'une
        autre ligne, ou si la ligne se referme sur elle-même."""
        out = []
        x, y = sx, sy
        dx, dy = field.at(x, y)
        dx, dy = dx * sign, dy * sign
        own: dict = {}                          # points de la ligne (sauf les derniers)
        recent: deque = deque()
        for _ in range(20000):
            if budget[0] <= 0:
                break
            # Runge-Kutta 2, direction gardée dans le même sens
            mx, my = x + dx * step / 2, y + dy * step / 2
            ex, ey = field.at(mx, my)
            if ex * dx + ey * dy < 0:
                ex, ey = -ex, -ey
            nx, ny = x + ex * step, y + ey * step
            if not inside(nx, ny) or near(nx, ny, dtest):
                break
            # retour sur soi-même (spirale autour d'un point singulier)
            if own and near(nx, ny, dtest, own):
                break
            fx, fy = field.at(nx, ny)
            if fx * ex + fy * ey < 0:
                fx, fy = -fx, -fy
            x, y, dx, dy = nx, ny, fx, fy
            out.append((x, y))
            recent.append((x, y))
            if len(recent) > lag:
                px, py = recent.popleft()
                own.setdefault(key(px, py), []).append((px, py))
            budget[0] -= 1
        return out

    lines: Drawing = []
    queue: deque = deque()

    def add_line(sx, sy):
        if not inside(sx, sy) or near(sx, sy, dsep * 0.9):
            return
        back = trace(sx, sy, -1)
        fwd = trace(sx, sy, +1)
        pts = back[::-1] + [(sx, sy)] + fwd
        if len(pts) < 2:
            return
        arr = np.asarray(pts)
        if np.hypot(*np.diff(arr, axis=0).T).sum() < min_length:
            return
        for (px, py) in pts:
            grid.setdefault(key(px, py), []).append((px, py))
        lines.append(arr)
        queue.append(arr)

    # graines de départ : le long des guides, à l'écart voulu (les hachures
    # traversent ainsi chaque guide régulièrement)
    for g in guides:
        d = np.r_[0, np.cumsum(np.hypot(*np.diff(g, axis=0).T))]
        for t in np.arange(0, d[-1] + 1e-9, dsep):
            add_line(float(np.interp(t, d, g[:, 0])), float(np.interp(t, d, g[:, 1])))
    if not lines:                                   # guides hors de la surface
        for _ in range(200):
            k = np.random.default_rng(len(xs)).integers(len(xs))
            add_line((xs[k] + 0.5) * res, (ys[k] + 0.5) * res)
            if lines:
                break

    # puis de proche en proche, de part et d'autre de chaque ligne
    def grow():
        while queue and budget[0] > 0:
            arr = queue.popleft()
            seg = np.hypot(*np.diff(arr, axis=0).T)
            d = np.r_[0, np.cumsum(seg)]
            for t in np.arange(dsep / 2, d[-1], dsep / 2):
                i = min(int(np.searchsorted(d, t)), len(arr) - 1)
                a, b = arr[max(i - 1, 0)], arr[i]
                tx, ty = b - a
                n = math.hypot(tx, ty)
                if n < 1e-9:
                    continue
                px, py = float(np.interp(t, d, arr[:, 0])), float(np.interp(t, d, arr[:, 1]))
                for sgn in (1, -1):
                    add_line(px - sgn * ty / n * dsep, py + sgn * tx / n * dsep)
    grow()
    # zones restées vides (séparées par un rétrécissement) : nouvelles graines
    free = m.copy()
    for arr in lines:
        for (px, py) in arr[:: max(1, int(dsep / step / 2))]:
            ix, iy = int(px / res), int(py / res)
            r = max(1, int(dsep / res))
            free[max(iy - r, 0):iy + r + 1, max(ix - r, 0):ix + r + 1] = False
    fy, fx = np.nonzero(free)
    if len(fx):
        order = np.random.default_rng(7).permutation(len(fx))[:400]
        for k in order:
            add_line((fx[k] + 0.5) * res, (fy[k] + 0.5) * res)
            grow()
    if connect and len(lines) > 1:
        lines = chain_lines(lines, mask, res, dsep)
    # points superflus retirés (lignes presque droites entre deux virages)
    import cv2
    out = []
    for arr in lines:
        q = cv2.approxPolyDP(arr.astype(np.float32).reshape(-1, 1, 2), 0.02, False)
        out.append(q.reshape(-1, 2).astype(float))
    return out


# ------------------------------------------------------------------ trait continu
def _bezier(a, ta, b, tb, n: int = 12, f: float = 0.5) -> np.ndarray:
    """Petite courbe de raccord de `a` (en partant dans la direction ta) à `b`
    (en arrivant dans la direction tb) ; `f` : ampleur de l'arrondi (0 : droit)."""
    d = float(np.hypot(*(b - a)))
    k = f * d
    p1, p2 = a + ta * k, b - tb * k
    t = np.linspace(0, 1, n)[:, None]
    return ((1 - t) ** 3) * a + 3 * ((1 - t) ** 2) * t * p1 + 3 * (1 - t) * t * t * p2 \
        + (t ** 3) * b


def chain_lines(lines: Drawing, mask: np.ndarray, res: float, dsep: float) -> Drawing:
    """Relie les hachures bout à bout (de proche en proche) quand un raccord
    court et arrondi reste dans la surface : on obtient quelques longs traits
    fluides au lieu de centaines de traits séparés."""
    import cv2
    from scipy.spatial import cKDTree
    h, w = mask.shape
    ok = cv2.dilate(mask.astype(np.uint8), np.ones((3, 3), np.uint8),
                    iterations=max(2, int(round(0.25 / res)))) > 0

    def inside(pts):
        ix = np.round(pts[:, 0] / res).astype(int)
        iy = np.round(pts[:, 1] / res).astype(int)
        good = (ix >= 0) & (ix < w) & (iy >= 0) & (iy < h)
        if not good.all():
            return False
        return bool(ok[iy, ix].all())

    def direction(arr, at_end: bool):
        """Direction de sortie au bout (at_end) ou d'entrée au début."""
        q = arr[-min(len(arr), 4):] if at_end else arr[:min(len(arr), 4)]
        v = q[-1] - q[0]
        n = float(np.hypot(*v))
        return v / n if n > 1e-9 else np.zeros(2)

    n = len(lines)
    ends = np.array([l[0] for l in lines] + [l[-1] for l in lines])
    tree = cKDTree(ends)
    used = np.zeros(n, bool)
    maxd = 3.0 * dsep
    out: Drawing = []
    # on commence par la ligne la plus au bord (une extrémité isolée)
    order = np.argsort([-tree.query(l[0], k=2)[0][1] for l in lines])
    for start in order:
        if used[start]:
            continue
        used[start] = True
        path = [lines[start]]
        cur = lines[start]
        while True:
            e = cur[-1]
            te = direction(cur, True)
            best = None
            for d, j in sorted(zip(*tree.query(e, k=min(12, 2 * n),
                                               distance_upper_bound=maxd))):
                if not np.isfinite(d) or j >= 2 * n:
                    break
                li = j % n
                if used[li]:
                    continue
                cand = lines[li] if j < n else lines[li][::-1]
                tb = direction(cand, False)
                # pas de demi-tour brutal : le raccord doit partir et arriver doucement
                m = max(4, int(d / (res * 2)) + 2)
                for f in (0.5, 0.3, 0.15, 0.0):          # le plus arrondi qui reste dedans
                    link = _bezier(e, te, cand[0], tb, m, f)
                    if inside(link):
                        best = (li, cand, link)
                        break
                if best is not None:
                    break
            if best is None:
                break
            li, cand, link = best
            used[li] = True
            path += [link[1:-1], cand]
            cur = cand
        out.append(np.vstack(path))
    return out

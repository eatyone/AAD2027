"""Vectorisations « Sketch » et « Streamlines » (inspirées de DrawingBotV3).

Sketch Lines
------------
Un trait continu (« squiggle ») part du point le plus sombre de l'image, puis
avance segment par segment : à chaque pas, on essaie plusieurs directions et on
garde la plus sombre. Le segment tracé éclaircit l'image sous lui (on « efface »
ce qui a été dessiné), si bien que les traits suivants vont ailleurs. Le trait
s'arrête quand il devient trop long ou trop clair par rapport à son départ ; un
nouveau trait repart alors du point le plus sombre restant. On s'arrête quand
la quantité d'encre voulue (densité) est atteinte.

Streamlines
-----------
Des lignes de courant qui suivent le « sens naturel » de l'image (le long des
contours : champ des tangentes aux bords, calculé avec le tenseur de structure)
et qui s'espacent selon la luminosité : serrées dans le sombre, écartées dans
le clair, sans jamais se toucher (méthode de Jobard et Lefer à espacement
variable).

Toutes les coordonnées sont en pixels du cadre de l'image ; les longueurs
données en mm par l'interface sont converties par l'appelant.
"""
from __future__ import annotations

import math
from collections import deque

import cv2
import numpy as np

Drawing = list


# ===================================================================== Sketch
def zone_mask(shape: tuple[int, int], zones, feather: float = 0.0) -> np.ndarray:
    """Masque 0..1 (H, W) des zones de détail. `zones` : polygones en fractions
    de l'image (x, y entre 0 et 1) ; `feather` : largeur du fondu (px)."""
    h, w = shape[:2]
    m = np.zeros((h, w), np.uint8)
    for z in zones:
        z = np.asarray(z, float)
        if len(z) < 3:
            continue
        pts = np.round(z * (w, h) * 16).astype(np.int32)
        cv2.fillPoly(m, [pts], 255, cv2.LINE_AA, 4)
    out = m.astype(np.float32) / 255.0
    if feather > 0.5 and out.any():
        # fondu centré sur le bord : moitié dedans, moitié dehors
        out = cv2.GaussianBlur(out, (0, 0), feather / 2.5)
    return np.clip(out, 0.0, 1.0)


def sketch_zones(gray: np.ndarray, mask: np.ndarray, zone: dict, rest: dict,
                 progress=None) -> Drawing:
    """Sketch à deux niveaux de détail : l'encre de l'image est partagée selon
    `mask` (1 : zone de détail, 0 : reste) ; chaque part est dessinée avec ses
    propres réglages (`zone`, `rest` : arguments de `sketch_lines`). Dans le
    fondu, les deux tracés se mêlent progressivement, comme une mise au point."""
    g = np.asarray(gray, np.float32)
    if g.ndim == 3:
        g = cv2.cvtColor(g.astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    dark = 255.0 - g
    m = np.asarray(mask, np.float32)
    out: Drawing = []
    if float((m < 1).any()):
        out += sketch_lines(255.0 - dark * (1.0 - m), **rest)
    if float(m.max()) > 0:
        out += sketch_lines(255.0 - dark * m, **zone)
    return out


def surprise_params(rng) -> dict:
    """Réglages de Sketch tirés au hasard dans des styles qui donnent de beaux
    résultats (valeurs en unités de l'interface : mm, %, °)."""
    style = rng.choice(["libre", "hachures", "hachures", "hachures", "geometrique",
                        "griffonne", "tendu"])
    u = rng.uniform
    v = {"sketch_density": round(u(60, 85)), "sketch_deviation": round(u(15, 45)),
         "sketch_erase": round(u(100, 200)), "sketch_angles": rng.choice([9, 13, 13, 17, 24]),
         "sketch_seg_min": round(u(0.3, 1.5), 1), "sketch_seg_max": round(u(5, 12), 1),
         "sketch_squiggle": round(u(60, 200)), "sketch_edges": rng.choice([0, 0, 20, 40]),
         "sketch_start_min": -180, "sketch_start_max": 180, "sketch_delta": 360,
         "sketch_shading": 0}
    if style == "hachures":
        a = round(u(-90, 90))
        w = round(u(10, 30))
        v.update(sketch_start_min=a - w, sketch_start_max=a + w, sketch_delta=round(u(45, 120)),
                 sketch_shading=round(u(30, 60)), sketch_shading_delta=round(u(5, 25)))
    elif style == "geometrique":
        v.update(sketch_angles=rng.choice([3, 4, 6, 8]), sketch_seg_min=round(u(2, 4), 1),
                 sketch_seg_max=round(u(4, 6), 1), sketch_direction=round(u(0, 40)))
        v["sketch_seg_max"] = max(v["sketch_seg_max"], v["sketch_seg_min"])
    elif style == "griffonne":
        v.update(sketch_seg_min=round(u(0.5, 1.5), 1), sketch_seg_max=round(u(2, 4), 1),
                 sketch_angles=24, sketch_squiggle=round(u(150, 400)),
                 sketch_deviation=round(u(40, 60)), sketch_erase=round(u(120, 180)))
    elif style == "tendu":
        v.update(sketch_delta=round(u(30, 70)), sketch_direction=round(u(20, 60)),
                 sketch_seg_max=round(u(8, 15), 1))
    return v


def sketch_lines(gray: np.ndarray, *, density: float = 75.0, seg_min: float = 4.0,
                 seg_max: float = 12.0, angle_tests: int = 24, squiggle_max: float = 600.0,
                 deviation: float = 50.0, erase: float = 120.0, erase_radius: float = 1.5,
                 directionality: float = 0.0, edge_power: float = 0.0,
                 max_segments: int = 40000, seed: int = 1, start_angle_min: float = 0.0,
                 start_angle_max: float = 360.0, delta_angle: float = 360.0,
                 shading: float = 0.0, shading_delta: float = 30.0,
                 progress=None) -> Drawing:
    """Traits « crayonnés » (voir le module). `gray` : niveaux de gris 0-255.

    density : part de l'encre de l'image à reproduire (0-100 %).
    seg_min, seg_max : longueur des segments (px).
    angle_tests : directions essayées à chaque pas (3, 4, 6 : triangles,
        carrés, hexagones…), réparties dans la fenêtre d'angle autorisée.
    squiggle_max : longueur maximale d'un trait continu (px).
    deviation : un trait s'arrête quand son segment est plus clair que son
        départ de plus de ce pourcentage.
    erase : éclaircissement (0-255) sous chaque segment tracé ;
    erase_radius : demi-largeur effacée (px), en général la demi-épaisseur du stylo.
    directionality : préférence pour aller tout droit (0-100).
    edge_power : attirance des contours de l'image (0-100).
    max_segments : nombre maximal de segments (0 : sans limite).
    start_angle_min, start_angle_max : directions (°) permises pour le premier
        segment d'un trait (0 → 360 : toutes).
    delta_angle : changement de direction maximal d'un segment au suivant (°,
        360 : libre). Petit = traits tendus, comme des coups de crayon.
    shading : dans les tons plus clairs que ce seuil (0-100 % de noir), les traits
        deviennent des hachures : départ dans la fenêtre de départ et virage
        limité à `shading_delta` (°).
    """
    g = np.asarray(gray, np.float32)
    if g.ndim == 3:
        g = cv2.cvtColor(g.astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    h, w = g.shape
    dark = 255.0 - g                                    # encre restante à poser
    total = float(dark.sum())
    if total <= 0:
        return []
    target = total * (1.0 - min(max(density, 0.0), 100.0) / 100.0)
    max_segments = int(max_segments) if max_segments and max_segments > 0 else 2_000_000
    edges = None
    if edge_power > 0:
        e = cv2.Canny(np.clip(g, 0, 255).astype(np.uint8), 60, 140)
        edges = cv2.GaussianBlur(e.astype(np.float32), (0, 0), 1.2)
        edges *= 255.0 / max(float(edges.max()), 1.0)
    rng = np.random.default_rng(int(seed))
    n_ang = max(2, int(angle_tests))
    a0 = math.radians(float(start_angle_min))
    span0 = math.radians(max(float(start_angle_max) - float(start_angle_min), 0.0))
    span0 = min(span0, 2 * math.pi)
    full_turn = min(max(float(delta_angle), 0.0), 360.0) >= 359.9
    dturn = math.radians(min(max(float(delta_angle), 0.0), 360.0))
    shade_turn = math.radians(min(max(float(shading_delta), 0.0), 360.0))
    shade_level = 255.0 * min(max(float(shading), 0.0), 100.0) / 100.0

    def window(center, span, rand=True):
        """`n_ang` directions réparties dans [center - span/2, center + span/2]."""
        if span >= 2 * math.pi - 1e-6:
            step = 2 * math.pi / n_ang
            return center + np.arange(n_ang) * step + (rng.uniform(0, step) if rand else 0)
        if n_ang == 1 or span <= 1e-6:
            return np.array([center])
        step = span / (n_ang - 1)
        jitter = rng.uniform(-step / 2, step / 2) if rand else 0.0
        return center - span / 2 + np.arange(n_ang) * step + jitter

    k = 8                                               # échantillons par segment
    ts = (np.arange(1, k + 1) / k)[None, :]
    er = max(float(erase_radius), 0.5)
    rr = int(math.ceil(er)) + 1
    # carte grossière pour trouver vite la zone la plus sombre
    cell = 8
    gh, gw = (h + cell - 1) // cell, (w + cell - 1) // cell
    pad = np.zeros((gh * cell, gw * cell), np.float32)

    def coarse():
        pad[:h, :w] = dark
        return pad.reshape(gh, cell, gw, cell).sum(axis=(1, 3))

    blocks = coarse()

    def touch(x0, y0, x1, y1):
        """Met à jour les blocs de la carte grossière touchés par un effacement."""
        bx0, by0 = x0 // cell, y0 // cell
        bx1, by1 = (x1 - 1) // cell + 1, (y1 - 1) // cell + 1
        blocks[by0:by1, bx0:bx1] = pad_view(bx0, by0, bx1, by1)

    def pad_view(bx0, by0, bx1, by1):
        ys, xs = by0 * cell, bx0 * cell
        ye, xe = min(by1 * cell, h), min(bx1 * cell, w)
        sub_ = np.zeros(((by1 - by0) * cell, (bx1 - bx0) * cell), np.float32)
        sub_[:ye - ys, :xe - xs] = dark[ys:ye, xs:xe]
        return sub_.reshape(by1 - by0, cell, bx1 - bx0, cell).sum(axis=(1, 3))

    refresh = 0
    out: Drawing = []
    segments = 0
    remaining = total
    stalled = 0
    while remaining > target and segments < max_segments:
        # 1. départ : le pixel le plus sombre de la zone la plus sombre
        bi = int(np.argmax(blocks))
        by, bx = divmod(bi, gw)
        sub = dark[by * cell:(by + 1) * cell, bx * cell:(bx + 1) * cell]
        if sub.size == 0 or float(sub.max()) <= 1.0:
            blocks = coarse()
            if float(blocks.max()) <= cell * cell:
                break
            stalled += 1
            if stalled > 50:
                break
            continue
        sy, sx = divmod(int(np.argmax(sub)), sub.shape[1])
        x, y = float(bx * cell + sx), float(by * cell + sy)
        start_dark = float(dark[int(y), int(x)])
        if start_dark < 2.0:
            break
        # tons clairs : hachures (direction imposée, virages limités)
        hatch = start_dark < shade_level
        turn = min(dturn, shade_turn) if hatch else dturn
        free = full_turn and not hatch
        pts = [(x, y)]
        length = 0.0
        heading = None
        floor = start_dark * (1.0 - min(max(deviation, 0.0), 100.0) / 100.0)
        while length < squiggle_max and segments < max_segments:
            # 2. directions essayées
            if heading is None:
                ang = window(a0 + span0 / 2, span0)
            elif free:
                ang = window(heading, 2 * math.pi)
            else:
                ang = window(heading, turn)
            seg = rng.uniform(seg_min, max(seg_min, seg_max))
            ex = x + np.cos(ang) * seg
            ey = y + np.sin(ang) * seg
            sxs = x + (ex - x)[:, None] * ts
            sys_ = y + (ey - y)[:, None] * ts
            inside = (sxs >= 0) & (sxs <= w - 1) & (sys_ >= 0) & (sys_ <= h - 1)
            ix = np.minimum(np.maximum((sxs + 0.5).astype(np.intp), 0), w - 1)
            iy = np.minimum(np.maximum((sys_ + 0.5).astype(np.intp), 0), h - 1)
            vals = dark[iy, ix]
            mean = vals.sum(axis=1) * (1.0 / k)
            score = mean.copy()
            if edges is not None:
                score += edge_power / 100.0 * np.where(inside, edges[iy, ix], 0.0).mean(axis=1)
            if heading is not None and directionality > 0:
                dt = np.abs(np.angle(np.exp(1j * (ang - heading))))
                score -= directionality / 100.0 * 255.0 * (dt / math.pi)
            score[~inside.all(axis=1)] = -1e9
            j = int(np.argmax(score))
            if score[j] <= -1e8 or mean[j] < max(floor, 1.0):
                break                                       # trop clair : trait fini
            nx, ny = float(ex[j]), float(ey[j])
            # 3. on efface sous le segment
            x0, x1 = int(max(min(x, nx) - rr, 0)), int(min(max(x, nx) + rr + 1, w))
            y0, y1 = int(max(min(y, ny) - rr, 0)), int(min(max(y, ny) + rr + 1, h))
            if x1 > x0 and y1 > y0:
                m = np.zeros((y1 - y0, x1 - x0), np.uint8)
                cv2.line(m, (int(round((x - x0) * 16)), int(round((y - y0) * 16))),
                         (int(round((nx - x0) * 16)), int(round((ny - y0) * 16))), 1,
                         max(1, int(round(2 * er))), cv2.LINE_8, 4)
                roi = dark[y0:y1, x0:x1]
                before = float(roi[m > 0].sum())
                roi[m > 0] = np.maximum(roi[m > 0] - erase, 0.0)
                remaining -= before - float(roi[m > 0].sum())
                touch(x0, y0, x1, y1)
            pts.append((nx, ny))
            heading = float(ang[j])
            length += seg
            x, y = nx, ny
            segments += 1
        if len(pts) >= 2:
            out.append(np.asarray(pts, float))
        else:
            # point isolé trop clair autour : on l'efface pour ne pas y revenir
            r0 = max(int(er), 1)
            xa, ya = max(int(x) - r0, 0), max(int(y) - r0, 0)
            xb, yb = min(int(x) + r0 + 1, w), min(int(y) + r0 + 1, h)
            remaining -= float(dark[ya:yb, xa:xb].sum())
            dark[ya:yb, xa:xb] = 0.0
            touch(xa, ya, xb, yb)
        refresh += 1
        if progress is not None and refresh % 64 == 0:
            progress(1.0 - (remaining - target) / max(total - target, 1.0))
    return out


# ================================================================ Streamlines
def edge_tangent_field(gray: np.ndarray, smooth: float = 6.0, angle: float = 0.0,
                       edge_power: float = 100.0):
    """Champ des directions (unitaires) qui longent les contours de l'image :
    tenseur de structure lissé (`smooth` px). Là où l'image est unie, la
    direction de repli `angle` (degrés) prend le relais ; `edge_power` (0-100)
    dose l'influence des contours face à cette direction."""
    g = cv2.GaussianBlur(np.asarray(gray, np.float32), (0, 0), 1.0)
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    s = max(float(smooth), 0.5)
    jxx = cv2.GaussianBlur(gx * gx, (0, 0), s)
    jyy = cv2.GaussianBlur(gy * gy, (0, 0), s)
    jxy = cv2.GaussianBlur(gx * gy, (0, 0), s)
    # angle doublé du gradient dominant ; la tangente lui est perpendiculaire
    c2, s2 = jxx - jyy, 2 * jxy
    mag = np.sqrt(c2 * c2 + s2 * s2)
    # netteté de la direction : forte le long d'un contour ou d'un dégradé,
    # nulle dans un aplat (où la direction de repli prend le relais)
    ref = float(np.percentile(mag[mag > 1e-6], 60)) if (mag > 1e-6).any() else 1.0
    coh = mag / (ref + 1e-6)
    w = np.clip(coh, 0, 1) * min(max(edge_power, 0.0), 100.0) / 100.0
    # la tangente : angle doublé du gradient + 180°
    tc, ts = -c2 / (mag + 1e-9), -s2 / (mag + 1e-9)
    a = math.radians(angle) * 2
    fc, fs = math.cos(a), math.sin(a)
    cc = w * tc + (1 - w) * fc
    ss = w * ts + (1 - w) * fs
    th = 0.5 * np.arctan2(ss, cc)
    return np.cos(th).astype(np.float32), np.sin(th).astype(np.float32)


def streamlines(gray: np.ndarray, *, spacing_min: float = 3.0, spacing_max: float = 14.0,
                gamma: float = 1.0, white: float = 245.0, smooth: float = 6.0,
                edge_power: float = 100.0, angle: float = 0.0, min_length: float = 8.0,
                max_length: float = 0.0, max_points: int = 600_000, seed: int = 1,
                zone_mask: np.ndarray | None = None, rest: dict | None = None,
                progress=None) -> Drawing:
    """Lignes de courant le long des contours, espacées selon la luminosité.

    spacing_min / spacing_max : écart entre lignes (px) dans le noir / le
        presque blanc ; gamma : courbe entre les deux ;
    white : au-dessus de cette luminosité, aucune ligne ;
    smooth : lissage du champ (px) ; edge_power / angle : voir
        edge_tangent_field ;
    min_length / max_length : longueur des lignes (px ; 0 = sans limite).
    zone_mask : zones de détail (1) ; ailleurs, les réglages de `rest`
        (mêmes noms : spacing_min, spacing_max, gamma, white, smooth,
        edge_power, angle, min_length, max_length), mélangés dans le fondu.
    """
    g = np.asarray(gray, np.float32)
    if g.ndim == 3:
        g = cv2.cvtColor(g.astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32)
    h, w = g.shape
    def setup(spacing_min, spacing_max, gamma, white, smooth, edge_power, angle):
        """Champ de directions, écart voulu en chaque pixel, pixels permis."""
        fx, fy = edge_tangent_field(g, smooth, angle, edge_power)
        lum_ = cv2.GaussianBlur(g, (0, 0), max(spacing_min / 2, 0.8))
        smin_ = max(float(spacing_min), 0.5)
        smax_ = max(float(spacing_max), smin_)
        lo = float(np.percentile(lum_[lum_ < white], 1)) if (lum_ < white).any() else 0.0
        t = np.clip((lum_ - lo) / max(white - lo, 1.0), 0, 1) ** max(gamma, 0.05)
        return fx, fy, (smin_ + (smax_ - smin_) * t).astype(np.float32), \
            (lum_ < white).astype(np.float32), smax_

    ux, uy, sep, ok, cs = setup(spacing_min, spacing_max, gamma, white, smooth, edge_power,
                                angle)
    m = None
    if zone_mask is not None:
        r = dict(spacing_min=spacing_min, spacing_max=spacing_max, gamma=gamma, white=white,
                 smooth=smooth, edge_power=edge_power, angle=angle, min_length=min_length,
                 max_length=max_length)
        r.update(rest or {})
        m = np.clip(np.asarray(zone_mask, np.float32), 0, 1)
        rx, ry, rsep, rok, rcs = setup(r["spacing_min"], r["spacing_max"], r["gamma"],
                                       r["white"], r["smooth"], r["edge_power"], r["angle"])
        sep = sep * m + rsep * (1 - m)
        ok = ok * m + rok * (1 - m)
        cs = max(cs, rcs)
        # directions : mélange en angle double (une direction et son opposée
        # sont la même pour une ligne)
        c2 = (ux * ux - uy * uy) * m + (rx * rx - ry * ry) * (1 - m)
        s2 = (2 * ux * uy) * m + (2 * rx * ry) * (1 - m)
        th = 0.5 * np.arctan2(s2, c2)
        ux, uy = np.cos(th).astype(np.float32), np.sin(th).astype(np.float32)
        rest_min_len = float(r["min_length"])
        rest_lim = float(r["max_length"]) if r["max_length"] and r["max_length"] > 0 \
            else float("inf")
    allowed = ok >= 0.5
    lum = g
    gw = int(math.ceil(w / cs)) + 2
    grid: dict[int, list] = {}

    def key(x, y):
        return int(y / cs) * gw + int(x / cs)

    def dsep(x, y):
        return float(sep[min(max(int(y), 0), h - 1), min(max(int(x), 0), w - 1)])

    def inside(x, y):
        return 0 <= x < w - 1 and 0 <= y < h - 1 and allowed[int(y), int(x)]

    def near(x, y, d, gr=None):
        gr = grid if gr is None else gr
        kx, ky = int(x / cs), int(y / cs)
        d2 = d * d
        for jy in (ky - 1, ky, ky + 1):
            for jx in (kx - 1, kx, kx + 1):
                for (px, py) in gr.get(jy * gw + jx, ()):
                    if (px - x) ** 2 + (py - y) ** 2 < d2:
                        return True
        return False

    def field(x, y):
        ix, iy = min(max(int(x), 0), w - 1), min(max(int(y), 0), h - 1)
        return float(ux[iy, ix]), float(uy[iy, ix])

    budget = [max_points]
    lim = float(max_length) if max_length and max_length > 0 else float("inf")

    def trace(sx, sy, sign, half):
        out = []
        x, y = sx, sy
        dx, dy = field(x, y)
        dx, dy = dx * sign, dy * sign
        own: dict = {}
        recent: deque = deque()
        run = 0.0
        while budget[0] > 0 and run < half:
            d = dsep(x, y)
            step = max(min(d * 0.35, 2.0), 0.5)
            mx, my = x + dx * step / 2, y + dy * step / 2
            ex, ey = field(mx, my)
            if ex * dx + ey * dy < 0:
                ex, ey = -ex, -ey
            nx, ny = x + ex * step, y + ey * step
            if not inside(nx, ny) or near(nx, ny, 0.6 * dsep(nx, ny)):
                break
            if own and near(nx, ny, 0.6 * d, own):
                break
            fx, fy = field(nx, ny)
            if fx * ex + fy * ey < 0:
                fx, fy = -fx, -fy
            x, y, dx, dy = nx, ny, fx, fy
            out.append((x, y))
            run += step
            recent.append((x, y))
            if len(recent) > 6:
                px, py = recent.popleft()
                own.setdefault(key(px, py), []).append((px, py))
            budget[0] -= 1
        return out

    lines: Drawing = []
    queue: deque = deque()

    def add(sx, sy):
        if not inside(sx, sy) or near(sx, sy, 0.95 * dsep(sx, sy)):
            return
        in_zone = m is None or m[int(sy), int(sx)] >= 0.5     # réglages du départ
        lim_ = lim if in_zone else rest_lim
        min_len = min_length if in_zone else rest_min_len
        back = trace(sx, sy, -1, lim_ / 2)
        fwd = trace(sx, sy, +1, lim_ / 2)
        pts = back[::-1] + [(sx, sy)] + fwd
        if len(pts) < 2:
            return
        arr = np.asarray(pts)
        if float(np.hypot(*np.diff(arr, axis=0).T).sum()) < min_len:
            return
        for (px, py) in pts:
            grid.setdefault(key(px, py), []).append((px, py))
        lines.append(arr)
        queue.append(arr)

    def grow():
        while queue and budget[0] > 0:
            arr = queue.popleft()
            seg = np.hypot(*np.diff(arr, axis=0).T)
            dd = np.r_[0, np.cumsum(seg)]
            t_ = 0.0
            while t_ < dd[-1]:
                i = min(int(np.searchsorted(dd, t_)), len(arr) - 1)
                a, b = arr[max(i - 1, 0)], arr[i]
                tx, ty = b - a
                n = math.hypot(tx, ty)
                px = float(np.interp(t_, dd, arr[:, 0]))
                py = float(np.interp(t_, dd, arr[:, 1]))
                d = dsep(px, py)
                if n > 1e-9:
                    for sgn in (1, -1):
                        add(px - sgn * ty / n * d, py + sgn * tx / n * d)
                t_ += max(d / 2, 1.0)
            if progress is not None:
                progress(1.0 - budget[0] / max_points)

    # graines : d'abord les zones les plus sombres, puis partout où il reste de la place
    rng = np.random.default_rng(int(seed))
    ys, xs = np.nonzero(allowed)
    if len(xs) == 0:
        return []
    order = np.argsort(lum[ys, xs] + rng.uniform(0, 8, len(xs)), kind="stable")
    stride = max(1, len(order) // 4000)
    for k in order[::stride]:
        add(float(xs[k]) + 0.5, float(ys[k]) + 0.5)
        grow()
        if budget[0] <= 0:
            break
    out = []
    for arr in lines:
        q = cv2.approxPolyDP(arr.astype(np.float32).reshape(-1, 1, 2), 0.15, False)
        out.append(q.reshape(-1, 2).astype(float))
    return out

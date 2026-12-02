"""Géométrie des tracés (remplace la partie Geomerative de Geo.pde).

Un tracé (Drawing) est une liste de polylignes ; une polyligne est un tableau
numpy float de forme (N, 2) en coordonnées du cadre de travail.
"""

from __future__ import annotations

import numpy as np

Polyline = np.ndarray
Drawing = list[Polyline]


def resample_uniform(poly: Polyline, step: float) -> Polyline:
    """Rééchantillonne une polyligne avec des points espacés de `step` le long
    du tracé (RG.UNIFORMLENGTH). Le premier et le dernier point sont conservés.
    """
    if step <= 0 or len(poly) < 2:
        return poly.copy()
    seg = np.diff(poly, axis=0)
    seg_len = np.hypot(seg[:, 0], seg[:, 1])
    cum = np.concatenate([[0.0], np.cumsum(seg_len)])
    total = cum[-1]
    if total == 0:
        return poly[:1].copy()
    targets = np.arange(0.0, total, step)
    if total - targets[-1] > 1e-9:
        targets = np.append(targets, total)
    x = np.interp(targets, cum, poly[:, 0])
    y = np.interp(targets, cum, poly[:, 1])
    return np.column_stack([x, y])


def geo(drawing: Drawing, step: float) -> Drawing:
    """Équivalent de Geo() : step = 0 laisse le tracé tel quel (ADAPTATIVE),
    sinon chaque polyligne est rééchantillonnée à pas constant."""
    if step <= 0:
        return [p.copy() for p in drawing]
    return [resample_uniform(p, step) for p in drawing]


def fit_height(drawing: Drawing, target: float = 800.0) -> Drawing:
    """Met à l'échelle un tracé pour que sa hauteur fasse `target` (GeoLoad)."""
    pts = [p for p in drawing if len(p)]
    if not pts:
        return []
    all_pts = np.vstack(pts)
    height = all_pts[:, 1].max() - all_pts[:, 1].min()
    if height <= 0:
        return [p.copy() for p in drawing]
    s = target / height
    return [p * s for p in drawing]


def point_count(drawing: Drawing) -> int:
    return int(sum(len(p) for p in drawing))


def smooth_polyline(p: np.ndarray, amount: float) -> np.ndarray:
    """Adoucit une polyligne trop anguleuse (contour simplifié en segments).

    `amount` de 0 (inchangé) à 1 (très doux) : le tracé est rééchantillonné
    finement puis lissé par une moyenne gaussienne le long du trait, d'une
    largeur proportionnelle à la longueur typique des segments. Un tracé fermé
    reste fermé (lissage circulaire), un tracé ouvert garde ses extrémités.
    """
    p = np.asarray(p, float)
    if amount <= 0 or len(p) < 3:
        return p.copy()
    from scipy.ndimage import gaussian_filter1d
    closed = len(p) > 3 and np.hypot(*(p[0] - p[-1])) < 1e-6
    seg = np.hypot(*np.diff(p, axis=0).T)
    seg_ok = seg[seg > 1e-9]
    if len(seg_ok) == 0:
        return p.copy()
    typical = float(np.median(seg_ok))
    step = max(typical / 4, 0.25)
    d = np.r_[0, np.cumsum(seg)]
    n = max(int(np.ceil(d[-1] / step)) + 1, 4)
    t = np.linspace(0, d[-1], n)
    q = np.column_stack([np.interp(t, d, p[:, 0]), np.interp(t, d, p[:, 1])])
    sigma = amount * 1.5 * typical / (d[-1] / (n - 1))
    if closed:
        q = q[:-1]
        q = gaussian_filter1d(q, sigma, axis=0, mode="wrap")
        q = np.vstack([q, q[:1]])
    else:
        a, b = q[0].copy(), q[-1].copy()
        raw = q.copy()
        q = gaussian_filter1d(q, sigma, axis=0, mode="nearest")
        # extrémités fixes, raccord progressif vers le tracé d'origine
        w = np.clip(np.minimum(np.arange(n), np.arange(n)[::-1]) / max(2 * sigma, 1), 0, 1)
        q = q * w[:, None] + raw * (1 - w[:, None])
        q[0], q[-1] = a, b
    # on retire les points inutiles (tolérance 0,1 px)
    import cv2
    r = cv2.approxPolyDP(q.astype(np.float32).reshape(-1, 1, 2), 0.1, closed).reshape(-1, 2)
    r = r.astype(float)
    if closed and len(r) > 2:
        r = np.vstack([r, r[:1]])
    return r if len(r) >= 2 else q


def smooth_drawing(drawing: Drawing, amount: float) -> Drawing:
    if amount <= 0:
        return [np.asarray(p, float).copy() for p in drawing]
    return [smooth_polyline(p, amount) for p in drawing]

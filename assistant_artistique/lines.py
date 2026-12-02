"""Lignes parallèles ondulées : le même principe que la spirale, mais le long
de droites orientées d'un angle réglable.

Chaque ligne est parcourue par pas réguliers ; à chaque pas on lit la
luminosité et on place un sommet d'un côté de la ligne puis un sommet de
l'autre côté, avec une amplitude qui augmente quand le pixel est sombre.
Les lignes sont parcourues alternativement dans un sens puis dans l'autre
pour limiter les déplacements à vide du traceur.

Les réglages sont ceux de la spirale :
- `distance`   : écart entre deux lignes (px) ;
- `amplitude`, `wave_width`, `smoothing`, `flatten`, `rounding` : comme la spirale ;
- `angle`      : orientation des lignes en degrés (0 = horizontales,
  90 = verticales, sens trigonométrique).
"""

from __future__ import annotations

import math

import numpy as np

from .config import FRAME, SPIRAL_DENSITY, SPIRAL_MASK
from .geometry import Drawing
from .imaging import brightness
from .spiral import ROUND_MAX_SUBDIV, ROUND_POINT_SPACING, shape_amplitude


def wave_lines(img: np.ndarray, distance: float = 5.0, amplitude: float = 5.0,
               angle: float = 0.0, wave_width: float = 1.0, smoothing: float = 0.0,
               flatten: float = 0.0, rounding: float = 0.0,
               density: float = SPIRAL_DENSITY, mask=SPIRAL_MASK,
               frame: int = FRAME, zones=None) -> Drawing:
    """Lignes parallèles ondulées. zones : réglages différents hors des zones de
    détail (spiral.WaveZones)."""
    from .spiral import blend_shape
    step_scale = amp_map = weight = None
    if zones is not None:
        amp_map, step_scale = zones.maps(amplitude, wave_width)
        weight = zones.weight
    h, w = img.shape[:2]
    bright = brightness(img).astype(np.float64)
    masked = np.all(img == np.array(mask, dtype=img.dtype), axis=-1)
    amp_max = distance * amplitude

    # même pas d'échantillonnage que la spirale : un demi-pas par sommet
    half_step = math.radians(density / 2) * wave_width
    sigma_samples = smoothing / (2 * half_step)
    rest_sigma = 0.0 if zones is None else zones.smoothing / (2 * half_step)

    th = math.radians(angle)
    d = np.array([math.cos(th), -math.sin(th)])      # direction des lignes (y vers le bas)
    n = np.array([math.sin(th), math.cos(th)])       # perpendiculaire
    c = np.array([w / 2, h / 2])
    reach = math.hypot(w / 2, h / 2)                  # couvre toute l'image quel que soit l'angle
    n_lines = int(math.ceil(reach / distance))
    offsets = distance * np.arange(-n_lines, n_lines + 1)
    n_samples = int(math.ceil(reach / half_step))
    tk = -reach + half_step + 2 * half_step * np.arange(n_samples)
    shift = np.array([(frame - w) // 2, (frame - h) // 2], dtype=np.float64)

    drawing: Drawing = []
    for li, o in enumerate(offsets):
        sign = 1.0 if li % 2 == 0 else -1.0           # aller-retour
        if step_scale is None:
            t_a = sign * tk
            t_b = t_a + sign * half_step
        else:
            t_a, t_b = _variable_steps(step_scale, c + n * o, d, reach, half_step, sign)
            if len(t_a) == 0:
                continue
        base_a = c + n * o + t_a[:, None] * d
        base_b = c + n * o + t_b[:, None] * d

        x, y = base_a[:, 0], base_a[:, 1]
        valid = (x >= 0) & (x < w) & (y > 0) & (y < h)
        if not valid.any():
            continue
        ix = np.where(valid, x, 0).astype(int)
        iy = np.where(valid, y, 0).astype(int)
        ok = valid & ~masked[iy, ix]
        am = amp_max if amp_map is None else distance * amp_map[iy, ix]
        b = am - bright[iy, ix] * am / 255.0
        wts = None if weight is None else weight[iy, ix]

        for start, stop in _runs(ok):
            ws = None if wts is None else wts[start:stop]
            bb = blend_shape(b[start:stop], ws, sigma_samples, flatten, zones, rest_sigma)
            k = stop - start
            base = np.empty((2 * k, 2))
            base[0::2], base[1::2] = base_a[start:stop], base_b[start:stop]
            offs = np.empty(2 * k)
            offs[0::2], offs[1::2] = bb / distance, -bb / distance
            rnd = rounding if ws is None else \
                np.repeat(rounding * ws + zones.rounding * (1 - ws), 2)
            drawing.append(_wave(base, offs, n, rnd) + shift)
    return drawing


def _variable_steps(scale: np.ndarray, origin, d, reach: float, half_step: float,
                    sign: float):
    """Abscisses des sommets le long d'une ligne quand la largeur des vagues
    varie (carte `scale`) : chaque pas vaut half_step × scale à cet endroit."""
    h, w = scale.shape
    ta, tb = [], []
    t = -reach
    while t < reach:
        p = origin + sign * t * d
        ix, iy = min(max(int(p[0]), 0), w - 1), min(max(int(p[1]), 0), h - 1)
        step = half_step * float(scale[iy, ix])
        t += step
        if t + step > reach:
            break
        ta.append(sign * t)
        tb.append(sign * (t + step))
        t += step
    return np.asarray(ta), np.asarray(tb)


def _runs(ok: np.ndarray) -> list[tuple[int, int]]:
    """Intervalles [début, fin[ des suites de True."""
    edges = np.diff(np.r_[0, ok.astype(np.int8), 0])
    return list(zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)))


def _wave(base: np.ndarray, offs: np.ndarray, normal: np.ndarray, rounding: float) -> np.ndarray:
    """Sommets = base + normale × décalage ; arrondi des pointes comme pour la spirale."""
    if np.ndim(rounding):
        rounding = np.clip(np.asarray(rounding, float), 0.0, 1.0)
    else:
        rounding = float(np.clip(rounding, 0.0, 1.0))
    if np.max(rounding) > 0 and len(base) > 1:
        if np.ndim(rounding):
            rounding = rounding[:-1]
        pts = base + offs[:, None] * normal
        seg = np.hypot(*np.diff(pts, axis=0).T)
        nsub = np.clip(np.ceil(seg / ROUND_POINT_SPACING), 1, ROUND_MAX_SUBDIV).astype(int)
        idx = np.repeat(np.arange(len(nsub)), nsub)
        t = (np.arange(nsub.sum()) - np.repeat(np.cumsum(nsub) - nsub, nsub)) / nsub[idx]
        rr_ = rounding[idx] if np.ndim(rounding) else rounding
        eased = (1 - rr_) * t + rr_ * (1 - np.cos(np.pi * t)) / 2
        b = base[idx] + (base[idx + 1] - base[idx]) * t[:, None]
        o = offs[idx] + (offs[idx + 1] - offs[idx]) * eased
        base = np.vstack([b, base[-1:]])
        offs = np.append(o, offs[-1])
    return base + offs[:, None] * normal

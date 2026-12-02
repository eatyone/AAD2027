"""Spirale « norvégienne » (spiral.pde).

Une spirale d'Archimède part du centre de l'image. À chaque pas on lit la
luminosité du pixel sous la spirale et on trace un zigzag dont l'amplitude
augmente quand le pixel est sombre. Les pixels de la couleur de masque
(blanc) et l'extérieur de l'image interrompent le trait.

Réglages de la forme des vagues (tous neutres à leur valeur par défaut, ce qui
redonne exactement la spirale d'origine) :

- `wave_width` : largeur des vagues (multiplie le pas angulaire ; 1 = origine).
  La distance entre les spires ne change pas.
- `smoothing`  : lissage de l'amplitude le long de la spirale (écart-type d'un
  flou gaussien, en pixels de trajet) ; la hauteur des vagues varie en douceur.
- `flatten`    : atténuation de la hauteur des vagues (0..1 ; 1 = spirale lisse).
- `rounding`   : arrondi des pointes (0..1 ; 0 = dents de scie, 1 = sinusoïde).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .config import FRAME, SPIRAL_DENSITY, SPIRAL_MASK
from .geometry import Drawing
from .imaging import brightness

# Espacement visé (en pixels du cadre) entre les points ajoutés par l'arrondi,
# et nombre maximal de points ajoutés entre deux sommets.
ROUND_POINT_SPACING = 1.5
ROUND_MAX_SUBDIV = 16


@dataclass
class SpiralRun:
    """Une portion continue de spirale, avant mise en forme des vagues.

    Pour chaque échantillon i : sommet extérieur à l'angle theta_a[i] et au
    rayon r_a[i] + b[i] / distance, sommet intérieur à theta_b[i] et
    r_b[i] - b[i] / distance. b est l'amplitude tirée de la luminosité.
    """
    theta_a: np.ndarray
    r_a: np.ndarray
    theta_b: np.ndarray
    r_b: np.ndarray
    b: np.ndarray
    w: np.ndarray | None = None      # poids de la zone de détail (1 : zone, 0 : reste)


@dataclass
class WaveZones:
    """Zones de détail de la spirale et des lignes : `weight` (H, W) vaut 1 dans
    les zones, 0 ailleurs ; les réglages hors des zones sont ceux de `rest`
    (amplitude, wave_width, smoothing, flatten, rounding). Les cartes `amp`
    (amplitude) et `step` (largeur des vagues relative) en sont tirées."""
    weight: np.ndarray
    amplitude: float
    wave_width: float
    smoothing: float
    flatten: float
    rounding: float

    def maps(self, amplitude: float, wave_width: float):
        m = self.weight
        amp = amplitude * m + self.amplitude * (1 - m)
        step = (wave_width * m + self.wave_width * (1 - m)) / max(wave_width, 1e-6)
        return amp, step


def blend_shape(b: np.ndarray, w: np.ndarray | None, sigma: float, flatten: float,
                zones: "WaveZones | None", sigma_rest: float) -> np.ndarray:
    """Lissage et aplatissement de l'amplitude, mélangés selon le poids `w`."""
    out = shape_amplitude(b, sigma, flatten)
    if zones is None or w is None:
        return out
    rest = shape_amplitude(b, sigma_rest, zones.flatten)
    return out * w + rest * (1 - w)


def norvegian(img: np.ndarray, distance: float = 5.0, amplitude: float = 5.0,
              wave_width: float = 1.0, smoothing: float = 0.0, flatten: float = 0.0,
              rounding: float = 0.0, density: float = SPIRAL_DENSITY,
              mask=SPIRAL_MASK, frame: int = FRAME,
              zones: WaveZones | None = None) -> Drawing:
    """Calcule la spirale pour une image (H, W, 3) et la renvoie centrée dans le cadre.

    zones : réglages différents hors des zones de détail (voir WaveZones)."""
    h, w = img.shape[:2]
    cx = w / 2 + (frame - w) // 2      # division entière comme en Java
    cy = h / 2 + (frame - h) // 2
    amp_map = step = None
    if zones is not None:
        amp_map, step = zones.maps(amplitude, wave_width)
    runs = spiral_runs(img, distance, amplitude, density * wave_width, mask, step,
                       amp_map, None if zones is None else zones.weight)
    sample_step = math.radians(density * wave_width)   # longueur de trajet par échantillon (px)
    rest_sigma = 0.0 if zones is None else zones.smoothing / sample_step
    drawing: Drawing = []
    for run in runs:
        b = blend_shape(run.b, run.w, smoothing / sample_step, flatten, zones, rest_sigma)
        peaks = peaks_from_run(run, b, distance)
        rnd = rounding
        if zones is not None and run.w is not None:
            rnd = np.repeat(rounding * run.w + zones.rounding * (1 - run.w), 2)
        drawing.append(polar_to_xy(peaks, rnd, cx, cy))
    return drawing


def spiral_runs(img: np.ndarray, distance: float, amplitude: float,
                density: float = SPIRAL_DENSITY, mask=SPIRAL_MASK,
                step_scale: np.ndarray | None = None, amp_map: np.ndarray | None = None,
                weight: np.ndarray | None = None) -> list[SpiralRun]:
    """Parcourt la spirale et relève, pour chaque portion continue de trait,
    les positions des sommets et l'amplitude lue dans l'image."""
    h, w = img.shape[:2]
    bright = brightness(img).astype(np.float64).tolist()
    masked = np.all(img == np.array(mask, dtype=img.dtype), axis=-1).tolist()
    scale_map = None if step_scale is None else np.asarray(step_scale, float).tolist()
    amp_l = None if amp_map is None else (np.asarray(amp_map, float) * distance).tolist()
    w_l = None if weight is None else np.asarray(weight, float).tolist()

    cx, cy = w / 2, h / 2
    end_radius = math.hypot(cx, cy)
    amp_max = distance * amplitude

    runs: list[SpiralRun] = []
    current: list[tuple[float, float, float, float, float]] | None = None

    def close_current():
        nonlocal current
        if current is not None and current:
            arr = np.array(current)
            runs.append(SpiralRun(*arr.T) if arr.shape[1] == 6 else SpiralRun(*arr.T, None))
        current = None

    radius = distance / 2
    alpha = 0.0
    # premier pas (densité pleine), comme dans l'original
    k = density / radius
    alpha += k
    radius += distance / (360 / k)

    half_density = density / 2
    base_half = half_density
    rad = math.radians
    while radius < end_radius:
        if scale_map is not None:
            # largeur des vagues selon l'endroit (zones de détail)
            a0 = rad(alpha)
            px, py = int(radius * math.cos(a0) + cx), int(-radius * math.sin(a0) + cy)
            half_density = base_half * (scale_map[py][px] if 0 <= px < w and 0 <= py < h
                                        else scale_map[min(max(py, 0), h - 1)][
                                            min(max(px, 0), w - 1)])
        k = half_density / radius
        alpha += k
        radius += distance / (360 / k)
        a = rad(alpha)
        x = radius * math.cos(a) + cx
        y = -radius * math.sin(a) + cy
        if 0 <= x < w and 0 < y < h:
            ix, iy = int(x), int(y)
            b = bright[iy][ix]
            am = amp_max if amp_l is None else amp_l[iy][ix]
            b = am - b * am / 255.0                     # map(b, 0, 255, dist*amp, 0)
            r_a, theta_a = radius, a
            k = half_density / radius
            alpha += k
            radius += distance / (360 / k)
            if masked[iy][ix]:
                close_current()
            else:
                if current is None:
                    current = []
                if w_l is None:
                    current.append((theta_a, r_a, rad(alpha), radius, b))
                else:
                    current.append((theta_a, r_a, rad(alpha), radius, b, w_l[iy][ix]))
        else:
            close_current()      # hors de l'image
    close_current()
    return runs


def shape_amplitude(b: np.ndarray, sigma_samples: float, flatten: float) -> np.ndarray:
    """Lisse l'amplitude le long du trajet (flou gaussien), puis l'atténue."""
    out = b
    if sigma_samples > 0.3 and len(b) > 1:
        half = int(math.ceil(3 * sigma_samples))
        x = np.arange(-half, half + 1)
        kernel = np.exp(-0.5 * (x / sigma_samples) ** 2)
        # mode "full" puis recadrage : marche aussi quand le noyau est plus long que b
        num = np.convolve(b, kernel)[half:half + len(b)]
        den = np.convolve(np.ones_like(b), kernel)[half:half + len(b)]   # bords renormalisés
        out = num / den
    flatten = float(np.clip(flatten, 0.0, 1.0))
    if flatten:
        out = out * (1.0 - flatten)
    return out


def peaks_from_run(run: SpiralRun, b: np.ndarray, distance: float) -> np.ndarray:
    """Sommets du zigzag en polaire (angle, rayon), alternés extérieur/intérieur."""
    n = len(b)
    peaks = np.empty((2 * n, 2))
    peaks[0::2, 0] = run.theta_a
    peaks[0::2, 1] = run.r_a + b / distance
    peaks[1::2, 0] = run.theta_b
    peaks[1::2, 1] = run.r_b - b / distance
    return peaks


def polar_to_xy(peaks: np.ndarray, rounding: float, cx: float, cy: float) -> np.ndarray:
    """Convertit les sommets polaires en points (x, y), en arrondissant les pointes."""
    theta, r = peaks[:, 0], peaks[:, 1]
    if np.ndim(rounding):                        # arrondi variable (zones de détail)
        rounding = np.clip(np.asarray(rounding, float), 0.0, 1.0)
    else:
        rounding = float(np.clip(rounding, 0.0, 1.0))
    if np.max(rounding) > 0 and len(peaks) > 1:
        if np.ndim(rounding):
            rounding = rounding[:-1]
        # nombre de subdivisions par segment, selon sa longueur
        x0, y0 = r * np.cos(theta), r * np.sin(theta)
        seg = np.hypot(np.diff(x0), np.diff(y0))
        n = np.clip(np.ceil(seg / ROUND_POINT_SPACING), 1, ROUND_MAX_SUBDIV).astype(int)
        # paramètre t de chaque point : 0, 1/n, ..., (n-1)/n pour chaque segment
        seg_idx = np.repeat(np.arange(len(n)), n)
        t = (np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)) / n[seg_idx]
        # le rayon suit un mélange de la ligne droite et d'une demi-onde cosinus
        rr_ = rounding[seg_idx] if np.ndim(rounding) else rounding
        eased = (1 - rr_) * t + rr_ * (1 - np.cos(np.pi * t)) / 2
        th = theta[seg_idx] + (theta[seg_idx + 1] - theta[seg_idx]) * t
        rr = r[seg_idx] + (r[seg_idx + 1] - r[seg_idx]) * eased
        theta = np.append(th, theta[-1])
        r = np.append(rr, r[-1])
    return np.column_stack([r * np.cos(theta) + cx, -r * np.sin(theta) + cy])

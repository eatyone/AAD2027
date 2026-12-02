"""Autres générateurs de la section Création : spirographe, figures de Lissajous,
harmonographe et champ de flux.

Comme les lignes radiales (art.py), chaque générateur dessine dans une page
virtuelle de PAGE_W unités de large et de même proportion que la feuille.
Chacun a ses réglages (dataclass), ses modèles et un tirage « Surprise ».
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, fields

import numpy as np

from . import art
from .geometry import Drawing

PAGE_W = art.PAGE_W


def _fit(drawing: Drawing, w: float, h: float, size: float, keep_ratio: bool = True) -> Drawing:
    """Centre le dessin sur la page et l'agrandit pour qu'il occupe `size` (0..1)."""
    pts = [p for p in drawing if len(p) > 1]
    if not pts:
        return []
    allp = np.vstack(pts)
    lo, hi = allp.min(axis=0), allp.max(axis=0)
    c = (lo + hi) / 2
    span = np.maximum(hi - lo, 1e-9)
    if keep_ratio:
        s = size * min(w / span[0], h / span[1])
        sx = sy = s
    else:
        sx, sy = size * w / span[0], size * h / span[1]
    return [(p - c) * (sx, sy) + (w / 2, h / 2) for p in pts]


def _rot(p: np.ndarray, deg: float) -> np.ndarray:
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    return p @ np.array([[ca, sa], [-sa, ca]])


class _Params:
    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


# --------------------------------------------------------------------------
# Spirographe (hypotrochoïde / épitrochoïde)
# --------------------------------------------------------------------------

@dataclass
class SpiroParams(_Params):
    ring: int = 96              # R : rayon de l'anneau fixe (dents)
    wheel: int = 35             # r : rayon de la roue qui roule (dents)
    pen: float = 30.0           # d : distance du stylo au centre de la roue
    outside: bool = False       # roue à l'extérieur de l'anneau (épitrochoïde)
    copies: int = 1             # répétitions
    copy_rotation: float = 6.0  # rotation entre deux répétitions (°)
    copy_pen_step: float = 0.0  # variation de d entre deux répétitions
    copy_shrink: float = 0.0    # réduction entre deux répétitions (%)
    size: float = 0.85          # part de la page occupée


def spiro(p: SpiroParams, w: float, h: float) -> Drawing:
    R, r = max(1, int(p.ring)), max(1, int(p.wheel))
    if not p.outside and r == R:
        r = R - 1 if R > 1 else 1
    g = math.gcd(R, r)
    turns = r // g                               # tours nécessaires pour refermer la courbe
    lobes = R // g
    n = int(min(120_000, max(800, lobes * 90 + turns * 120)))
    t = np.linspace(0, 2 * math.pi * turns, n)
    out: Drawing = []
    for k in range(max(1, int(p.copies))):
        d = p.pen + k * p.copy_pen_step
        if p.outside:
            q = (R + r) / r
            x = (R + r) * np.cos(t) - d * np.cos(q * t)
            y = (R + r) * np.sin(t) - d * np.sin(q * t)
        else:
            q = (R - r) / r
            x = (R - r) * np.cos(t) + d * np.cos(q * t)
            y = (R - r) * np.sin(t) - d * np.sin(q * t)
        pts = np.column_stack([x, y]) * (1 - k * p.copy_shrink / 100)
        out.append(_rot(pts, k * p.copy_rotation))
    # même échelle pour toutes les répétitions : on cadre l'ensemble
    return _fit(out, w, h, p.size)


SPIRO_PRESETS = {
    "Classique": dict(ring=96, wheel=35, pen=30),
    "Étoile": dict(ring=100, wheel=30, pen=60),
    "Rosace extérieure": dict(ring=60, wheel=24, pen=40, outside=True),
    "Dentelle": dict(ring=105, wheel=64, pen=55),
    "Spirales concentriques": dict(ring=80, wheel=23, pen=40, copies=6, copy_rotation=8,
                                   copy_shrink=13),
    "Tunnel": dict(ring=90, wheel=33, pen=28, copies=10, copy_rotation=4, copy_shrink=6),
    "Floraison": dict(ring=70, wheel=19, pen=10, copies=8, copy_pen_step=5),
}


def spiro_surprise(r: np.random.Generator) -> SpiroParams:
    R = int(r.integers(40, 150))
    return SpiroParams(ring=R, wheel=int(r.integers(5, R - 2)), pen=float(r.integers(5, 90)),
                       outside=bool(r.random() < 0.25),
                       copies=int(r.choice([1, 1, 1, 4, 8, 12])),
                       copy_rotation=float(r.choice([3, 6, 15, 30, 45])),
                       copy_pen_step=float(r.choice([0, 0, 4, 8])),
                       copy_shrink=float(r.choice([0, 0, 3, 6])))


# --------------------------------------------------------------------------
# Figures de Lissajous
# --------------------------------------------------------------------------

@dataclass
class LissajousParams(_Params):
    freq_x: int = 3
    freq_y: int = 4
    phase: float = 90.0         # déphasage (°)
    damping: float = 0.0        # amortissement : la courbe s'enroule vers le centre
    turns: int = 1              # nombre de périodes tracées
    copies: int = 1
    copy_phase: float = 10.0    # déphasage ajouté à chaque répétition (°)
    copy_shrink: float = 0.0    # réduction entre deux répétitions (%)
    fill_page: bool = False     # étirer pour remplir la page (sinon carré)
    size: float = 0.85


def lissajous(p: LissajousParams, w: float, h: float) -> Drawing:
    a, b = max(1, int(p.freq_x)), max(1, int(p.freq_y))
    turns = max(1, int(p.turns))
    n = int(min(120_000, (a + b) * 160 * turns + 400))
    t = np.linspace(0, 2 * math.pi * turns, n)
    env = np.exp(-p.damping * t / (2 * math.pi))
    out: Drawing = []
    for k in range(max(1, int(p.copies))):
        ph = math.radians(p.phase + k * p.copy_phase)
        s = 1 - k * p.copy_shrink / 100
        out.append(np.column_stack([np.sin(a * t + ph) * env, np.sin(b * t) * env]) * s)
    return _fit(out, w, h, p.size, keep_ratio=not p.fill_page)


LISSAJOUS_PRESETS = {
    "3 : 4": dict(freq_x=3, freq_y=4, phase=90),
    "5 : 4": dict(freq_x=5, freq_y=4, phase=45),
    "Nœud 3 : 2": dict(freq_x=3, freq_y=2, phase=30),
    "Ruban": dict(freq_x=1, freq_y=2, phase=0, copies=24, copy_phase=7.5),
    "Tissage": dict(freq_x=5, freq_y=6, phase=0, copies=6, copy_phase=15),
    "Spirale amortie": dict(freq_x=3, freq_y=2, phase=90, damping=0.03, turns=40),
    "Pleine page": dict(freq_x=7, freq_y=9, phase=60, fill_page=True),
}


def lissajous_surprise(r: np.random.Generator) -> LissajousParams:
    damp = float(r.choice([0, 0, 0.02, 0.04]))
    return LissajousParams(freq_x=int(r.integers(1, 10)), freq_y=int(r.integers(1, 10)),
                           phase=float(r.integers(0, 180)), damping=damp,
                           turns=int(r.integers(20, 60)) if damp else 1,
                           copies=int(r.choice([1, 1, 4, 12, 24])),
                           copy_phase=float(r.choice([5, 7.5, 10, 15])),
                           copy_shrink=float(r.choice([0, 0, 2, 4])))


# --------------------------------------------------------------------------
# Harmonographe (deux pendules par axe, amortis)
# --------------------------------------------------------------------------

@dataclass
class HarmonoParams(_Params):
    f1: float = 2.01            # fréquences des pendules (x : f1, f2 ; y : f3, f4)
    f2: float = 3.0
    f3: float = 3.0
    f4: float = 2.0
    p1: float = 0.0             # phases (°)
    p2: float = 90.0
    p3: float = 0.0
    p4: float = 45.0
    damping: float = 0.004      # amortissement (plus fort = la courbe s'arrête plus tôt)
    duration: float = 150.0     # durée du balancement
    size: float = 0.85


def harmonograph(p: HarmonoParams, w: float, h: float) -> Drawing:
    dur = max(1.0, float(p.duration))
    n = int(min(150_000, dur * 120))
    t = np.linspace(0, dur, n)
    e = np.exp(-p.damping * t)
    r = np.radians
    x = (np.sin(p.f1 * t + r(p.p1)) + np.sin(p.f2 * t + r(p.p2))) * e
    y = (np.sin(p.f3 * t + r(p.p3)) + np.sin(p.f4 * t + r(p.p4))) * e
    return _fit([np.column_stack([x, y])], w, h, p.size)


HARMONO_PRESETS = {
    "Classique": dict(),
    "Rose fanée": dict(f1=3.001, f2=2.0, f3=3.0, f4=2.003, p2=0, p4=90, damping=0.003),
    "Tourbillon": dict(f1=2.0, f2=6.004, f3=3.0, f4=1.997, p2=180, p4=0, damping=0.006),
    "Coquille": dict(f1=1.0, f2=1.002, f3=1.0, f4=2.0, p1=0, p2=90, p3=90, p4=0,
                     damping=0.002, duration=300),
    "Papillon": dict(f1=4.0, f2=2.005, f3=2.0, f4=4.003, p2=45, p4=135, damping=0.005),
}


def harmono_surprise(r: np.random.Generator) -> HarmonoParams:
    base = [1, 2, 3, 4, 5, 6]
    jitter = lambda: float(np.round(r.choice(base) + r.normal(0, 0.006), 3))  # noqa: E731
    return HarmonoParams(f1=jitter(), f2=jitter(), f3=jitter(), f4=jitter(),
                         p1=float(r.integers(0, 360)), p2=float(r.integers(0, 360)),
                         p3=float(r.integers(0, 360)), p4=float(r.integers(0, 360)),
                         damping=float(np.round(r.uniform(0.002, 0.008), 4)),
                         duration=float(r.integers(100, 300)))


# --------------------------------------------------------------------------
# Champ de flux (bruit de Perlin)
# --------------------------------------------------------------------------

@dataclass
class FlowParams(_Params):
    lines: int = 1200           # nombre de lignes à essayer
    steps: int = 120            # longueur maximale (en pas)
    step: float = 2.0           # longueur d'un pas (unités de page)
    noise_scale: float = 3.0    # taille des tourbillons : petit = larges courbes
    octaves: int = 2            # détails du bruit (1..4)
    turbulence: float = 1.0     # multiplie l'angle donné par le bruit
    angle: float = 0.0          # orientation générale (°)
    separation: float = 4.0     # écart minimal entre lignes (0 = aucun)
    seeding: str = "random"     # "random" ou "grid"
    both_ways: bool = True      # tracer dans les deux sens depuis le point de départ
    min_steps: int = 8          # lignes plus courtes ignorées
    margin: float = 0.06        # marge (part de la page)
    seed: int = 1


def _perlin(x: np.ndarray, y: np.ndarray, seed: int) -> np.ndarray:
    """Bruit de Perlin 2D (valeurs ≈ -1..1), vectorisé."""
    rng = np.random.default_rng(seed)
    perm = rng.permutation(256)
    perm = np.concatenate([perm, perm])
    ang = rng.uniform(0, 2 * np.pi, 256)
    gx, gy = np.cos(ang), np.sin(ang)
    xi, yi = np.floor(x).astype(int) & 255, np.floor(y).astype(int) & 255
    xf, yf = x - np.floor(x), y - np.floor(y)
    fade = lambda t: t * t * t * (t * (t * 6 - 15) + 10)  # noqa: E731
    u, v = fade(xf), fade(yf)

    def grad(ix, iy, dx, dy):
        hsh = perm[perm[ix] + iy]
        return gx[hsh] * dx + gy[hsh] * dy
    n00 = grad(xi, yi, xf, yf)
    n10 = grad(xi + 1, yi, xf - 1, yf)
    n01 = grad(xi, yi + 1, xf, yf - 1)
    n11 = grad(xi + 1, yi + 1, xf - 1, yf - 1)
    nx0 = n00 + u * (n10 - n00)
    nx1 = n01 + u * (n11 - n01)
    return (nx0 + v * (nx1 - nx0)) * 1.41


def flow_field(p: FlowParams, w: float, h: float) -> Drawing:
    """Lignes qui suivent un champ d'angles tiré d'un bruit de Perlin, en gardant
    un écart minimal entre elles (méthode de Jobard-Lefer simplifiée)."""
    rng = np.random.default_rng(int(p.seed))
    res = 2.0                                          # résolution du champ précalculé
    gw, gh = int(math.ceil(w / res)) + 1, int(math.ceil(h / res)) + 1
    xs, ys = np.meshgrid(np.arange(gw) * res, np.arange(gh) * res)
    f = p.noise_scale / w
    noise = np.zeros_like(xs)
    amp, total = 1.0, 0.0
    for o in range(max(1, int(p.octaves))):
        noise += amp * _perlin(xs * f * 2 ** o, ys * f * 2 ** o, int(p.seed) + 17 * o)
        total += amp
        amp *= 0.5
    theta = noise / total * math.pi * 2 * p.turbulence + math.radians(p.angle)
    fcos, fsin = np.cos(theta).ravel().tolist(), np.sin(theta).ravel().tolist()

    m = p.margin * min(w, h)
    x0, y0, x1, y1 = m, m, w - m, h - m
    sep = max(0.0, float(p.separation))
    cs = max(sep, 1.0)
    cw, ch = int(math.ceil(w / cs)) + 1, int(math.ceil(h / cs)) + 1
    occupied = bytearray(cw * ch)
    step = max(0.2, float(p.step))
    max_steps = max(2, int(p.steps))

    def cell(x, y):
        return int(y / cs) * cw + int(x / cs)

    def trace(x, y, direction):
        pts = []
        for _ in range(max_steps):
            if not (x0 <= x <= x1 and y0 <= y <= y1):
                break
            if sep > 0 and occupied[cell(x, y)]:
                break
            pts.append((x, y))
            k = int(y / res + 0.5) * gw + int(x / res + 0.5)
            x += direction * step * fcos[k]
            y += direction * step * fsin[k]
        return pts

    n = max(1, int(p.lines))
    if p.seeding == "grid":
        cols = max(1, int(round(math.sqrt(n * (x1 - x0) / max(y1 - y0, 1e-9)))))
        rows = max(1, int(math.ceil(n / cols)))
        gxs = np.linspace(x0, x1, cols + 2)[1:-1]
        gys = np.linspace(y0, y1, rows + 2)[1:-1]
        seeds = np.array([(a, b) for b in gys for a in gxs])
        seeds += rng.uniform(-0.3, 0.3, seeds.shape) * [(x1 - x0) / cols, (y1 - y0) / rows]
    else:
        seeds = np.column_stack([rng.uniform(x0, x1, n), rng.uniform(y0, y1, n)])

    out: Drawing = []
    for sx, sy in seeds:
        if sep > 0 and occupied[cell(sx, sy)]:
            continue
        fwd = trace(sx, sy, +1)
        pts = (trace(sx, sy, -1)[::-1][:-1] + fwd) if p.both_ways else fwd
        if len(pts) < max(2, int(p.min_steps)):
            continue
        out.append(np.array(pts))
        if sep > 0:                                    # la ligne réserve sa place
            for x, y in pts:
                occupied[cell(x, y)] = 1
    return out


FLOW_PRESETS = {
    "Cheveux": dict(lines=2500, steps=160, step=1.5, noise_scale=2.5, separation=3.0),
    "Vent": dict(lines=1500, steps=200, step=2.0, noise_scale=1.2, turbulence=0.35,
                 angle=-20, separation=5.0),
    "Tourbillons": dict(lines=1500, steps=120, step=2.0, noise_scale=4.0, turbulence=1.6,
                        separation=4.0),
    "Topographie": dict(lines=900, steps=300, step=1.5, noise_scale=2.0, octaves=3,
                        turbulence=2.0, separation=6.0, seeding="grid"),
    "Marbre": dict(lines=3000, steps=60, step=1.5, noise_scale=6.0, octaves=4,
                   separation=2.5),
    "Courtes hachures": dict(lines=4000, steps=12, step=2.0, noise_scale=3.0,
                             separation=0.0, both_ways=False, min_steps=10, seeding="grid"),
}


def flow_surprise(r: np.random.Generator) -> FlowParams:
    return FlowParams(lines=int(r.choice([800, 1500, 2500])), steps=int(r.integers(40, 250)),
                      step=float(r.choice([1.5, 2.0, 2.5])),
                      noise_scale=float(np.round(r.uniform(0.8, 6), 1)),
                      octaves=int(r.integers(1, 4)),
                      turbulence=float(np.round(r.uniform(0.3, 2.2), 2)),
                      angle=float(r.integers(-90, 90)),
                      separation=float(r.choice([2.5, 3, 4, 6])),
                      seeding=str(r.choice(["random", "grid"])), seed=int(r.integers(1, 9999)))


# --------------------------------------------------------------------------
# Registre des générateurs
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Generator:
    key: str
    label: str
    params: type
    presets: dict
    surprise_fn: object
    draw: object


def _radial_draw(p: "art.ArtParams", w: float, h: float) -> Drawing:
    d, _ = art.generate_page(p, w, h)
    return d


def _radial_surprise(r: np.random.Generator) -> "art.ArtParams":
    return art.surprise(int(r.integers(1 << 30)))


GENERATORS: dict[str, Generator] = {
    "radial": Generator("radial", "Lignes radiales", art.ArtParams, art.PRESETS,
                        _radial_surprise, _radial_draw),
    "spiro": Generator("spiro", "Spirographe", SpiroParams, SPIRO_PRESETS,
                       spiro_surprise, spiro),
    "lissajous": Generator("lissajous", "Figures de Lissajous", LissajousParams,
                           LISSAJOUS_PRESETS, lissajous_surprise, lissajous),
    "harmono": Generator("harmono", "Harmonographe", HarmonoParams, HARMONO_PRESETS,
                         harmono_surprise, harmonograph),
    "flow": Generator("flow", "Champ de flux", FlowParams, FLOW_PRESETS,
                      flow_surprise, flow_field),
}


def preset(kind: str, name: str):
    g = GENERATORS[kind]
    return g.params(**g.presets[name])


def surprise(kind: str, seed: int | None = None):
    return GENERATORS[kind].surprise_fn(np.random.default_rng(seed))


def generate(kind: str, params, paper_mm: tuple[float, float]) -> tuple[Drawing, tuple[float, float]]:
    w, h = art.page_size(*paper_mm)
    drawing = GENERATORS[kind].draw(params, w, h)
    if kind != "radial":
        drawing = art.clip_to_rect(drawing, w, h)
    return drawing, (w, h)


def describe(kind: str, params) -> str:
    """Texte enregistré dans le SVG (<desc>) pour retrouver le dessin."""
    return "AAD2027 création : " + json.dumps({"generator": kind, **asdict(params)},
                                              ensure_ascii=False)


def params_from_desc(text: str):
    data = json.loads(text[text.index("{"):])
    kind = data.pop("generator", "radial")         # anciens fichiers : lignes radiales
    cls = GENERATORS[kind].params
    names = {f.name for f in fields(cls)}
    return kind, cls(**{k: v for k, v in data.items() if k in names})


def params_from_svg(path):
    import xml.etree.ElementTree as ET
    for el in ET.parse(path).getroot().iter():
        if el.tag.endswith("desc") and el.text and "{" in el.text:
            return params_from_desc(el.text)
    raise ValueError("Ce SVG ne contient pas de réglages de création AAD2027.")

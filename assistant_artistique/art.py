"""Création de SVG artistiques : lignes radiales génératives.

Inspiré de « Rad Lines » (drawingbots.com) : on empile N polygones ; pour chaque
polygone d'indice i, des **formules** donnent son échelle, sa rotation et la
position de son centre. Les sommets peuvent être déplacés au hasard (graine
réglable : même graine = même dessin), reliés par différentes courbes, et
chaque forme peut n'être qu'un arc (angle de départ + étendue).

Coordonnées : une page virtuelle de largeur PAGE_W unités et de même
proportion que la feuille choisie ; elle est ensuite mise à l'échelle de la
feuille par l'appelant.

Formules : syntaxe proche de mathjs (celle de Rad Lines).
    variables : i (0 .. n-1), n (quantité), t = i / (n-1), w et h (page), pi, e, tau, phi
    fonctions : sin cos tan asin acos atan atan2 sinh cosh tanh sqrt abs pow
                exp log log10 log2 floor ceil round min max sign random noise
    opérateurs : + - * / ^ (puissance) % et multiplication implicite (7i, 30log(7i))
    Les angles des fonctions trigonométriques sont en radians ; la formule de
    rotation, elle, donne des degrés.
"""

from __future__ import annotations

import ast
import json
import math
import re
from dataclasses import asdict, dataclass, field

import numpy as np

from .geometry import Drawing

PAGE_W = 800.0

CURVES = {
    "cardinal": "Courbe (cardinale)",
    "linear": "Lignes droites",
    "basis": "B-spline (très douce)",
    "natural": "Spline naturelle",
    "step": "Escalier",
    "squircle": "Squircle (coins arrondis)",
}


# --------------------------------------------------------------------------
# Formules : évaluation sûre
# --------------------------------------------------------------------------

class FormulaError(ValueError):
    pass


_ALLOWED_NODES = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Call, ast.Name, ast.Load,
                  ast.Constant, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod,
                  ast.FloorDiv, ast.USub, ast.UAdd)
_VARIABLES = ("i", "n", "t", "w", "h", "pi", "e", "tau", "phi")


def _noise1(x: float) -> float:
    """Bruit lisse 1D déterministe (valeurs entre -1 et 1)."""
    def h(k: int) -> float:
        k = (k * 374761393 + 668265263) & 0xFFFFFFFF
        k = ((k ^ (k >> 13)) * 1274126177) & 0xFFFFFFFF
        return (k / 0xFFFFFFFF) * 2 - 1
    x0 = math.floor(x)
    f = x - x0
    s = f * f * (3 - 2 * f)
    return h(x0) * (1 - s) + h(x0 + 1) * s


def _functions(rng: np.random.Generator) -> dict:
    def random(a=None, b=None):
        if a is None:
            return float(rng.random())
        if b is None:
            return float(rng.random() * a)
        return float(a + (b - a) * rng.random())

    def log(x, base=None):
        return math.log(x) if base is None else math.log(x, base)

    return dict(sin=math.sin, cos=math.cos, tan=math.tan, asin=math.asin, acos=math.acos,
                atan=math.atan, atan2=math.atan2, sinh=math.sinh, cosh=math.cosh,
                tanh=math.tanh, sqrt=math.sqrt, abs=abs, pow=math.pow, exp=math.exp,
                log=log, log10=math.log10, log2=math.log2, floor=math.floor,
                ceil=math.ceil, round=round, min=min, max=max,
                sign=lambda x: (x > 0) - (x < 0), random=random, noise=_noise1)


_FUNC_NAMES = tuple(_functions(np.random.default_rng(0)))


def _preprocess(expr: str) -> str:
    s = expr.strip().replace("^", "**").replace("×", "*")
    # multiplication implicite : 7i -> 7*i, 2(x) -> 2*(x), 30log -> 30*log, 2e -> 2*e,
    # )( -> )*( ; sans toucher aux noms (log10, atan2) ni aux exposants (1e3, 2e-4)
    s = re.sub(r"(?<![\w.])(\d+(?:\.\d*)?)(?=\s*(?:[A-Za-df-z_(]|e(?![\d+\-])))", r"\1*", s)
    s = re.sub(r"\)\s*(?=[\w(])", ")*", s)
    return s


def compile_formula(expr: str):
    """Vérifie une formule et renvoie une fonction (variables, rng) -> float."""
    if not expr or not expr.strip():
        raise FormulaError("formule vide")
    src = _preprocess(expr)
    try:
        tree = ast.parse(src, mode="eval")
    except SyntaxError:
        raise FormulaError(f"syntaxe incorrecte : « {expr} »") from None
    for node in ast.walk(tree):
        if not isinstance(node, _ALLOWED_NODES):
            raise FormulaError(f"élément non autorisé dans « {expr} »")
        if isinstance(node, ast.Name) and node.id not in _VARIABLES + _FUNC_NAMES:
            raise FormulaError(f"nom inconnu : {node.id}")
        if isinstance(node, ast.Call) and not (isinstance(node.func, ast.Name)
                                               and node.func.id in _FUNC_NAMES):
            raise FormulaError(f"fonction non autorisée dans « {expr} »")
        if isinstance(node, ast.Constant) and not isinstance(node.value, (int, float)):
            raise FormulaError(f"valeur non autorisée dans « {expr} »")
    # nombres entiers -> réels : 9^9^9 déborde aussitôt au lieu de bloquer le programme
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            node.value = float(node.value)
    code = compile(tree, "<formule>", "eval")

    def run(variables: dict, funcs: dict) -> float:
        try:
            v = eval(code, {"__builtins__": {}}, {**funcs, **variables})  # noqa: S307 (AST vérifié)
            v = float(v)
        except (ValueError, ZeroDivisionError, OverflowError, TypeError):
            return math.nan
        return v if math.isfinite(v) else math.nan
    return run


# --------------------------------------------------------------------------
# Courbes
# --------------------------------------------------------------------------

def _samples(a: np.ndarray, b: np.ndarray) -> int:
    return int(np.clip(math.ceil(math.hypot(*(b - a)) / 2.0), 6, 48))


def _cardinal(p: np.ndarray, closed: bool, roundness: float) -> np.ndarray:
    """Spline cardinale (Hermite) : roundness 1 = Catmull-Rom, 0 = droites,
    < 0 = la courbe dépasse les sommets (boucles)."""
    n = len(p)
    if closed:
        prev, nxt = np.roll(p, 1, axis=0), np.roll(p, -1, axis=0)
        m = roundness * (nxt - prev) / 2
        segs = [(p[k], p[(k + 1) % n], m[k], m[(k + 1) % n]) for k in range(n)]
    else:
        m = np.empty_like(p)
        m[1:-1] = roundness * (p[2:] - p[:-2]) / 2
        m[0] = roundness * (p[1] - p[0])
        m[-1] = roundness * (p[-1] - p[-2])
        segs = [(p[k], p[k + 1], m[k], m[k + 1]) for k in range(n - 1)]
    out = [p[0]]
    for a, b, ma, mb in segs:
        s = np.linspace(0, 1, _samples(a, b) + 1)[1:, None]
        h00, h10 = 2 * s ** 3 - 3 * s ** 2 + 1, s ** 3 - 2 * s ** 2 + s
        h01, h11 = -2 * s ** 3 + 3 * s ** 2, s ** 3 - s ** 2
        out.extend(h00 * a + h10 * ma + h01 * b + h11 * mb)
    return np.array(out)


def _basis(p: np.ndarray, closed: bool) -> np.ndarray:
    """B-spline cubique uniforme (ne passe pas par les sommets : très douce)."""
    if closed:
        ctrl = np.vstack([p[-1:], p, p[:2]])
    else:
        ctrl = np.vstack([p[:1], p[:1], p, p[-1:], p[-1:]])
    out = []
    for k in range(len(ctrl) - 3):
        p0, p1, p2, p3 = ctrl[k:k + 4]
        s = np.linspace(0, 1, _samples(p1, p2) + 1)
        s = s[1:] if out else s
        s = s[:, None]
        b0 = (1 - s) ** 3 / 6
        b1 = (3 * s ** 3 - 6 * s ** 2 + 4) / 6
        b2 = (-3 * s ** 3 + 3 * s ** 2 + 3 * s + 1) / 6
        b3 = s ** 3 / 6
        out.extend(b0 * p0 + b1 * p1 + b2 * p2 + b3 * p3)
    return np.array(out)


def _natural(p: np.ndarray, closed: bool) -> np.ndarray:
    from scipy.interpolate import CubicSpline
    if len(p) < 3:
        return p.copy()
    pts = np.vstack([p, p[:1]]) if closed else p
    k = np.arange(len(pts), dtype=float)
    cs = CubicSpline(k, pts, bc_type="periodic" if closed else "natural")
    per = [_samples(pts[j], pts[j + 1]) for j in range(len(pts) - 1)]
    s = np.concatenate([[0.0]] + [j + np.linspace(0, 1, m + 1)[1:] for j, m in enumerate(per)])
    return cs(s)


def _step(p: np.ndarray, closed: bool) -> np.ndarray:
    pts = np.vstack([p, p[:1]]) if closed else p
    out = [pts[0]]
    for a, b in zip(pts[:-1], pts[1:]):
        mx = (a[0] + b[0]) / 2
        out += [(mx, a[1]), (mx, b[1]), b]
    return np.array(out, dtype=float)


def _squircle(p: np.ndarray, closed: bool, radius: float, smoothing: float) -> np.ndarray:
    """Polygone à coins arrondis (« squircle »).

    radius (0..1) : part de chaque côté utilisée par l'arrondi (1 = les arrondis se
    rejoignent au milieu des côtés). smoothing (0..1) : 0 = arrondi proche d'un arc
    de cercle ; 1 = arrondi étiré sur les côtés, à courbure plus progressive
    (comme les icônes d'iOS).
    """
    n = len(p)
    radius = float(np.clip(radius, 0.0, 1.0))
    smoothing = float(np.clip(smoothing, 0.0, 1.0))
    if radius <= 0 or n < 3:
        return np.vstack([p, p[:1]]) if closed else p.copy()
    k_handle = 0.5523 * (1 - 0.45 * smoothing)       # poignées de Bézier
    stretch = 1.0 + 0.6 * smoothing                   # l'arrondi empiète plus sur les côtés
    idx = range(n) if closed else range(1, n - 1)
    corners = {}
    for k in idx:
        v, a, b = p[k], p[k - 1], p[(k + 1) % n]
        la, lb = np.hypot(*(a - v)), np.hypot(*(b - v))
        if la < 1e-9 or lb < 1e-9:
            continue
        ua, ub = (a - v) / la, (b - v) / lb
        d = min(radius * min(la, lb) / 2 * stretch, min(la, lb) / 2)
        s, e = v + ua * d, v + ub * d
        c1, c2 = v + ua * d * (1 - k_handle), v + ub * d * (1 - k_handle)
        tt = np.linspace(0, 1, max(6, int(math.ceil(d / 1.5))) + 1)[:, None]
        corners[k] = ((1 - tt) ** 3 * s + 3 * (1 - tt) ** 2 * tt * c1
                      + 3 * (1 - tt) * tt ** 2 * c2 + tt ** 3 * e)
    out = []
    order = list(range(n)) + ([0] if closed else [])
    for k in order:
        if k in corners and not (closed and k == 0 and out):
            out.extend(corners[k])
        elif closed and k == 0 and out:
            out.append(corners[0][0] if 0 in corners else p[0])
        else:
            out.append(p[k])
    return np.array(out)


def interpolate(p: np.ndarray, closed: bool, curve: str, roundness: float,
                corner_radius: float = 0.5, corner_smoothing: float = 0.5) -> np.ndarray:
    if len(p) < 2:
        return p.copy()
    if curve == "linear":
        return np.vstack([p, p[:1]]) if closed else p.copy()
    if curve == "cardinal":
        return _cardinal(p, closed, roundness)
    if curve == "basis":
        return _basis(p, closed)
    if curve == "natural":
        return _natural(p, closed)
    if curve == "step":
        return _step(p, closed)
    if curve == "squircle":
        return _squircle(p, closed, corner_radius, corner_smoothing)
    raise ValueError(f"courbe inconnue : {curve}")


# --------------------------------------------------------------------------
# Rognage à la page
# --------------------------------------------------------------------------

def clip_to_rect(drawing: Drawing, w: float, h: float) -> Drawing:
    """Coupe les traits au bord de la page (0..w, 0..h), en ajoutant les points
    d'intersection exacts (Liang-Barsky)."""
    out: Drawing = []
    for poly in drawing:
        inside = (poly[:, 0] >= 0) & (poly[:, 0] <= w) & (poly[:, 1] >= 0) & (poly[:, 1] <= h)
        if inside.all():
            out.append(poly)
            continue
        cur: list = []
        for a, b in zip(poly[:-1], poly[1:]):
            seg = _clip_segment(a, b, w, h)
            if seg is None:
                if len(cur) > 1:
                    out.append(np.array(cur))
                cur = []
                continue
            s, e = seg
            if not cur or not np.allclose(cur[-1], s):
                if len(cur) > 1:
                    out.append(np.array(cur))
                cur = [s]
            cur.append(e)
            if not np.allclose(e, b):          # on sort de la page
                out.append(np.array(cur))
                cur = []
        if len(cur) > 1:
            out.append(np.array(cur))
    return out


def _clip_segment(a, b, w, h):
    d = b - a
    t0, t1 = 0.0, 1.0
    for p, q in ((-d[0], a[0]), (d[0], w - a[0]), (-d[1], a[1]), (d[1], h - a[1])):
        if p == 0:
            if q < 0:
                return None
        else:
            r = q / p
            if p < 0:
                t0 = max(t0, r)
            else:
                t1 = min(t1, r)
            if t0 > t1:
                return None
    return a + t0 * d, a + t1 * d


# --------------------------------------------------------------------------
# Générateur
# --------------------------------------------------------------------------

@dataclass
class ArtParams:
    quantity: int = 25
    sides: int = 5
    curve: str = "cardinal"
    roundness: float = 1.0
    scale: str = "i+i*7"
    rotation: str = "10*sin(i/2)"
    x: str = "w/2"
    y: str = "h/2"
    min_radius: float = 10.0
    max_radius: float = 60.0
    randomize: bool = False
    vary_each: bool = False        # sommets aléatoires différents pour chaque forme
    seed: int = 1
    start_angle: float = 0.0
    arc_extent: float = 360.0
    clip: bool = True              # rogner au bord de la page
    corner_radius: float = 0.5     # squircle : 0..1
    corner_smoothing: float = 0.5  # squircle : 0..1
    shape_source: str = "polygon"  # "polygon" ou "custom" (SVG personnalisé)
    custom_path: str = ""          # chemin SVG (d) de la forme personnalisée, normalisé
    custom_name: str = ""          # nom du fichier d'origine (pour mémoire)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)


def page_size(paper_w: float, paper_h: float) -> tuple[float, float]:
    """Page virtuelle : PAGE_W de large, même proportion que la feuille."""
    return PAGE_W, PAGE_W * paper_h / paper_w


def generate(prm: ArtParams, paper_mm: tuple[float, float]) -> tuple[Drawing, tuple[float, float]]:
    """Génère le dessin (unités de la page virtuelle) et renvoie aussi la taille de la page."""
    return generate_page(prm, *page_size(*paper_mm))


def generate_page(prm: ArtParams, w: float, h: float) -> tuple[Drawing, tuple[float, float]]:
    f_scale, f_rot = compile_formula(prm.scale), compile_formula(prm.rotation)
    f_x, f_y = compile_formula(prm.x), compile_formula(prm.y)
    rng = np.random.default_rng(int(prm.seed))
    funcs = _functions(rng)
    n = max(1, int(prm.quantity))
    sides = max(2, int(prm.sides))
    extent = float(np.clip(prm.arc_extent, 1.0, 360.0))
    closed = extent >= 359.999
    nv = sides if closed else sides + 1
    step = (360.0 / sides) if closed else extent / sides
    base_angles = prm.start_angle + step * np.arange(nv)
    lo, hi = sorted((float(prm.min_radius), float(prm.max_radius)))
    shared_jitter = rng.uniform(lo, hi, nv) if prm.randomize else None
    custom = custom_shape(prm.custom_path) if prm.shape_source == "custom" else None
    if prm.shape_source == "custom" and not custom:
        raise ValueError("Aucune forme personnalisée : chargez d'abord un SVG.")

    drawing: Drawing = []
    for i in range(n):
        var = dict(i=float(i), n=float(n), t=i / (n - 1) if n > 1 else 0.0, w=w, h=h,
                   pi=math.pi, e=math.e, tau=2 * math.pi, phi=(1 + 5 ** 0.5) / 2)
        sc, rot = f_scale(var, funcs), f_rot(var, funcs)
        cx, cy = f_x(var, funcs), f_y(var, funcs)
        if any(math.isnan(v) for v in (sc, rot, cx, cy)):
            continue                                  # ex. log(0) : forme ignorée
        if custom is not None:
            # forme personnalisée : rayon 1 -> (échelle + rayon min), puis rotation
            size = sc + lo
            ca, sa = math.cos(math.radians(rot)), math.sin(math.radians(rot))
            rotm = np.array([[ca, sa], [-sa, ca]])
            for sub_path in custom:
                drawing.append(sub_path @ rotm * size + (cx, cy))
            continue
        if prm.randomize:
            jitter = rng.uniform(lo, hi, nv) if prm.vary_each else shared_jitter
            radii = sc + jitter
        else:
            radii = np.full(nv, sc + lo)
        a = np.radians(base_angles + rot)
        pts = np.column_stack([cx + radii * np.cos(a), cy + radii * np.sin(a)])
        drawing.append(interpolate(pts, closed, prm.curve, prm.roundness,
                                   prm.corner_radius, prm.corner_smoothing))
    if prm.clip:
        drawing = clip_to_rect(drawing, w, h)
    return drawing, (w, h)


# --------------------------------------------------------------------------
# Forme personnalisée (SVG)
# --------------------------------------------------------------------------

MAX_CUSTOM_POINTS = 1500


def normalize_shape(drawing: Drawing, max_points: int = MAX_CUSTOM_POINTS) -> Drawing:
    """Centre la forme sur l'origine et la ramène à un rayon maximal de 1 ;
    rééchantillonne pour ne pas dépasser `max_points` au total."""
    from .geometry import resample_uniform
    polys = [np.asarray(p, float) for p in drawing if len(p) > 1]
    if not polys:
        return []
    allp = np.vstack(polys)
    center = (allp.min(axis=0) + allp.max(axis=0)) / 2
    polys = [p - center for p in polys]
    rmax = max(float(np.hypot(*p.T).max()) for p in polys) or 1.0
    polys = [p / rmax for p in polys]
    total = sum(float(np.hypot(*np.diff(p, axis=0).T).sum()) for p in polys)
    if sum(len(p) for p in polys) > max_points and total > 0:
        step = total / max_points
        polys = [resample_uniform(p, step) for p in polys]
    return [p for p in polys if len(p) > 1]


def shape_to_path(drawing: Drawing) -> str:
    """Tracé normalisé -> attribut « d » compact (M/L, 4 décimales)."""
    parts = []
    for p in drawing:
        pts = " ".join(f"{x:.4f},{y:.4f}" for x, y in p)
        parts.append(f"M{pts.replace(' ', ' L', 1)}" if len(p) > 1 else "")
    return " ".join(x for x in parts if x)


def custom_shape(d: str) -> Drawing:
    """Attribut « d » (format produit par shape_to_path) -> polylignes."""
    out: Drawing = []
    for chunk in re.split(r"[Mm]", d or ""):
        nums = re.findall(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", chunk)
        if len(nums) >= 4:
            out.append(np.array(nums, float).reshape(-1, 2))
    return out


def load_custom_svg(path) -> tuple[str, int]:
    """Lit un SVG, le normalise et renvoie (d, nombre de points)."""
    from .svg_io import read_svg
    shape = normalize_shape(read_svg(path))
    if not shape:
        raise ValueError("Aucun tracé trouvé dans ce SVG.")
    return shape_to_path(shape), sum(len(p) for p in shape)


# --------------------------------------------------------------------------
# Modèles (inspirés des exemples du guide Rad Lines) et « Surprise »
# --------------------------------------------------------------------------

PRESETS: dict[str, dict] = {
    "Défaut": dict(quantity=25, sides=5, curve="cardinal", roundness=1.0,
                   scale="i+i*7", rotation="10*sin(i/2)", min_radius=10),
    "Torsion": dict(quantity=36, sides=3, curve="linear", scale="i*8+20",
                    rotation="i*10", min_radius=0),
    "Organique": dict(quantity=30, sides=8, curve="cardinal", roundness=0.5, randomize=True,
                      seed=7, scale="i*9", rotation="i*3", min_radius=20, max_radius=70),
    "Spirale": dict(quantity=60, sides=4, curve="linear", scale="30", rotation="i*6",
                    x="w/2 + (10+4i)*cos(i/5)", y="h/2 + (10+4i)*sin(i/5)", min_radius=0),
    "Vortex triangulaire": dict(quantity=35, sides=3, curve="linear", scale="i*7",
                                rotation="i", start_angle=87, min_radius=10),
    "Hexagones en spirale": dict(quantity=24, sides=6, curve="cardinal", roundness=-1.3,
                                 scale="i*11", rotation="i*5", start_angle=55, min_radius=15),
    "Couronne": dict(quantity=27, sides=85, curve="natural", randomize=True, seed=3,
                     scale="i*10", rotation="0", min_radius=34, max_radius=50),
    "Pentagones dérivants": dict(quantity=31, sides=5, curve="linear", x="200+3i",
                                 scale="i*9", rotation="cos(i/8)*20log(i/3)", min_radius=10),
    "Blob dérivant": dict(quantity=28, sides=6, curve="cardinal", randomize=True, seed=11,
                          arc_extent=278, start_angle=71, scale="i*9", rotation="i*2",
                          x="w/2 - 60 + 4i", y="h/2 + 40 - 3i", min_radius=10, max_radius=50),
    "Coquillage": dict(quantity=44, sides=12, curve="cardinal", arc_extent=173,
                       scale="i*7", rotation="i*4", min_radius=10),
    "Escalier": dict(quantity=79, sides=8, curve="step", start_angle=323, arc_extent=89,
                     scale="i*4.5", rotation="i*2", min_radius=10),
    "Fleur": dict(quantity=40, sides=7, curve="cardinal", roundness=-1.3,
                  scale="i*7", rotation="i*4", min_radius=8),
    "Squircles": dict(quantity=30, sides=4, curve="squircle", corner_radius=0.8,
                      corner_smoothing=0.6, scale="i*9+10", rotation="i*3", min_radius=0),
    "Squircles en vague": dict(quantity=40, sides=6, curve="squircle", corner_radius=0.6,
                               corner_smoothing=1.0, scale="i*7", rotation="20*sin(i/4)",
                               x="w/2 + 30*sin(i/5)", min_radius=10),
}


def preset(name: str) -> ArtParams:
    return ArtParams(**PRESETS[name])


def surprise(seed: int | None = None) -> ArtParams:
    """Un dessin au hasard (reproductible si `seed` est donné)."""
    r = np.random.default_rng(seed)
    pick = lambda xs: xs[int(r.integers(len(xs)))]  # noqa: E731
    k = float(r.choice([5, 6, 7, 8, 9, 10, 12]))
    p = ArtParams(
        quantity=int(r.integers(15, 80)),
        sides=int(pick([3, 4, 5, 6, 7, 8, 12, 24, 60])),
        curve=pick(list(CURVES)),
        roundness=float(np.round(pick([1.0, 0.5, 0.8, -0.6, -1.3, 1.5]), 2)),
        scale=pick([f"i*{k:g}", f"i*{k:g}+20", f"{k:g}i+15*sin(i/3)", f"sqrt(i)*{k * 6:g}",
                    f"i*{k:g}*(1+0.3*sin(i/4))"]),
        rotation=pick(["i*3", "i*7", "10*sin(i/2)", "20*sin(i/5)", "i*i/10",
                       "30*noise(i/8)", "cos(i/8)*20log(i+1)"]),
        x=pick(["w/2", "w/2", "w/2 + 3i", "w/2 + 40*sin(i/6)"]),
        y=pick(["h/2", "h/2", "h/2 - 2i", "h/2 + 40*cos(i/6)"]),
        min_radius=float(r.integers(0, 30)),
        max_radius=float(r.integers(30, 90)),
        randomize=bool(r.random() < 0.4),
        seed=int(r.integers(1, 9999)),
        start_angle=float(r.integers(0, 90)),
        arc_extent=float(pick([360, 360, 360, 278, 173, 220])),
    )
    return p


def params_from_svg(path) -> ArtParams:
    """Relit les réglages enregistrés dans un SVG créé par AAD2027 (<desc>)."""
    import xml.etree.ElementTree as ET
    root = ET.parse(path).getroot()
    for el in root.iter():
        if el.tag.endswith("desc") and el.text and "{" in el.text:
            data = json.loads(el.text[el.text.index("{"):])
            known = {k: v for k, v in data.items() if k in ArtParams.__dataclass_fields__}
            return ArtParams(**known)
    raise ValueError("Ce SVG ne contient pas de réglages de création AAD2027.")

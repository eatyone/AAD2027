"""Génération de GCODE pour le traceur (CNC Shield V3 + firmware GRBL Servo).

Particularités de la machine :
- l'axe Z est un servomoteur : « M3 S500 » baisse le stylo, « M5 » le relève
  (commandes réglables) ; une courte pause laisse au servo le temps de bouger ;
- le tracé se fait « on path » : le stylo suit exactement les traits.

Optimisation des déplacements à vide (stylo levé) :
1. nettoyage : points doublés retirés, traits simplifiés (Douglas-Peucker,
   tolérance réglable, 0,02 mm par défaut) ;
2. ordre « plus proche voisin » : depuis la position du stylo, on va au trait
   le plus proche, en le prenant dans le sens le plus court ; un trait fermé
   commence au point le plus proche du stylo ;
3. amélioration « 2-opt » : on inverse des séquences de traits tant que cela
   raccourcit les trajets à vide (dans un temps limité) ;
4. les traits qui se touchent sont enchaînés sans lever le stylo.

Coordonnées : les dessins sont en mm sur la feuille, origine en haut à gauche,
Y vers le bas. La machine a par défaut son origine en bas à gauche, Y vers le
haut (réglable : haut-gauche ou centre de la feuille, plus un décalage).
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from scipy.spatial import cKDTree

from .geometry import Drawing

ORIGINS = {
    "bottom_left": "Bas gauche (Y vers le haut)",
    "top_left": "Haut gauche (Y vers le bas)",
    "center": "Centre de la feuille (Y vers le haut)",
}
OPTIMIZE = {
    "full": "Poussée (plus proche voisin + 2-opt)",
    "nearest": "Rapide (plus proche voisin)",
    "none": "Aucune (ordre du dessin)",
}
SPEED_RANGE = (500, 5000)


@dataclass
class GcodeParams:
    draw_speed: int = 2000          # mm/min, stylo baissé
    travel_speed: int = 4000        # mm/min, stylo levé
    pen_down: str = "M3 S500"
    pen_up: str = "M5"
    pen_delay_ms: int = 150         # pause après chaque mouvement du stylo
    origin: str = "bottom_left"
    offset_x: float = 0.0           # décalage de la feuille sur la machine (mm)
    offset_y: float = 0.0
    optimize: str = "full"
    join_tolerance: float = 0.05    # mm : traits enchaînés sans lever le stylo
    simplify: float = 0.02          # mm : tolérance de simplification (0 = aucune)
    min_length: float = 0.0         # mm : traits plus courts ignorés
    return_home: bool = True        # retour à l'origine à la fin
    opt_time: float = 4.0           # secondes maximum pour le 2-opt
    pen_change: bool = True         # SVG hachuré : pause entre hachures et contours
    pen_change_cmd: str = "M0"      # commande de pause (GRBL : reprise par Cycle Start / ~)
    pen_change_park: str = "origin" # "origin" (tête ramenée à l'origine) ou "here" (sur place)
    decimals: int = 3
    # surface que le traceur peut atteindre depuis son origine (mm, 0 = sans limite)
    max_x: float = 0.0
    max_y: float = 0.0


@dataclass
class Stats:
    paths: int = 0
    pen_lifts: int = 0
    draw_mm: float = 0.0
    travel_mm: float = 0.0
    travel_before_mm: float = 0.0   # trajets à vide dans l'ordre du dessin
    seconds: float = 0.0
    lines: int = 0
    pen_changes: int = 0            # pauses pour changer de stylo
    outside_mm: float = 0.0         # longueur tracée hors de la surface de travail
    travels: list = field(default_factory=list, repr=False)   # [(départ, arrivée)] en mm feuille

    def summary(self) -> str:
        gain = (1 - self.travel_mm / self.travel_before_mm) * 100 if self.travel_before_mm else 0
        gain_txt = f"−{gain:.0f} %" if gain >= 0.5 else "déjà optimal"
        m, s = divmod(int(round(self.seconds)), 60)
        h, m = divmod(m, 60)
        dur = f"{h} h {m:02d} min" if h else f"{m} min {s:02d} s"
        change = f" · {self.pen_changes} changement(s) de stylo" if self.pen_changes else ""
        return (f"{self.paths} traits, {self.pen_lifts} levers de stylo{change} · tracé "
                f"{self.draw_mm / 1000:.1f} m · à vide {self.travel_mm / 1000:.2f} m "
                f"({gain_txt}) · durée estimée {dur}"
                + (f" · ⚠ {self.outside_mm:.0f} mm hors de la surface de travail"
                   if self.outside_mm > 0.05 else ""))


# --------------------------------------------------------------------------
# Préparation des traits
# --------------------------------------------------------------------------

def _length(p: np.ndarray) -> float:
    return float(np.hypot(*np.diff(p, axis=0).T).sum()) if len(p) > 1 else 0.0


def clean(drawing: Drawing, simplify: float = 0.02, min_length: float = 0.0) -> Drawing:
    out: Drawing = []
    for p in drawing:
        p = np.asarray(p, float)
        if len(p) < 2:
            continue
        keep = np.r_[True, np.hypot(*np.diff(p, axis=0).T) > 1e-6]
        p = p[keep]
        if len(p) < 2:
            continue
        if simplify > 0 and len(p) > 2:
            closed = np.allclose(p[0], p[-1])
            q = cv2.approxPolyDP(p.astype(np.float32).reshape(-1, 1, 2), simplify, False)
            q = q.reshape(-1, 2).astype(float)
            q[0], q[-1] = p[0], p[-1]
            if closed:
                q[-1] = q[0]
            p = q
        if min_length > 0 and _length(p) < min_length:
            continue
        out.append(p)
    return out


def _is_closed(p: np.ndarray, tol: float) -> bool:
    return len(p) > 2 and math.hypot(*(p[0] - p[-1])) <= tol


def _rotate_closed(p: np.ndarray, k: int) -> np.ndarray:
    """Trait fermé qui commence au sommet k."""
    if k == 0:
        return p
    ring = p[:-1]
    ring = np.roll(ring, -k, axis=0)
    return np.vstack([ring, ring[:1]])


# --------------------------------------------------------------------------
# Optimisation de l'ordre
# --------------------------------------------------------------------------

def travel_length(paths: Drawing, start=(0.0, 0.0)) -> float:
    pos = np.asarray(start, float)
    total = 0.0
    for p in paths:
        total += math.hypot(*(p[0] - pos))
        pos = p[-1]
    return total


def order_nearest(paths: Drawing, start=(0.0, 0.0), tol: float = 0.05) -> Drawing:
    """Plus proche voisin : trait le plus proche, dans le bon sens ; un trait
    fermé commence à son sommet le plus proche."""
    n = len(paths)
    if n == 0:
        return []
    closed = [_is_closed(p, tol) for p in paths]
    # points d'entrée possibles : extrémités (traits ouverts) ou tous les sommets (fermés)
    pts, owner, which = [], [], []
    for i, p in enumerate(paths):
        if closed[i]:
            idx = np.arange(len(p) - 1)
            pts.append(p[:-1])
        else:
            idx = np.array([0, len(p) - 1])
            pts.append(p[[0, -1]])
        owner.append(np.full(len(idx), i))
        which.append(idx)
    pts = np.vstack(pts)
    owner = np.concatenate(owner)
    which = np.concatenate(which)
    tree = cKDTree(pts)
    used = np.zeros(n, bool)
    pos = np.asarray(start, float)
    out: Drawing = []
    k = 16
    for _ in range(n):
        found = -1
        kk = k
        while found < 0:
            kk = min(kk, len(pts))
            _, cand = tree.query(pos, k=kk)
            cand = np.atleast_1d(cand)
            for c in cand:
                if c < len(pts) and not used[owner[c]]:
                    found = c
                    break
            if found < 0:
                if kk >= len(pts):
                    break
                kk *= 4
        i = owner[found]
        used[i] = True
        p = paths[i]
        v = which[found]
        if closed[i]:
            p = _rotate_closed(p, int(v))
        elif v != 0:
            p = p[::-1]
        out.append(p)
        pos = p[-1]
    return out


def two_opt(paths: Drawing, start=(0.0, 0.0), time_limit: float = 4.0, tol: float = 0.05,
            neighbours: int = 10) -> Drawing:
    """Amélioration 2-opt de l'ordre (avec inversion du sens des traits),
    guidée par les voisins proches et limitée dans le temps."""
    n = len(paths)
    if n < 4:
        return list(paths)
    paths = list(paths)
    deadline = time.monotonic() + time_limit
    entry = np.array([p[0] for p in paths])
    exit_ = np.array([p[-1] for p in paths])
    # position fictive 0 = point de départ ; la tournée ne revient pas au départ
    improved = True
    while improved and time.monotonic() < deadline:
        improved = False
        for a in range(-1, n - 2):
            if time.monotonic() > deadline:
                break
            xa = np.asarray(start, float) if a < 0 else exit_[a]
            ea1 = entry[a + 1]
            d_old_a = math.hypot(*(xa - ea1))
            if d_old_a < 1e-9:
                continue
            # candidats b : traits dont la sortie est proche de xa (après inversion,
            # la sortie de b devient l'entrée du segment inversé)
            cands = _near_exits(exit_, xa, neighbours)
            for b in cands:
                if b <= a + 1:
                    continue
                xb = exit_[b]
                d_old_b = math.hypot(*(xb - entry[b + 1])) if b + 1 < n else 0.0
                d_new_a = math.hypot(*(xa - xb))
                d_new_b = math.hypot(*(ea1 - entry[b + 1])) if b + 1 < n else 0.0
                if d_new_a + d_new_b < d_old_a + d_old_b - 1e-6:
                    seg = [p[::-1] if not _is_closed(p, tol) else p for p in paths[a + 1:b + 1][::-1]]
                    paths[a + 1:b + 1] = seg
                    entry[a + 1:b + 1] = [p[0] for p in seg]
                    exit_[a + 1:b + 1] = [p[-1] for p in seg]
                    improved = True
                    break
    return paths


def _near_exits(exit_: np.ndarray, x: np.ndarray, k: int) -> np.ndarray:
    d = np.hypot(exit_[:, 0] - x[0], exit_[:, 1] - x[1])
    k = min(k, len(d))
    return np.argpartition(d, k - 1)[:k]


def reanchor_closed(paths: Drawing, start=(0.0, 0.0), tol: float = 0.05) -> Drawing:
    """Après réordonnancement, chaque trait fermé recommence au plus près du stylo."""
    pos = np.asarray(start, float)
    out = []
    for p in paths:
        if _is_closed(p, tol):
            k = int(np.argmin(np.hypot(*(p[:-1] - pos).T)))
            p = _rotate_closed(p, k)
        out.append(p)
        pos = p[-1]
    return out


def optimize(drawing: Drawing, mode: str = "full", start=(0.0, 0.0), tol: float = 0.05,
             time_limit: float = 4.0) -> Drawing:
    if mode == "none":
        return list(drawing)
    paths = order_nearest(drawing, start, tol)
    if mode == "full":
        paths = two_opt(paths, start, time_limit, tol)
        paths = reanchor_closed(paths, start, tol)
    return paths


def join_contiguous(paths: Drawing, tol: float) -> list[list[np.ndarray]]:
    """Regroupe les traits consécutifs qui se touchent (pas de lever de stylo)."""
    groups: list[list[np.ndarray]] = []
    for p in paths:
        if tol > 0 and groups and math.hypot(*(groups[-1][-1][-1] - p[0])) <= tol:
            groups[-1].append(p)
        else:
            groups.append([p])
    return groups


# --------------------------------------------------------------------------
# Écriture du GCODE
# --------------------------------------------------------------------------

def _transform(prm: GcodeParams, page_mm: tuple[float, float]):
    pw, ph = page_mm
    if prm.origin == "top_left":
        return lambda x, y: (x + prm.offset_x, y + prm.offset_y)
    if prm.origin == "center":
        return lambda x, y: (x - pw / 2 + prm.offset_x, ph / 2 - y + prm.offset_y)
    return lambda x, y: (x + prm.offset_x, ph - y + prm.offset_y)      # bas gauche


def reach_rect(prm: GcodeParams, page_mm: tuple[float, float]):
    """Surface de travail du traceur (prm.max_x × prm.max_y depuis son origine),
    exprimée sur la feuille : (x0, y0, x1, y1) en mm, ou None sans limite. Un
    côté à 0 n'est pas limité. Avec l'origine au centre, la surface est centrée."""
    mx, my = float(prm.max_x or 0), float(prm.max_y or 0)
    if mx <= 0 and my <= 0:
        return None
    big = 1e6
    pw, ph = page_mm
    ox, oy = prm.offset_x, prm.offset_y
    if prm.origin == "center":
        hx, hy = (mx / 2 if mx > 0 else big), (my / 2 if my > 0 else big)
        return (pw / 2 - ox - hx, ph / 2 + oy - hy, pw / 2 - ox + hx, ph / 2 + oy + hy)
    X1 = mx if mx > 0 else big
    Y1 = my if my > 0 else big
    x0, x1 = -ox, X1 - ox
    if prm.origin == "top_left":
        return (x0, -oy, x1, Y1 - oy)
    return (x0, ph + oy - Y1, x1, ph + oy)                       # bas gauche


def outside_length(drawing: Drawing, rect) -> float:
    """Longueur des traits (mm) qui sortent du rectangle `rect`."""
    if rect is None:
        return 0.0
    x0, y0, x1, y1 = rect
    tot = 0.0
    eps = 1e-6
    for p in drawing:
        p = np.asarray(p, float)
        if len(p) < 2:
            continue
        out = (p[:, 0] < x0 - eps) | (p[:, 0] > x1 + eps) | (p[:, 1] < y0 - eps) | \
            (p[:, 1] > y1 + eps)
        if not out.any():
            continue
        seg = np.hypot(*np.diff(p, axis=0).T)
        tot += float(seg[out[:-1] | out[1:]].sum())
    return tot


def machine_start(prm: GcodeParams, page_mm: tuple[float, float]) -> tuple[float, float]:
    """Position de départ du stylo (origine machine), exprimée sur la feuille."""
    pw, ph = page_mm
    if prm.origin == "top_left":
        return (-prm.offset_x, -prm.offset_y)
    if prm.origin == "center":
        return (pw / 2 - prm.offset_x, ph / 2 + prm.offset_y)
    return (-prm.offset_x, ph + prm.offset_y)


def build(drawing_mm: Drawing, page_mm: tuple[float, float], prm: GcodeParams,
          title: str = "", layers: list[Drawing] | None = None,
          layer_names: list[str] | None = None) -> tuple[str, Stats]:
    """Construit le GCODE d'un dessin (mm sur la feuille). Renvoie (texte, stats).

    `layers` : plusieurs passes tracées l'une après l'autre (ex. hachures puis
    contours), chacune optimisée à part. Entre deux passes, si `prm.pen_change`
    est actif, le stylo est levé, la tête va à la position de changement et le
    programme s'arrête (`prm.pen_change_cmd`, M0 par défaut) pour changer de stylo.
    """
    lo, hi = SPEED_RANGE
    draw_f = int(min(max(prm.draw_speed, lo), hi))
    travel_f = int(min(max(prm.travel_speed, lo), hi))
    start = machine_start(prm, page_mm)
    layers = [drawing_mm] if layers is None else layers
    names = layer_names or [f"passe {i + 1}" for i in range(len(layers))]
    tf = _transform(prm, page_mm)
    nd = int(prm.decimals)
    fmt = lambda v: f"{v:.{nd}f}".rstrip("0").rstrip(".") if nd else f"{v:.0f}"  # noqa: E731
    pause = f"G4 P{prm.pen_delay_ms / 1000:.3f}".rstrip("0").rstrip(".") if prm.pen_delay_ms else None
    multi = len(layers) > 1

    st = Stats()
    reach = reach_rect(prm, page_mm)
    st.outside_mm = sum(outside_length(l, reach) for l in layers)
    out = [f"; AAD2027 — {title}".rstrip(" —"),
           f"; {datetime.now():%Y-%m-%d %H:%M} · feuille {page_mm[0]:g} × {page_mm[1]:g} mm · "
           f"origine : {ORIGINS.get(prm.origin, prm.origin)} · "
           f"décalage X{prm.offset_x:g} Y{prm.offset_y:g}",
           f"; tracé F{draw_f} · à vide F{travel_f} · stylo : « {prm.pen_down} » / « {prm.pen_up} »"]
    if multi:
        out.append(f"; {len(layers)} passes : " + ", puis ".join(names)
                   + (f" — pause « {prm.pen_change_cmd} » entre deux passes pour changer de stylo"
                      if prm.pen_change else ""))
    if reach is not None:
        out.append(f"; surface de travail : {prm.max_x or '∞'} × {prm.max_y or '∞'} mm"
                   + (f" — ATTENTION : {st.outside_mm:.0f} mm de tracé en dehors"
                      if st.outside_mm > 0.05 else ""))
    out += ["G21 ; millimètres", "G90 ; coordonnées absolues", prm.pen_up + " ; stylo levé"]
    if pause:
        out.append(pause)
    pos = np.asarray(start, float)
    first_layer = True
    for li, (layer, name) in enumerate(zip(layers, names)):
        paths = clean(layer, prm.simplify, prm.min_length)
        if not paths:
            continue
        if multi:
            if not first_layer and prm.pen_change:
                # changement de stylo : stylo levé, tête garée, pause programme
                if prm.pen_change_park == "origin":
                    park = np.asarray(start, float)
                    st.travel_mm += math.hypot(*(park - pos))
                    st.travels.append((tuple(pos), tuple(park)))
                    out.append(f"G1 X0 Y0 F{travel_f} ; position de changement de stylo")
                    pos = park
                out.append(f"; ===== CHANGEMENT DE STYLO : {name} =====")
                out.append(f"{prm.pen_change_cmd} ; pause : changez de stylo puis relancez "
                           f"(Cycle Start / ~)")
                st.pen_changes += 1
            out.append(f"; ----- passe {li + 1} : {name} -----")
        first_layer = False
        st.travel_before_mm += travel_length(paths, tuple(pos))
        paths = optimize(paths, prm.optimize, tuple(pos), prm.join_tolerance, prm.opt_time)
        groups = join_contiguous(paths, prm.join_tolerance)
        st.paths += len(paths)
        st.pen_lifts += len(groups)
        for grp in groups:
            first = grp[0][0]
            st.travel_mm += math.hypot(*(first - pos))
            st.travels.append((tuple(pos), tuple(first)))
            x, y = tf(*first)
            out.append(f"G1 X{fmt(x)} Y{fmt(y)} F{travel_f}")
            out.append(prm.pen_down)
            if pause:
                out.append(pause)
            feed = f" F{draw_f}"
            for k, p in enumerate(grp):
                pts = p[1:] if k == 0 or math.hypot(*(p[0] - grp[k - 1][-1])) < 1e-9 else p
                for px, py in pts:
                    x, y = tf(px, py)
                    out.append(f"G1 X{fmt(x)} Y{fmt(y)}{feed}")
                    feed = ""
                st.draw_mm += _length(p)
            out.append(prm.pen_up)
            if pause:
                out.append(pause)
            pos = grp[-1][-1]
    if prm.return_home:
        back = math.hypot(*(np.asarray(start) - pos))
        st.travel_mm += back
        st.travel_before_mm += back
        out.append(f"G1 X0 Y0 F{travel_f} ; retour à l'origine")
    out.append(prm.pen_up)
    st.seconds = (st.draw_mm / draw_f + st.travel_mm / travel_f) * 60 \
        + 2 * st.pen_lifts * prm.pen_delay_ms / 1000
    st.lines = len(out)
    return "\n".join(out) + "\n", st


def write(path: str | Path, drawing_mm: Drawing, page_mm: tuple[float, float],
          prm: GcodeParams, title: str = "", layers=None, layer_names=None) -> tuple[Path, Stats]:
    text, st = build(drawing_mm, page_mm, prm, title, layers, layer_names)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path, st


def svg_to_drawing_mm(path: str | Path) -> tuple[Drawing, tuple[float, float]]:
    """Lit un SVG quelconque et renvoie ses traits en mm et la taille de sa page."""
    from svgelements import SVG
    from .svg_io import read_svg
    px_to_mm = 25.4 / 96                         # svgelements travaille à 96 points/pouce
    svg = SVG.parse(str(path))
    w, h = float(svg.width or 0) * px_to_mm, float(svg.height or 0) * px_to_mm
    drawing = [p * px_to_mm for p in read_svg(path, curve_step=0.5 / px_to_mm)]
    if not w or not h:
        pts = np.vstack(drawing) if drawing else np.zeros((1, 2))
        w, h = float(pts[:, 0].max()), float(pts[:, 1].max())
    return drawing, (w, h)


# --------------------------------------------------------------------------
# Lecture d'un GCODE (prévisualisation)
# --------------------------------------------------------------------------

@dataclass
class Preview:
    """Mouvements d'un GCODE, replacés sur la feuille (mm, Y vers le bas).

    Pour chaque mouvement i : start[i] -> end[i], draw[i] (stylo baissé) et
    t_end[i] (temps écoulé à la fin du mouvement, en secondes).
    """
    start: np.ndarray
    end: np.ndarray
    draw: np.ndarray
    t_end: np.ndarray
    page_mm: tuple[float, float]
    origin: str
    draw_mm: float = 0.0
    travel_mm: float = 0.0
    pen_lifts: int = 0
    lines: int = 0
    unknown: int = 0            # lignes non reconnues (ignorées)
    layer: np.ndarray | None = None   # passe de chaque mouvement (0, 1… : change à chaque pause)
    pauses: list = field(default_factory=list)   # [(n° du mouvement, temps en s)] des pauses M0/M1

    @property
    def seconds(self) -> float:
        return float(self.t_end[-1]) if len(self.t_end) else 0.0

    def __len__(self) -> int:
        return len(self.start)


def _header_info(text: str):
    """Format, origine et décalage notés dans l'en-tête d'un GCODE d'AAD2027."""
    import re
    page = origin = None
    off = (0.0, 0.0)
    for line in text.splitlines()[:6]:
        m = re.search(r"feuille ([\d.]+) × ([\d.]+) mm", line)
        if m:
            page = (float(m.group(1)), float(m.group(2)))
        for key, label in ORIGINS.items():
            if f"origine : {label}" in line:
                origin = key
        m = re.search(r"décalage X(-?[\d.]+) Y(-?[\d.]+)", line)
        if m:
            off = (float(m.group(1)), float(m.group(2)))
    return page, origin, off


def parse(text: str, prm: GcodeParams | None = None,
          page_mm: tuple[float, float] | None = None) -> Preview:
    """Relit un GCODE et rejoue ses mouvements.

    Le format, l'origine et le décalage sont lus dans l'en-tête (fichiers
    d'AAD2027) ; sinon ceux de `prm` / `page_mm` sont utilisés. Le stylo est
    baissé par la commande `prm.pen_down` (ou toute commande M3) et levé par
    `prm.pen_up` (ou M5).
    """
    prm = prm or GcodeParams()
    h_page, h_origin, h_off = _header_info(text)
    page = h_page or page_mm or (297.0, 420.0)
    origin = h_origin or prm.origin
    offx, offy = h_off if h_page else (prm.offset_x, prm.offset_y)
    pw, ph = page
    if origin == "top_left":
        to_page = lambda X, Y: (X - offx, Y - offy)                       # noqa: E731
    elif origin == "center":
        to_page = lambda X, Y: (X - offx + pw / 2, ph / 2 - (Y - offy))   # noqa: E731
    else:
        to_page = lambda X, Y: (X - offx, ph - (Y - offy))                # noqa: E731
    down_cmd, up_cmd = prm.pen_down.strip().upper(), prm.pen_up.strip().upper()

    X = Y = 0.0
    feed = 1000.0
    pen = False
    t = 0.0
    starts, ends, draws, times = [], [], [], []
    unknown = lifts = 0
    n_lines = 0
    layer, layers, pauses = 0, [], []
    for raw in text.splitlines():
        code = raw.split(";")[0].split("(")[0].strip().upper()
        if not code:
            continue
        n_lines += 1
        if code == down_cmd or (code.startswith("M3") and code != up_cmd):
            if not pen:
                lifts += 1
            pen = True
            continue
        if code == up_cmd or code.startswith("M5"):
            pen = False
            continue
        if code.split()[0] in ("M0", "M00", "M1", "M01") or code == prm.pen_change_cmd.strip().upper():
            pauses.append((len(starts), t))            # pause : changement de stylo
            layer += 1
            continue
        words = {}
        for w in code.split():
            try:
                words[w[0]] = float(w[1:])
            except ValueError:
                pass
        g = words.get("G")
        if g == 4:
            t += words.get("P", 0.0)
            continue
        if g in (0, 1) or ("X" in words or "Y" in words) and g is None:
            if "F" in words:
                feed = max(words["F"], 1e-6)
            nx, ny = words.get("X", X), words.get("Y", Y)
            if (nx, ny) != (X, Y):
                a, b = to_page(X, Y), to_page(nx, ny)
                d = math.hypot(nx - X, ny - Y)
                t += d / feed * 60
                starts.append(a)
                ends.append(b)
                draws.append(pen)
                times.append(t)
                layers.append(layer)
            X, Y = nx, ny
            continue
        # commandes sans mouvement, sans effet sur le dessin
        if g in (17, 20, 21, 54, 90, 91, 92, 94) or code in ("M2", "M30") or code.startswith("$"):
            continue
        unknown += 1                 # ex. arcs G2/G3, G28 : signalés, non dessinés
    start = np.array(starts, float).reshape(-1, 2)
    end = np.array(ends, float).reshape(-1, 2)
    draw = np.array(draws, bool)
    seg = np.hypot(*(end - start).T) if len(start) else np.zeros(0)
    return Preview(start, end, draw, np.array(times, float), page, origin,
                   draw_mm=float(seg[draw].sum()), travel_mm=float(seg[~draw].sum()),
                   pen_lifts=lifts, lines=n_lines, unknown=unknown,
                   layer=np.array(layers, int), pauses=pauses)


def read_preview(path, prm: GcodeParams | None = None, page_mm=None) -> Preview:
    return parse(Path(path).read_text(encoding="utf-8", errors="replace"), prm, page_mm)

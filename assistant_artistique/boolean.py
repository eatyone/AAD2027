"""Opérations booléennes entre calques (assemblage sans superposition).

Pour qu'un calque B (ex. la création) ne passe jamais sur un calque A (ex. la
vectorisation), on calcule l'« empreinte » de A sur la feuille, puis on coupe
les traits de B qui y entrent.

Empreinte (carte fine de la feuille, ≈ 0,1 mm par pixel) :

- « strokes » (traits) : les traits de A, à l'épaisseur du stylo ;
- « zone » : la surface occupée par A — les traits, puis les espaces entre eux
  plus petits que `fill_mm` sont bouchés et les trous intérieurs remplis
  (une spirale devient un disque plein, un contour devient la silhouette) ;

puis élargie de ½ épaisseur de stylo + `clearance_mm`, pour que les deux encres
restent séparées d'au moins `clearance_mm`.
"""

from __future__ import annotations

import math

import cv2
import numpy as np

from .geometry import Drawing

MAX_PIXELS = 8_000_000          # taille maximale de la carte (≈ 0,1 mm en A3)
MODES = ("strokes", "zone")


def resolution(page_mm: tuple[float, float]) -> float:
    """Taille d'un pixel de la carte (mm) : 0,1 mm, ou plus si la feuille est grande."""
    pw, ph = page_mm
    return max(0.1, math.sqrt(pw * ph / MAX_PIXELS))


def _disk(radius_px: float) -> np.ndarray | None:
    r = int(math.ceil(radius_px))
    if r <= 0:
        return None
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


def rasterize(drawing_mm: Drawing, page_mm: tuple[float, float], res: float,
              pen_mm: float) -> np.ndarray:
    """Dessine les traits (épaisseur du stylo) sur une carte de la feuille."""
    pw, ph = page_mm
    w, h = int(math.ceil(pw / res)) + 1, int(math.ceil(ph / res)) + 1
    img = np.zeros((h, w), np.uint8)
    thick = max(1, int(round(pen_mm / res)))
    pts = [np.round(p / res * 16).astype(np.int32).reshape(-1, 1, 2)
           for p in drawing_mm if len(p) > 1]
    if pts:
        cv2.polylines(img, pts, False, 255, thickness=thick, lineType=cv2.LINE_8, shift=4)
    for p in drawing_mm:                      # points isolés
        if len(p) == 1:
            x, y = np.round(p[0] / res).astype(int)
            cv2.circle(img, (int(x), int(y)), max(1, thick // 2), 255, -1)
    return img


def fill_holes(mask: np.ndarray) -> np.ndarray:
    """Remplit les zones entièrement entourées (non reliées au bord)."""
    h, w = mask.shape
    pad = np.zeros((h + 2, w + 2), np.uint8)
    pad[1:-1, 1:-1] = mask
    flood = pad.copy()
    ff = np.zeros((h + 4, w + 4), np.uint8)
    cv2.floodFill(flood, ff, (0, 0), 255)
    holes = cv2.bitwise_not(flood)[1:-1, 1:-1]
    return cv2.bitwise_or(mask, holes)


def footprint(drawing_mm: Drawing, page_mm: tuple[float, float], pen_mm: float,
              mode: str = "zone", fill_mm: float = 3.0, clearance_mm: float = 1.0,
              res: float | None = None, extra=None) -> tuple[np.ndarray, float]:
    """Empreinte d'un calque (carte uint8 0/255) et taille du pixel (mm).

    `extra` : fonction (forme de la carte, res) -> carte à ajouter à la zone
    avant l'élargissement (ex. la silhouette du sujet détouré)."""
    if mode not in MODES:
        raise ValueError(f"Mode inconnu : {mode} (choix : {', '.join(MODES)})")
    res = res or resolution(page_mm)
    mask = rasterize(drawing_mm, page_mm, res, pen_mm)
    if mode == "zone":
        k = _disk(fill_mm / 2 / res)
        if k is not None:
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k)
        mask = fill_holes(mask)
    if extra is not None:
        mask = cv2.bitwise_or(mask, extra(mask.shape, res))
    k = _disk((pen_mm / 2 + clearance_mm) / res)
    if k is not None:
        mask = cv2.dilate(mask, k)
    return mask, res


def place_image_mask(alpha: np.ndarray, rect_mm: tuple[float, float, float, float],
                     shape: tuple[int, int], res: float, threshold: float = 0.5) -> np.ndarray:
    """Pose un masque d'image (0..1) dans la carte de la feuille, à sa place en mm."""
    out = np.zeros(shape, np.uint8)
    left, top, iw, ih = rect_mm
    x0, y0 = int(round(left / res)), int(round(top / res))
    w, h = max(1, int(round(iw / res))), max(1, int(round(ih / res)))
    m = cv2.resize((alpha > threshold).astype(np.uint8) * 255, (w, h),
                   interpolation=cv2.INTER_NEAREST)
    H, W = shape
    xa, ya, xb, yb = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
    if xb > xa and yb > ya:
        out[ya:yb, xa:xb] = m[ya - y0:yb - y0, xa - x0:xb - x0]
    return out


def densify(poly: np.ndarray, max_seg: float) -> np.ndarray:
    if len(poly) < 2:
        return poly
    seg = np.diff(poly, axis=0)
    n = np.maximum(1, np.ceil(np.hypot(*seg.T) / max_seg).astype(int))
    if (n == 1).all():
        return poly
    idx = np.repeat(np.arange(len(seg)), n)                       # segment de chaque point
    t = (np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)) / n[idx]
    return np.vstack([poly[idx] + seg[idx] * t[:, None], poly[-1:]])


def cut(drawing_mm: Drawing, mask: np.ndarray, res: float, keep_inside: bool = False) -> Drawing:
    """Coupe les traits : garde ce qui est hors de l'empreinte (ou dedans)."""
    h, w = mask.shape
    out: Drawing = []
    for poly in drawing_mm:
        p = densify(np.asarray(poly, float), res)
        ix = np.clip(np.round(p[:, 0] / res).astype(int), 0, w - 1)
        iy = np.clip(np.round(p[:, 1] / res).astype(int), 0, h - 1)
        inside = mask[iy, ix] > 0
        keep = inside if keep_inside else ~inside
        if keep.all():
            out.append(np.asarray(poly, float))
            continue
        edges = np.diff(np.r_[0, keep.astype(np.int8), 0])
        for a, b in zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)):
            if b - a >= 2:
                out.append(simplify(p[a:b], res / 2))
    return out


def simplify(poly: np.ndarray, tolerance: float) -> np.ndarray:
    """Retire les points superflus (ajoutés pour la découpe) sans déformer le
    trait de plus de `tolerance` (algorithme de Douglas-Peucker)."""
    if len(poly) < 3:
        return poly
    pts = cv2.approxPolyDP(poly.astype(np.float32).reshape(-1, 1, 2), tolerance, False)
    out = pts.reshape(-1, 2).astype(np.float64)
    out[0], out[-1] = poly[0], poly[-1]
    return out


def subtract(cutter_mm: Drawing, target_mm: Drawing, page_mm: tuple[float, float],
             pen_mm: float, mode: str = "zone", fill_mm: float = 3.0,
             clearance_mm: float = 1.0, extra=None) -> Drawing:
    """target − cutter : les traits de `target` qui entrent dans l'empreinte de
    `cutter` sont supprimés."""
    if not cutter_mm or not target_mm:
        return list(target_mm)
    mask, res = footprint(cutter_mm, page_mm, pen_mm, mode, fill_mm, clearance_mm,
                          extra=extra)
    return cut(target_mm, mask, res)

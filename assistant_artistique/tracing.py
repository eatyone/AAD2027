"""Contour par séparation de couleurs (vect2.pde + BLOBables.pde).

L'image postérisée est découpée en une séparation par couleur ; dans chaque
séparation on cherche les zones connexes (blobs) d'au moins MIN_BLOB_PIXELS
pixels et on relève leurs contours extérieurs et intérieurs (trous).
OpenCV remplace ici la bibliothèque diewald_CV_kit.
"""

from __future__ import annotations

import cv2
import numpy as np

from .config import FRAME, MIN_BLOB_PIXELS
from .geometry import Drawing


def build_separations(img: np.ndarray) -> dict[tuple[int, ...], np.ndarray]:
    """Une image binaire (uint8 0/255) par couleur présente dans l'image (trace_buildSeps)."""
    flat = img.reshape(-1, img.shape[-1])
    colours, inverse = np.unique(flat, axis=0, return_inverse=True)
    inverse = inverse.reshape(img.shape[:2])
    return {tuple(int(v) for v in c): np.where(inverse == i, 255, 0).astype(np.uint8)
            for i, c in enumerate(colours)}


def blob_contours(sep: np.ndarray, min_pixels: int = MIN_BLOB_PIXELS) -> list[np.ndarray]:
    """Contours (extérieurs + trous) des blobs d'au moins `min_pixels` pixels."""
    n, labels, stats, _ = cv2.connectedComponentsWithStats(sep, connectivity=8)
    keep = np.zeros(n, dtype=bool)
    keep[1:] = stats[1:, cv2.CC_STAT_AREA] >= min_pixels
    if not keep.any():
        return []
    mask = keep[labels].astype(np.uint8) * 255
    contours, _ = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    return [c.reshape(-1, 2).astype(np.float64) for c in contours]


def trace_image(img: np.ndarray, frame: int = FRAME,
                min_pixels: int = MIN_BLOB_PIXELS, skip_colours=()) -> Drawing:
    """Trace les contours de toutes les séparations, centrés dans le cadre.

    `skip_colours` : couleurs à ne pas tracer (ex. le blanc d'un fond détouré :
    sinon le bord de l'image apparaîtrait comme un cadre). Les frontières de ces
    zones restent tracées depuis les zones voisines."""
    h, w = img.shape[:2]
    offset = np.array([(frame - w) // 2, (frame - h) // 2], dtype=np.float64)
    drawing: Drawing = []
    skip = {tuple(int(v) for v in c) for c in skip_colours}
    for colour, sep in build_separations(img).items():
        if colour in skip:
            continue
        for contour in blob_contours(sep, min_pixels):
            if len(contour) <= 2:
                continue
            closed = np.vstack([contour, contour[:1]])   # contour fermé
            drawing.append(closed + offset)
    return drawing

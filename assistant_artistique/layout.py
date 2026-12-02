"""Mise en page : place le dessin (en pixels du cadre) sur une feuille A5..A2 (en mm)."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .config import FRAME, PAPER_FORMATS
from .geometry import Drawing


@dataclass(frozen=True)
class PageLayout:
    paper: str
    width_mm: float
    height_mm: float
    scale: float            # mm par pixel
    x0_px: float            # coin haut-gauche de l'image dans le cadre (px)
    y0_px: float
    left_mm: float          # coin haut-gauche de l'image sur la feuille (mm)
    top_mm: float
    image_w_px: int
    image_h_px: int
    orientation: str = "portrait"

    def to_mm(self, drawing: Drawing) -> Drawing:
        """Convertit un tracé du cadre (px) vers la feuille (mm)."""
        a = np.array([self.x0_px, self.y0_px])
        b = np.array([self.left_mm, self.top_mm])
        return [(p - a) * self.scale + b for p in drawing]

    def mm_to_fraction(self, pts_mm) -> np.ndarray:
        """Points de la feuille (mm) → fractions de l'image (0..1)."""
        x, y, w, h = self.image_rect_mm
        return (np.asarray(pts_mm, float) - (x, y)) / (max(w, 1e-9), max(h, 1e-9))

    def fraction_to_mm(self, pts) -> np.ndarray:
        x, y, w, h = self.image_rect_mm
        return np.asarray(pts, float) * (w, h) + (x, y)

    @property
    def image_rect_mm(self) -> tuple[float, float, float, float]:
        return (self.left_mm, self.top_mm,
                self.image_w_px * self.scale, self.image_h_px * self.scale)


def paper_size(paper: str, orientation: str = "portrait") -> tuple[float, float]:
    """Largeur × hauteur de la feuille en mm ; en paysage, le grand côté est horizontal."""
    try:
        w, h = PAPER_FORMATS[paper]
    except KeyError:
        raise ValueError(f"Format inconnu : {paper} (choix : {', '.join(PAPER_FORMATS)})") from None
    if orientation == "landscape":
        return (max(w, h), min(w, h))
    if orientation != "portrait":
        raise ValueError(f"Orientation inconnue : {orientation} (portrait ou landscape)")
    return (min(w, h), max(w, h))


def image_rect(image_shape: tuple[int, ...], frame: int = FRAME) -> tuple[float, float, float, float]:
    """Rectangle (x0, y0, w, h) occupé par l'image dans le cadre, en px."""
    h, w = image_shape[:2]
    return (frame - w) // 2, (frame - h) // 2, w, h


def drawing_rect(drawing: Drawing) -> tuple[float, float, float, float]:
    """Boîte englobante (x0, y0, w, h) d'un tracé."""
    pts = np.vstack([p for p in drawing if len(p)])
    (x0, y0), (x1, y1) = pts.min(axis=0), pts.max(axis=0)
    return x0, y0, max(x1 - x0, 1e-9), max(y1 - y0, 1e-9)


def usable_rect(page_mm, margin_mm: float, area=None) -> tuple[float, float, float, float]:
    """Zone où placer un dessin : la feuille moins ses marges, limitée à la
    surface de travail du traceur `area` (x0, y0, x1, y1 sur la feuille)."""
    pw, ph = page_mm
    x0, y0, x1, y1 = margin_mm, margin_mm, pw - margin_mm, ph - margin_mm
    if area is not None:
        ax0, ay0, ax1, ay1 = area
        x0, y0, x1, y1 = max(x0, ax0), max(y0, ay0), min(x1, ax1), min(y1, ay1)
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        raise ValueError("Pas de place pour le dessin : marge trop grande pour ce format, "
                         "ou surface de travail hors de la feuille.")
    return x0, y0, x1, y1


def compute_layout(rect: tuple[float, float, float, float], paper: str,
                   margin_mm: float, orientation: str = "portrait", area=None) -> PageLayout:
    """Le rectangle `rect` (en px : x0, y0, largeur, hauteur) est agrandi au
    maximum dans la feuille, marges déduites (et dans la surface de travail
    `area` du traceur, si elle est donnée), et centré."""
    x0, y0, w, h = rect
    pw, ph = paper_size(paper, orientation)
    ux0, uy0, ux1, uy1 = usable_rect((pw, ph), margin_mm, area)
    scale = min((ux1 - ux0) / w, (uy1 - uy0) / h)
    return PageLayout(
        paper=paper, width_mm=pw, height_mm=ph, scale=scale,
        x0_px=x0, y0_px=y0,
        left_mm=(ux0 + ux1 - w * scale) / 2, top_mm=(uy0 + uy1 - h * scale) / 2,
        image_w_px=w, image_h_px=h, orientation=orientation,
    )


def framed_layout(rect: tuple[float, float, float, float], paper: str, margin_mm: float,
                  orientation: str = "portrait", zoom: float = 1.0,
                  offset_mm: tuple[float, float] = (0.0, 0.0), area=None) -> PageLayout:
    """Comme compute_layout, puis agrandi / réduit (`zoom`, 1 = ajusté à la
    feuille) autour du centre de la feuille et déplacé de `offset_mm`."""
    lay = compute_layout(rect, paper, margin_mm, orientation, area)
    if zoom == 1.0 and tuple(offset_mm) == (0.0, 0.0):
        return lay
    scale = lay.scale * max(float(zoom), 1e-3)
    w, h = lay.image_w_px * scale, lay.image_h_px * scale
    cx = lay.left_mm + lay.image_w_px * lay.scale / 2
    cy = lay.top_mm + lay.image_h_px * lay.scale / 2
    return PageLayout(
        paper=lay.paper, width_mm=lay.width_mm, height_mm=lay.height_mm, scale=scale,
        x0_px=lay.x0_px, y0_px=lay.y0_px,
        left_mm=cx - w / 2 + float(offset_mm[0]),
        top_mm=cy - h / 2 + float(offset_mm[1]),
        image_w_px=lay.image_w_px, image_h_px=lay.image_h_px, orientation=orientation,
    )

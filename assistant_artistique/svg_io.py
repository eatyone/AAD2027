"""Lecture et écriture SVG (SVG.pde, GeoLoad.pde)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .config import SHAPE_LEN, SVG_SIZE, SVG_STROKE

FRAME_STROKE = 0.01       # épaisseur du cadre de feuille (repère, non tracé)
from .geometry import Drawing, fit_height


def _fmt(v: float) -> str:
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def write_svg(path: str | Path, drawing: Drawing, width: float = SVG_SIZE,
              height: float | None = None, unit: str = "px",
              max_vertices: int = SHAPE_LEN, stroke_width: float | None = None,
              desc: str | None = None,
              frame: tuple[float, float, float, float] | None = None,
              layers: list | None = None, stroke: str | None = None) -> Path:
    """Écrit un tracé en SVG, une <polyline> par polyligne.

    `width` x `height` est la taille du document dans l'unité `unit` ; les
    coordonnées du tracé sont exprimées dans cette même unité (viewBox).
    Une polyligne de plus de `max_vertices` sommets est découpée en plusieurs
    <polyline> ; le dernier point de chaque morceau est répété au début du
    suivant pour que le trait reste continu.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    height = width if height is None else height
    w, h = _fmt(width), _fmt(height)
    sw = f' stroke-width="{_fmt(stroke_width)}"' if stroke_width else ""
    lines = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" '
        '"http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">',
        f'<svg width="{w}{unit}" height="{h}{unit}" viewBox="0 0 {w} {h}" '
        'xmlns="http://www.w3.org/2000/svg" version="1.1">',
    ]
    if desc:
        from xml.sax.saxutils import escape
        lines.append(f"  <desc>{escape(desc)}</desc>")
    if frame is not None:
        # trait très fin : même la boîte « visuelle » (trait compris) garde la
        # taille exacte du format
        fx, fy, fw, fh = (_fmt(v) for v in frame)
        lines.append(f'  <rect id="cadre" x="{fx}" y="{fy}" width="{fw}" height="{fh}" '
                     f'fill="none" stroke="{SVG_STROKE}" stroke-width="{FRAME_STROKE}"/>')
    def polylines(polys, stroke, indent="  "):
        for poly in polys:
            if len(poly) < 2:
                continue
            start = 0
            while start < len(poly) - 1:
                chunk = poly[start:start + max_vertices]
                pts = " ".join(f"{_fmt(x)},{_fmt(y)}" for x, y in chunk)
                lines.append(f'{indent}<polyline fill="none" stroke="{stroke}"{sw} '
                             f'points="{pts}"/>')
                start += max_vertices - 1
    if layers:
        # un groupe (calque) par stylo, dans sa couleur
        from xml.sax.saxutils import quoteattr
        for name, color, polys in layers:
            ident = "".join(c if c.isalnum() else "-" for c in name.lower()).strip("-")
            lines.append(f'  <g id={quoteattr(ident)} inkscape:label={quoteattr(name)} '
                         f'inkscape:groupmode="layer">')
            polylines(polys, color, "    ")
            lines.append("  </g>")
        lines[2] = lines[2].replace('version="1.1">', 'version="1.1" xmlns:inkscape='
                                    '"http://www.inkscape.org/namespaces/inkscape">')
    else:
        polylines(drawing, stroke or SVG_STROKE)
    lines.append("</svg>")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def read_svg(path: str | Path, curve_step: float = 1.0) -> Drawing:
    """Lit n'importe quel SVG et le convertit en polylignes.

    Les courbes sont aplaties avec un point environ tous les `curve_step`
    pixels. Nécessite le paquet `svgelements`.
    """
    from svgelements import SVG, Close, Move, Path as SvgPath, Shape

    drawing: Drawing = []
    svg = SVG.parse(str(path))
    for element in svg.elements():
        if not isinstance(element, Shape):
            continue
        if getattr(element, "id", None) == "cadre":      # cadre de feuille d'EATYone
            continue
        p = SvgPath(element)
        if len(p) == 0:
            continue
        current: list[tuple[float, float]] = []
        for seg in p:
            if isinstance(seg, Move):
                if len(current) > 1:
                    drawing.append(np.array(current))
                current = [(seg.end.x, seg.end.y)]
                continue
            if isinstance(seg, Close):
                if current:
                    current.append(current[0])
                continue
            length = seg.length(error=1e-3) or 0.0
            n = max(1, int(np.ceil(length / curve_step))) if length else 1
            for t in np.linspace(0, 1, n + 1)[1:]:
                pt = seg.point(t)
                current.append((pt.x, pt.y))
        if len(current) > 1:
            drawing.append(np.array(current))
    return drawing


def geo_load(path: str | Path) -> Drawing:
    """GeoLoad() : importe un SVG externe et le met à 800 px de haut."""
    return fit_height(read_svg(path), 800.0)

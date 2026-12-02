"""Point d'entrée.

    python -m assistant_artistique                 # interface graphique
    python -m assistant_artistique photo.jpg       # interface, image ouverte
    python -m assistant_artistique batch photo.jpg --vector spiral --art flow --merge
                                                   # sans interface : une vectorisation,
                                                   # une création, leur fusion
Les fichiers sont écrits dans <dossier de sortie>/<nom de l'image>/.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


NUM_PARAMS = ("brightness", "contrast", "blur", "posterize", "simplify", "amplitude", "distance", "wave_width",
              "smoothing", "flatten", "rounding", "angle", "simplify2",
              "stipple_points", "stipple_iterations", "hatch_angle", "shape_rotation")
FLOAT_PARAMS = ("stipple_gamma", "stipple_rmin", "stipple_rmax", "hatch_spacing")


def batch(argv: list[str]) -> int:
    from .config import PAPER_FORMATS, Params
    from .pipeline import Session

    ap = argparse.ArgumentParser(prog="assistant_artistique batch")
    ap.add_argument("image", type=Path)
    ap.add_argument("-o", "--output-dir", type=Path, default=Path("data"))
    d = Params()
    for name in NUM_PARAMS:
        ap.add_argument(f"--{name}", type=int, default=getattr(d, name))
    ap.add_argument("--pen-width", type=float, default=d.pen_width_mm,
                    help="épaisseur du trait en mm (0.1..15)")
    ap.add_argument("--exposure", type=float, default=0.0, help="exposition en IL (-3..3)")
    for name in FLOAT_PARAMS:
        ap.add_argument(f"--{name}", type=float, default=getattr(d, name))
    ap.add_argument("--stipple_fill", choices=["empty", "hatched"], default=d.stipple_fill)
    ap.add_argument("--stipple_shape", choices=["circle", "square", "triangle", "tsp",
                                                "voronoi", "cells", "delaunay"],
                    default=d.stipple_shape)
    ap.add_argument("--shape_random_rotation", action="store_true")
    ap.add_argument("--paper", choices=list(PAPER_FORMATS), default=d.paper)
    ap.add_argument("--landscape", action="store_true", help="feuille en paysage")
    ap.add_argument("--margin", type=float, default=d.margin_mm, help="marge en mm")
    ap.add_argument("--no-frame", action="store_true", help="ne pas tracer le cadre de la feuille")
    ap.add_argument("--filter-spiral", action="store_true",
                    help="utiliser blur/posterize pour la spirale (bouton Filter)")
    ap.add_argument("--cutout", choices=["ai", "grabcut"],
                    help="détourer l'image (fond blanc) avant de vectoriser")
    ap.add_argument("--vector", choices=["spiral", "lines", "stipple", "outline", "sketch", "streamlines",
                                         "none"],
                    default="spiral", help="vectorisation à produire")
    from .generators import GENERATORS
    ap.add_argument("--art", choices=list(GENERATORS), help="générer aussi une création")
    ap.add_argument("--art-preset", help="modèle de la création (nom exact)")
    ap.add_argument("--merge", action="store_true",
                    help="fusionner la vectorisation et la création (zone soustraite)")
    ap.add_argument("--gcode", action="store_true",
                    help="générer le GCODE de tous les SVG produits")
    ap.add_argument("--speed", type=int, default=2000, help="vitesse de tracé (500..5000 mm/min)")
    ap.add_argument("--travel-speed", type=int, default=4000,
                    help="vitesse à vide (500..5000 mm/min)")
    ap.add_argument("--project", type=Path,
                    help="enregistrer aussi le projet (.AAD), à rouvrir dans l'application")
    a = ap.parse_args(argv)

    s = Session(output_dir=a.output_dir)
    for name in NUM_PARAMS:
        setattr(s.params, name, getattr(a, name))
    s.params.paper, s.params.margin_mm = a.paper, a.margin
    if a.landscape:
        s.params.orientation = "landscape"
    s.params.exposure = a.exposure
    for name in (*FLOAT_PARAMS, "stipple_fill", "stipple_shape", "shape_random_rotation"):
        setattr(s.params, name, getattr(a, name))
    s.params.pen_width_mm = a.pen_width
    s.params.draw_frame = not a.no_frame
    s.open_image(a.image)
    if a.cutout:
        s.params.cutout_method = a.cutout
        s.compute_cutout()
    if a.filter_spiral:
        s.apply_filter()
    steps = []
    if a.vector != "none":
        steps.append(("Vectorisation", {"spiral": s.make_spiral, "lines": s.make_lines,
                                        "stipple": s.make_stipple,
                                        "outline": s.make_outline,
                                        "sketch": s.make_sketch,
                                        "streamlines": s.make_streamlines}[a.vector]))
    if a.art:
        from .generators import preset
        if a.art_preset:
            s.set_art(a.art, preset(a.art, a.art_preset))
        else:
            s.art_kind = a.art
        steps.append(("Création", s.make_art))
    if a.merge:
        steps.append(("Fusion", s.merge_layers))
    for label, fn in steps:
        r = fn()
        print(f"{label}: {len(r.drawing)} tracés -> {r.svg_path}")
    if a.merge:
        print(f"Création après l'opération booléenne -> {s.results['art_cut'].svg_path}")
    if a.gcode:
        s.gcode.draw_speed, s.gcode.travel_speed = a.speed, a.travel_speed
        for _kind, path, st in s.make_gcode():
            print(f"GCODE -> {path}\n   {st.summary()}")
    if a.project:
        print(f"Projet -> {s.save_project(a.project)}")
    return 0


def main() -> int:
    argv = sys.argv[1:]
    if argv and argv[0] == "batch":
        return batch(argv[1:])
    from .gui import main as gui_main
    return gui_main([sys.argv[0], *argv])


if __name__ == "__main__":
    raise SystemExit(main())

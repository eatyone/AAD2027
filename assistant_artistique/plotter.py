"""Export des commandes du traceur (ExportQueue.pde).

Format du fichier texte, une commande par ligne :
    C14,END              lever le stylo
    C13,END              baisser le stylo
    C09,l1,l2,END        définir la position actuelle (longueurs de cordes)
    C17,l1,l2,v,END      aller aux longueurs de cordes l1 / l2

Le dessin arrive en millimètres sur la feuille ; la feuille est centrée
horizontalement entre les moteurs, son bord haut à `paper_top` mm.
"""

from __future__ import annotations

import math
from pathlib import Path

from .config import PlotterConfig
from .geometry import Drawing


def paper_origin(paper_w_mm: float, cfg: PlotterConfig) -> tuple[float, float]:
    """Position (mm, repère machine) du coin haut-gauche de la feuille."""
    if paper_w_mm > cfg.machine_width:
        raise ValueError(f"La feuille ({paper_w_mm:g} mm) est plus large que la "
                         f"machine ({cfg.machine_width:g} mm).")
    return (cfg.machine_width - paper_w_mm) / 2, cfg.paper_top


def to_cord_lengths(x: float, y: float, cfg: PlotterConfig) -> tuple[int, int]:
    """Point machine (mm) -> longueurs des cordes gauche et droite, en pas."""
    l1 = math.hypot(x, y)
    l2 = math.hypot(cfg.machine_width - x, y)
    scale = cfg.steps_range / cfg.machine_width
    return int(l1 * scale), int(l2 * scale)


def drawing_to_commands(drawing_mm: Drawing, paper_w_mm: float,
                        cfg: PlotterConfig) -> list[str]:
    ox, oy = paper_origin(paper_w_mm, cfg)
    cmds = ["C14,END", "C14,END", f"C09,{cfg.home[0]},{cfg.home[1]},END"]
    for poly in drawing_mm:
        if len(poly) == 0:
            continue
        cmds.append("C14,END")
        for j, (x, y) in enumerate(poly):
            l1, l2 = to_cord_lengths(float(x) + ox, float(y) + oy, cfg)
            cmds.append(f"C17,{l1},{l2},{cfg.speed},END")
            if j == 0:
                cmds.append("C13,END")
    cmds.append("C14,END")
    return cmds


def export_commands(path: str | Path, drawing_mm: Drawing, paper_w_mm: float,
                    cfg: PlotterConfig) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    cmds = drawing_to_commands(drawing_mm, paper_w_mm, cfg)
    path.write_text("\n".join(cmds) + "\n", encoding="utf-8")
    return path

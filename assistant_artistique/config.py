"""Constantes et réglages globaux (ex-variables globales du sketch Processing)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

# Cadre de travail : l'image est redimensionnée pour tenir dans un carré
# de FRAME x FRAME pixels, et les vecteurs sont centrés dans ce même carré.
FRAME = 900

# Dossier de sortie (équivalent du dossier DATA/ du sketch).
DEFAULT_OUTPUT_DIR = Path("data")
# Dossier de sortie de l'interface graphique : un dossier dans Documents,
# car une application empaquetée (.app) ne peut pas écrire dans son dossier.
GUI_OUTPUT_DIR = Path.home() / "Documents" / "AAD2027"

# SVG : taille du document et nombre maximal de sommets par <polyline>.
SVG_SIZE = 1600
SVG_STROKE = "#010101"
PEN_WIDTH_MM = 0.3          # épaisseur du trait par défaut, en mm
PEN_WIDTH_RANGE = (0.1, 15.0)
SHAPE_LEN = 1000

# Couleur de masque de la spirale : les pixels de cette couleur ne sont pas tracés.
SPIRAL_MASK = (255, 255, 255)
SPIRAL_DENSITY = 75.0

# Détection de blobs : surface minimale (en pixels) d'une zone à contourer.
MIN_BLOB_PIXELS = 10 * 10


# Formats de papier (portrait), largeur x hauteur en millimètres.
PAPER_FORMATS: dict[str, tuple[float, float]] = {
    "A5": (148.0, 210.0),
    "A4": (210.0, 297.0),
    "A3": (297.0, 420.0),
    "A2": (420.0, 594.0),
}
DEFAULT_PAPER = "A3"
ORIENTATIONS = {"portrait": "Portrait", "landscape": "Paysage"}        # le plus proche de l'ancienne sortie (~337 mm de large)
DEFAULT_MARGIN_MM = 10.0


@dataclass
class PlotterConfig:
    """Paramètres de conversion vers les commandes du traceur (ExportQueue.pde).

    Le dessin est exprimé en millimètres sur la feuille. La feuille est centrée
    horizontalement sur la machine, son bord haut à `paper_top` mm sous l'axe
    des moteurs. Chaque point est ensuite converti en longueurs de cordes
    gauche/droite (traceur suspendu type Polargraph).
    """

    machine_width: float = 500.0   # distance entre les moteurs, en mm
    paper_top: float = 225.0       # position du haut de la feuille, en mm
    steps_range: float = 1000.0    # map(l, 0, MachineWidth, 0, 1000)
    home: tuple[int, int] = (581, 580)  # commande C09 (position de départ)
    speed: int = 2                 # 3e argument de C17


@dataclass
class Params:
    """Valeurs des curseurs de l'interface."""

    brightness: int = 0    # -100..100 luminosité de l'image importée
    contrast: int = 0      # -100..100 contraste
    exposure: float = 0.0  # -3..+3 IL  exposition
    # détourage (fond blanc autour du sujet)
    cutout_enabled: bool = False
    cutout_method: str = "ai"       # "ai" (U²-Net) ou "grabcut"
    cutout_threshold: int = 50      # 5..95 %  seuil du masque
    cutout_grow: int = 0            # -20..20 px  élargir / resserrer le sujet
    cutout_feather: int = 2         # 0..10 px  adoucir le bord
    cutout_margin: int = 5          # 0..30 %  cadre de départ (GrabCut)
    cutout_keep_largest: bool = False
    cutout_fill_holes: bool = True
    blur: int = 0          # 0..8
    posterize: int = 2     # 2..32
    simplify: int = 0      # 0..50  (rééchantillonnage du contour, 0 = aucun)
    outline_smooth: int = 0  # 0..100 % adoucissement du contour simplifié
    # Sketch (traits continus qui « effacent » l'image)
    sketch_density: float = 75.0     # % de l'encre de l'image reproduite
    sketch_seg_min: float = 1.0      # longueur des segments (mm)
    sketch_seg_max: float = 10.0
    sketch_angles: int = 13          # « angle tests » : directions essayées à chaque pas
    sketch_squiggle: float = 100.0   # longueur max d'un trait continu (mm)
    sketch_deviation: float = 30.0   # % d'éclaircissement toléré avant de finir un trait
    sketch_erase: float = 140.0      # 0..255 éclaircissement sous chaque segment
    sketch_erase_width: float = 100.0  # % de l'épaisseur du stylo effacée
    sketch_direction: float = 0.0    # 0..100 préférence pour aller tout droit
    sketch_edges: float = 0.0        # 0..100 attirance des contours
    sketch_max_segments: int = 0     # nombre max de segments (0 : sans limite)
    sketch_start_min: float = -72.0  # directions permises au départ d'un trait (°)
    sketch_start_max: float = -52.0
    sketch_delta: float = 90.0       # virage max d'un segment au suivant (°, 360 : libre)
    sketch_shading: float = 45.0     # 0..100 : hachures dans les tons plus clairs que ce seuil
    sketch_shading_delta: float = 15.0  # virage max des hachures (°)
    sketch_seed: int = 1
    # Zones de détail : fondu entre la zone et le reste (mm). Hors des zones,
    # chaque réglage de REST_ATTRS peut avoir sa propre valeur (zone_rest).
    sketch_zone_feather: float = 8.0
    zone_rest: dict = field(default_factory=dict)
    outline_blur: int = 0            # 0..8 flou ajouté avant de tracer le contour
    wave_blur: float = 0.0           # mm : flou de l'image (spirale, lignes)
    # Lignes de flux (streamlines guidées par l'image)
    stream_min: float = 0.8          # écart dans le noir (mm)
    stream_max: float = 4.0          # écart dans le clair (mm)
    stream_gamma: float = 1.0
    stream_white: float = 96.0       # % de luminosité au-delà duquel rien n'est tracé
    stream_smooth: float = 2.0       # lissage du champ (mm)
    stream_edges: float = 100.0      # 0..100 influence des contours / dégradés
    stream_angle: float = 0.0        # direction de repli (°) dans les aplats
    stream_min_length: float = 3.0   # longueur min d'une ligne (mm)
    stream_max_length: float = 0.0   # longueur max (mm, 0 = sans limite)
    stream_seed: int = 1             # tirage des points de départ des lignes
    amplitude: int = 5     # 0..20  (spirale)
    distance: int = 5      # 5..30  (écart entre les spires)
    simplify2: int = 0     # 0..100 (rééchantillonnage de la spirale, 0 = aucun)
    # forme des vagues de la spirale (valeurs neutres = spirale d'origine)
    wave_width: int = 1    # 1..20   largeur des vagues (multiplicateur)
    smoothing: int = 0     # 0..30   lissage de l'amplitude le long du trajet (px)
    flatten: int = 0       # 0..100  aplatissement des vagues (%)
    rounding: int = 0      # 0..100  arrondi des pointes (%)
    angle: int = 0         # 0..180  orientation des lignes (degrés, mode Lines)
    # pointillisme adaptatif (tailles en mm sur la feuille)
    stipple_points: int = 4000      # 200..30000 nombre de cercles
    stipple_iterations: int = 20    # 0..60 relaxation de Lloyd
    stipple_gamma: float = 1.0      # 0.3..3 répartition des tons
    stipple_rmin: float = 0.3       # mm, rayon dans les zones claires
    stipple_rmax: float = 1.5       # mm, rayon dans les zones sombres
    stipple_no_overlap: bool = True # les cercles ne se touchent pas
    stipple_shape: str = "circle"   # circle, square, triangle, tsp, voronoi, cells, delaunay
    stipple_seed: int = 0           # tirage des points
    stipple_method: str = "lbg"     # "lbg" (Linde-Buzo-Gray, plus régulier) ou "lloyd"
    stipple_tsp_smooth: int = 0     # 0..4 passes d'arrondi du trait continu (TSP)
    stipple_cell_inset: float = 0.3 # mm : retrait des cellules de Voronoï séparées
    stipple_max_edge: float = 0.0   # mm : arête max (Delaunay) / taille max (cellules), 0 = tout
    shape_rotation: int = 0         # 0..180 degrés (carrés, triangles)
    shape_random_rotation: bool = False
    stipple_fill: str = "empty"     # "empty" (vides) ou "hatched" (hachurés)
    hatch_spacing: float = 0.4      # mm entre deux hachures
    hatch_angle: int = 45           # degrés
    paper: str = DEFAULT_PAPER
    orientation: str = "portrait"        # "portrait" ou "landscape" (paysage)
    pen_width_mm: float = PEN_WIDTH_MM   # 0.1..15 mm : épaisseur du trait (SVG + aperçu)
    draw_frame: bool = True              # cadre aux dimensions de la feuille dans les SVG
    margin_mm: float = DEFAULT_MARGIN_MM
    plotter: PlotterConfig = field(default_factory=PlotterConfig)


# Réglages qui peuvent différer dans les zones de détail et hors des zones,
# par style de vectorisation (les autres sont communs : écart et angle de la
# spirale et des lignes, nombre max de segments, méthode et rendu des points…)
REST_ATTRS: dict[str, tuple[str, ...]] = {
    "outline": ("simplify", "outline_smooth", "outline_blur"),
    "wave": ("amplitude", "wave_width", "smoothing", "flatten", "rounding", "wave_blur"),
    "stipple": ("stipple_points", "stipple_iterations", "stipple_gamma", "stipple_rmin",
                "stipple_rmax", "shape_rotation", "hatch_spacing", "hatch_angle"),
    "sketch": ("sketch_density", "sketch_angles", "sketch_seg_min", "sketch_seg_max",
               "sketch_squiggle", "sketch_deviation", "sketch_erase", "sketch_erase_width",
               "sketch_start_min", "sketch_start_max", "sketch_delta", "sketch_shading",
               "sketch_shading_delta", "sketch_direction", "sketch_edges"),
    "streamlines": ("stream_min", "stream_max", "stream_gamma", "stream_white",
                    "stream_smooth", "stream_edges", "stream_angle", "stream_min_length",
                    "stream_max_length"),
}
REST_ATTR_SET = frozenset(a for t in REST_ATTRS.values() for a in t)
# valeurs hors des zones tant qu'on ne les a pas réglées : plus grossières
REST_DEFAULTS: dict[str, float] = {
    "simplify": 12, "outline_smooth": 60, "outline_blur": 4,
    "wave_width": 3, "wave_blur": 3.0, "smoothing": 8,
    "stipple_points": 1000, "stipple_rmin": 0.6, "stipple_rmax": 2.5,
    "sketch_density": 40.0, "sketch_seg_min": 3.0, "sketch_seg_max": 18.0,
    "sketch_angles": 7, "sketch_squiggle": 250.0, "sketch_deviation": 45.0,
    "sketch_erase": 200.0,
    "stream_min": 2.0, "stream_max": 8.0, "stream_smooth": 6.0,
}

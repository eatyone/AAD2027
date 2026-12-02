"""Logique de l'application, sans interface (AssistantArtistiqueDigital23.pde).

Une Session garde l'image en cours, les tracés produits et les réglages.
L'interface ne fait qu'appeler ces méthodes ; on peut aussi les utiliser
depuis un script ou la ligne de commande.

Les tracés sont calculés en pixels du cadre de travail, puis mis à l'échelle
du format de papier choisi (en mm) au moment de l'export.

Fichiers : un dossier par image dans le dossier de sortie, qui contient
    <nom>_vectorisation.svg            la dernière vectorisation (spirale, lignes,
                                       pointillisme ou contour)
    <nom>_creation.svg                 la création
    <nom>_fusion.svg                   l'assemblage vectorisation + création
    <nom>_creation_apres_booleen.svg   la création après l'opération booléenne
Sans image, le dossier s'appelle « creation ».
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields, replace
from pathlib import Path

import cv2
import numpy as np

import random
import re

from . import art, boolean, gcode, svgedit, cutout, generators, imaging, stl3d, lines, spiral, stipple, svg_io, tracing
from .config import (DEFAULT_OUTPUT_DIR, ORIENTATIONS, PEN_WIDTH_RANGE, REST_ATTR_SET,
                     REST_DEFAULTS, Params)
from .geometry import Drawing, geo, smooth_drawing
from .layout import PageLayout, compute_layout, drawing_rect, framed_layout, image_rect, paper_size

# Vectorisations : une seule est gardée, la dernière calculée.
VECTOR_KINDS = ("spiral", "lines", "stipple", "outline", "sketch", "streamlines", "mix")
# Vectorisations qu'on peut mixer entre elles (gardées à part, même après une autre)
VECTOR_PARTS = ("outline", "spiral", "lines", "stipple", "sketch", "streamlines")
VECTOR_PART_LABELS = {"outline": "Contour", "spiral": "Spirale", "lines": "Lignes",
                      "stipple": "Pointillisme", "sketch": "Sketch",
                      "streamlines": "Lignes de flux"}
# Nom du fichier SVG produit pour chaque type de résultat
FILE_SUFFIX = {
    "spiral": "vectorisation", "lines": "vectorisation", "stipple": "vectorisation",
    "outline": "vectorisation", "mix": "vectorisation", "sketch": "vectorisation",
    "streamlines": "vectorisation",
    "art": "creation",
    "merge": "fusion",
    "art_cut": "creation_apres_booleen",
    "vector_cut": "vectorisation_apres_booleen",
    "svg_cut": "svg_apres_booleen",
    "import": "import",
    "svgfill": "hachures",
    "stl": "stl",
}
OUTPUTS = {k: (f"_{v}.svg",) for k, v in FILE_SUFFIX.items()}     # compatibilité
DEFAULT_PROJECT = "creation"            # dossier utilisé tant qu'aucune image n'est ouverte

# Calques assemblés, dans l'ordre de tracé : la création en fond, la vectorisation
# par-dessus (elle reste nette).
LAYERS = ("art", "spiral", "lines", "stipple", "outline")
LAYER_LABELS = {"art": "Création", "spiral": "Spirale", "lines": "Lignes",
                "stipple": "Pointillisme", "outline": "Contour", "mix": "Mix",
                "sketch": "Sketch", "streamlines": "Lignes de flux"}
# Masques de la création lors de l'assemblage
# Opération booléenne entre la création et la vectorisation
BOOLEANS = {"zone": "Soustraire la zone (aucun chevauchement)",
            "strokes": "Soustraire les traits",
            "none": "Aucune (superposer)"}
CUT_LAYERS = {"art": "La création", "vector": "La vectorisation"}
# Calques de l'assemblage (onglet Assemblage)
MERGE_LAYERS = {"vector": "Vectorisation", "art": "Création", "svg": "SVG édité"}
# Stylos du traceur (onglet Assemblage) : un stylo / une couleur par élément
PEN_COLORS = {1: ("noir", "#000000"), 2: ("bleu", "#1f5fd1"), 3: ("rouge", "#d62828"),
              4: ("vert", "#2a9d3c"), 5: ("orange", "#f08c00"), 6: ("violet", "#8e44ad"),
              7: ("marron", "#8b5a2b"), 8: ("gris", "#7a7a7a")}
PEN_ELEMENTS = {"vector": "Vectorisation", "art": "Création",
                "svg_contours": "SVG : contours", "svg_hatch": "SVG : hachures des formes",
                "svg_shadow": "SVG : ombres (contours)",
                "svg_shadow_hatch": "SVG : hachures des ombres"}
DEFAULT_PENS = {"vector": 1, "art": 1, "stl": 1, "stl_shadow": 1, "svg_contours": 2,
                "svg_hatch": 1, "svg_shadow": 2, "svg_shadow_hatch": 1}
# élément (stylo) de chaque type de tracé
KIND_ELEMENT = {**{k: "vector" for k in ("spiral", "lines", "stipple", "outline", "mix",
                                         "sketch", "streamlines",
                                         "vector_cut", "import")},
                "art": "art", "art_cut": "art", "stl": "stl", "svg_cut": "svg_contours"}


def pen_label(n: int) -> str:
    return f"Stylo {n} ({PEN_COLORS[n][0]})"


def pen_color(n: int) -> str:
    """Couleur du stylo dans les SVG et l'aperçu (le stylo 1 reste le noir habituel)."""
    return svg_io.SVG_STROKE if n == 1 else PEN_COLORS[n][1]
ART_MASKS = {"none": "Aucun (toute la page)", "image": "Dans l'image",
             "outside_image": "Hors de l'image", "subject": "Dans le sujet détouré",
             "background": "Autour du sujet détouré"}


def _clip_rect(drawing, rect, step: float):
    """Garde la partie des tracés qui est dans le rectangle (x0, y0, x1, y1)."""
    x0, y0, x1, y1 = rect
    out = []
    for poly in drawing:
        p = densify(np.asarray(poly, float), step)
        keep = (p[:, 0] >= x0) & (p[:, 0] <= x1) & (p[:, 1] >= y0) & (p[:, 1] <= y1)
        if keep.all():
            out.append(p)
            continue
        edges = np.diff(np.r_[0, keep.astype(np.int8), 0])
        for a, b in zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)):
            if b - a >= 2:
                out.append(p[a:b])
    return out


def densify(poly: np.ndarray, max_seg: float) -> np.ndarray:
    """Ajoute des points sur les segments trop longs (les sommets sont conservés)."""
    if len(poly) < 2:
        return poly
    seg = np.diff(poly, axis=0)
    n = np.maximum(1, np.ceil(np.hypot(*seg.T) / max_seg).astype(int))
    if (n == 1).all():
        return poly
    idx = np.repeat(np.arange(len(seg)), n)
    t = (np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)) / n[idx]
    return np.vstack([poly[idx] + seg[idx] * t[:, None], poly[-1:]])


@dataclass
class ArtPlace:
    """Placement de la création sur la feuille : taille (1 = ajustée), déplacement
    (mm), rotations autour des axes X, Y (le dessin bascule en 3D) et Z (dans le
    plan), en degrés ; perspective de 0 (vue lointaine) à 100 (très proche)."""
    scale: float = 1.0
    offset: tuple = (0.0, 0.0)
    rx: float = 0.0
    ry: float = 0.0
    rz: float = 0.0
    perspective: float = 0.0

    @property
    def is_identity(self) -> bool:
        return (self.scale == 1.0 and tuple(self.offset) == (0.0, 0.0) and not self.rx
                and not self.ry and not self.rz)


def place_3d(drawing, center, place: ArtPlace, size: float, px_per_mm: float):
    """Tourne le dessin (plan z = 0) autour de son centre, en 3D, et le projette
    (orthogonale, ou en perspective) ; puis taille et déplacement."""
    from scipy.spatial.transform import Rotation
    R = Rotation.from_euler("zyx", [place.rz, place.ry, place.rx], degrees=True).as_matrix()
    c = np.asarray(center, float)
    persp = min(max(float(place.perspective), 0.0), 100.0)
    dist = size * (1.2 + 20.0 * (1 - persp / 100) ** 2) if persp > 0 else None
    off = np.asarray(place.offset, float) * px_per_mm
    out = []
    for p in drawing:
        q = np.asarray(p, float) - c
        v = np.c_[q, np.zeros(len(q))] @ R.T
        xy = v[:, :2]
        if dist is not None:
            xy = xy * (dist / np.maximum(dist - v[:, 2:3], dist * 0.05))
        out.append(xy * place.scale + c + off)
    return out


@dataclass
class Result:
    """Ce que produit une opération : le tracé, sa mise en page et les fichiers."""
    kind: str
    drawing: Drawing            # en pixels du cadre
    layout: PageLayout
    drawing_mm: Drawing         # sur la feuille, en mm
    svg_path: Path
    desc: str | None = None     # réglages enregistrés dans le SVG (<desc>)




def _clip_lines(drawing: Drawing, zone, inside: bool) -> Drawing:
    """Garde les morceaux de tracé dans (ou hors de) la zone shapely."""
    import shapely
    from shapely.prepared import prep
    if zone is None or zone.is_empty:
        return list(drawing) if not inside else []
    out: Drawing = []
    prepared = prep(zone)
    for p in drawing:
        if len(p) < 2:
            continue
        ln = shapely.LineString(p)
        if inside and prepared.contains(ln):
            out.append(np.asarray(p))
            continue
        if not inside and prepared.disjoint(ln):
            out.append(np.asarray(p))
            continue
        g = ln.intersection(zone) if inside else ln.difference(zone)
        for part in getattr(g, "geoms", [g]):
            if part.geom_type == "LineString" and len(part.coords) > 1:
                out.append(np.asarray(part.coords))
    return out

def _poly_area(p: np.ndarray) -> float:
    x, y = p[:, 0], p[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1)))

@dataclass
class Session:
    output_dir: Path = DEFAULT_OUTPUT_DIR
    params: Params = field(default_factory=Params)

    image: np.ndarray | None = None          # imageImg (déjà tournée/redimensionnée)
    title: str = ""                          # nom du projet : tout est dans output_dir
    # cadrage de l'image (onglet Image)
    image_original: np.ndarray | None = None # photo d'origine (sens de la feuille)
    image_rotation: float = 0.0              # rotation libre (degrés, sens horaire)
    image_crop: tuple | None = None          # recadrage : x0, y0, x1, y1 (fractions)
    image_zoom: float = 1.0                  # taille sur la feuille (1 = ajustée)
    image_offset: tuple = (0.0, 0.0)         # déplacement sur la feuille (mm)
    image_name: str = ""
    image_path: Path | None = None
    filtered: np.ndarray | None = None       # filterImg
    results: dict[str, Result] = field(default_factory=dict)
    cutout_raw: np.ndarray | None = None     # masque brut du détourage (0..1)
    # zones de détail du Sketch : polygones en fractions de l'image (0..1)
    sketch_zones: list = field(default_factory=list)
    art: "art.ArtParams" = field(default_factory=lambda: art.ArtParams())   # lignes radiales
    art_kind: str = "radial"                 # générateur choisi dans la section Création
    gen: dict = field(default_factory=lambda: {k: g.params() for k, g in
                                               generators.GENERATORS.items() if k != "radial"})
    merge_selection: tuple | None = None     # (masque, réglages) du dernier assemblage
    merge_hatches: list = field(default_factory=list)   # hachures du SVG dans la fusion
    # chaque vectorisation calculée (px du cadre, réglages), pour les mixer
    vector_parts: dict = field(default_factory=dict)
    merge_pens: dict = field(default_factory=lambda: dict(DEFAULT_PENS))
    merge_pen_layers: list = field(default_factory=list)   # (stylo, tracés mm) de la fusion
    art_place: ArtPlace = field(default_factory=ArtPlace)
    _art_raw: tuple | None = None            # création avant placement (px, taille, desc)
    mix_selection: dict | None = None
    mosaic_tiles: list = field(default_factory=list)   # cases de la dernière mosaïque (mm)
    mosaic_order: list = field(default_factory=list)   # empilement (du dessous au dessus)
    gcode: "gcode.GcodeParams" = field(default_factory=lambda: gcode.GcodeParams())
    gcode_stats: dict = field(default_factory=dict)   # type de tracé -> gcode.Stats
    hatcher: "svgedit.SvgHatcher | None" = None      # SVG ouvert pour le hachurage
    hatch: "svgedit.HatchParams" = field(default_factory=lambda: svgedit.HatchParams())
    flow_perpendicular: bool = True          # hachures en flux : en travers des guides
    svg_placement: str = "fit"               # placement d'un SVG ouvert : "fit" ou "original"
    svg_gap_mm: float = 0.0                  # fermeture des petits interstices entre traits
    shadow: "svgedit.ShadowParams" = field(default_factory=lambda: svgedit.ShadowParams())
    drip: "svgedit.DripParams" = field(default_factory=lambda: svgedit.DripParams())
    border: "svgedit.BorderParams" = field(default_factory=lambda: svgedit.BorderParams())
    project_file: Path | None = None         # dernier fichier projet enregistré / ouvert
    # onglet 3D
    stl_path: Path | None = None
    stl_mesh: object = None                  # stl3d.Mesh (relu depuis le fichier)
    stl_view: "stl3d.StlView" = field(default_factory=lambda: stl3d.StlView())
    stl_svg: Path | None = None              # SVG extrudé (l'objet 3D en vient)
    stl_extrude: "stl3d.ExtrudeParams" = field(default_factory=lambda: stl3d.ExtrudeParams())
    stl_fill: "stl3d.StlFill" = field(default_factory=lambda: stl3d.StlFill())
    stl_shadow: "stl3d.StlShadow" = field(default_factory=lambda: stl3d.StlShadow())
    stl_split: int | None = None             # nb de traits de l'objet (avant son ombre)
    _alpha_cache: tuple | None = field(default=None, repr=False)

    # Accès pratiques aux tracés
    @property
    def last_vector(self) -> str | None:
        """Type de la vectorisation gardée (la dernière calculée), ou None."""
        return next((k for k in VECTOR_KINDS if k in self.results), None)

    @property
    def project_name(self) -> str:
        """Préfixe des fichiers : le nom du projet, sinon celui de l'image."""
        name = re.sub(r'[\\/:*?"<>|]+', "_", self.title or self.image_name).strip(" .")
        return name or DEFAULT_PROJECT

    @property
    def project_dir(self) -> Path:
        """Dossier des fichiers produits. Avec un projet (`title`), c'est le
        dossier du projet lui-même ; sinon un sous-dossier au nom de l'image."""
        if self.title:
            return Path(self.output_dir)
        return Path(self.output_dir) / self.project_name

    # ---------------------------------------------------------------- projet
    @classmethod
    def create_project(cls, parent, name: str, **kw) -> "Session":
        """Nouveau projet : crée <parent>/<nom>/ et y enregistre <nom>.AAD.
        Tout ce que produit le logiciel (SVG, GCODE, copies des images, SVG et
        STL ouverts) est rangé dans ce dossier."""
        name = re.sub(r'[\\/:*?"<>|]+', "_", name).strip(" .")
        if not name:
            raise ValueError("Donnez un nom au projet.")
        folder = Path(parent) / name
        if any((folder / f"{name}{e}").exists() for e in (".AAD", ".eatyone")):
            raise FileExistsError(f"Le projet « {name} » existe déjà dans {Path(parent)}.")
        folder.mkdir(parents=True, exist_ok=True)
        s = cls(output_dir=folder, title=name, **kw)
        s.save_project(folder / f"{name}.AAD")
        return s

    def move_project(self, parent, name: str) -> Path:
        """« Enregistrer sous » : nouveau dossier <parent>/<nom>/, où sont copiées
        les sources et réécrits tous les fichiers ; renvoie le fichier projet."""
        name = re.sub(r'[\\/:*?"<>|]+', "_", name).strip(" .")
        if not name:
            raise ValueError("Donnez un nom au projet.")
        folder = Path(parent) / name
        target = folder / f"{name}.AAD"
        if target.exists() and target != self.project_file:
            raise FileExistsError(f"Le projet « {name} » existe déjà dans {Path(parent)}.")
        folder.mkdir(parents=True, exist_ok=True)
        self.output_dir, self.title = folder, name
        if self.image_path is not None and Path(self.image_path).exists():
            self.image_path = self.import_source(self.image_path)
        if self.hatcher is not None:
            for o in self.hatcher.objects:
                if o.path.exists():
                    o.path = self.import_source(o.path)
        if self.stl_path is not None and Path(self.stl_path).exists():
            self.stl_path = self.import_source(self.stl_path)
        if self.stl_svg is not None and Path(self.stl_svg).exists():
            self.stl_svg = self.import_source(self.stl_svg)
        self.reexport()
        return self.save_project(target)

    def import_source(self, path) -> Path:
        """Copie un fichier ouvert (image, SVG, STL) dans le dossier du projet
        et renvoie la copie. Sans projet, ou s'il y est déjà : inchangé."""
        path = Path(path)
        if not self.title:
            return path
        folder = Path(self.output_dir)
        try:
            if path.resolve().parent == folder.resolve():
                return path
        except OSError:
            pass
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / path.name
        data = path.read_bytes()
        n = 2
        while dest.exists() and dest.read_bytes() != data:
            dest = folder / f"{path.stem}_{n}{path.suffix}"
            n += 1
        if not dest.exists():
            dest.write_bytes(data)
        return dest

    def svg_path_for(self, kind: str) -> Path:
        return self.project_dir / f"{self.project_name}_{FILE_SUFFIX[kind]}.svg"

    @property
    def spiral_drawing(self) -> Drawing | None:
        return self.results["spiral"].drawing if "spiral" in self.results else None

    @property
    def outline_drawing(self) -> Drawing | None:
        return self.results["outline"].drawing if "outline" in self.results else None

    # ---------------------------------------------------------------- image
    def open_image(self, path: str | Path) -> np.ndarray:
        path = self.import_source(path)           # copiée dans le dossier du projet
        self.image_original = imaging.load_original(path, self.params.orientation)
        self.image_rotation, self.image_crop = 0.0, None
        self.image_zoom, self.image_offset = 1.0, (0.0, 0.0)
        self.sketch_zones = []                    # d'une autre photo : sans objet
        self.image = imaging.frame_image(self.image_original)
        self.image_path = path
        self.image_name = path.stem
        self.filtered = None
        # la création ne dépend pas de l'image : on la garde, dans le dossier de l'image
        kept_art = self.results.get("art")
        kept_svg = self.results.get("svgfill")     # le SVG édité ne dépend pas de l'image
        self.results.clear()
        self.vector_parts.clear()
        self.mix_selection = None
        if kept_svg is not None:
            self.results["svgfill"] = kept_svg
        self.merge_selection = None
        self.merge_hatches = []
        self.merge_pen_layers = []
        self.cutout_raw = None
        self._alpha_cache = None
        self.params.cutout_enabled = False
        if kept_art is not None:
            self._save("art", kept_art.drawing, kept_art.layout, desc=kept_art.desc)
        return self.image

    @property
    def page_mm(self) -> tuple[float, float]:
        """Largeur × hauteur de la feuille (format et orientation choisis)."""
        return paper_size(self.params.paper, self.params.orientation)

    def work_area(self):
        """Partie de la feuille que le traceur atteint (x0, y0, x1, y1 en mm), ou
        None quand la surface de travail n'est pas limitée (onglet Projet)."""
        r = gcode.reach_rect(self.gcode, self.page_mm)
        if r is None:
            return None
        pw, ph = self.page_mm
        x0, y0, x1, y1 = max(r[0], 0.0), max(r[1], 0.0), min(r[2], pw), min(r[3], ph)
        return (x0, y0, x1, y1) if x1 > x0 and y1 > y0 else (0.0, 0.0, 0.0, 0.0)

    def set_work_area(self, max_x: float | None = None, max_y: float | None = None):
        """Surface de travail du traceur (mm depuis son origine, 0 = sans limite) ;
        les tracés sont replacés dedans."""
        if max_x is not None:
            self.gcode.max_x = max(float(max_x), 0.0)
        if max_y is not None:
            self.gcode.max_y = max(float(max_y), 0.0)
        return self.reexport()

    def set_orientation(self, orientation: str) -> list[Result]:
        """Passe la feuille en portrait / paysage et réécrit les fichiers.

        L'image suit la feuille, comme à l'ouverture : si sa forme ne
        correspond plus, elle est tournée d'un quart de tour (avec l'image
        filtrée, le détourage et les vectorisations déjà calculées, qui
        restent donc superposés à l'image)."""
        if orientation not in ORIENTATIONS:
            raise ValueError(f"Orientation inconnue : {orientation}")
        if orientation == self.params.orientation:
            return []
        self.params.orientation = orientation
        img = self.image
        if img is not None:
            h, w = img.shape[:2]
            if (orientation == "landscape" and h > w) or (orientation == "portrait" and w > h):
                self._rotate_image(clockwise=orientation == "portrait")
        return self.reexport()

    def _rotate_image(self, clockwise: bool):
        k = -1 if clockwise else 1                     # np.rot90 : k > 0 = anti-horaire
        old = image_rect(self.image.shape)
        self.image = np.ascontiguousarray(np.rot90(self.image, k))
        if self.image_original is not None:
            self.image_original = np.ascontiguousarray(np.rot90(self.image_original, k))
        if self.image_crop is not None:                # le recadrage tourne avec l'image
            x0, y0, x1, y1 = self.image_crop
            self.image_crop = ((1 - y1, x0, 1 - y0, x1) if clockwise else
                               (y0, 1 - x1, y1, 1 - x0))
        ox, oy = self.image_offset
        self.image_offset = (-oy, ox) if clockwise else (oy, -ox)
        if self.filtered is not None:
            self.filtered = np.ascontiguousarray(np.rot90(self.filtered, k))
        if self.cutout_raw is not None:
            self.cutout_raw = np.ascontiguousarray(np.rot90(self.cutout_raw, k))
        self._alpha_cache = None
        new = image_rect(self.image.shape)
        x0, y0, w, h = old
        X0, Y0 = new[0], new[1]

        def turn(p):
            u, v = p[:, 0] - x0, p[:, 1] - y0
            if clockwise:
                return np.column_stack([X0 + h - v, Y0 + u])
            return np.column_stack([X0 + v, Y0 + w - u])

        for kind in [k for k in VECTOR_KINDS if k in self.results]:
            r = self.results[kind]
            self.results[kind] = replace(r, drawing=[turn(np.asarray(p, float))
                                                     for p in r.drawing])
        for kind, (d, desc) in list(self.vector_parts.items()):
            self.vector_parts[kind] = ([turn(np.asarray(p, float)) for p in d], desc)

    def _require_image(self) -> np.ndarray:
        if self.image is None:
            raise RuntimeError("Aucune image chargée.")
        return self.image

    def adjusted_image(self) -> np.ndarray:
        """Image importée après luminosité / contraste / exposition, puis
        détourage sur fond blanc si activé. C'est la source de tous les
        traitements (filtre, spirale, lignes, pointillisme, contour)."""
        p = self.params
        img = imaging.adjust(self._require_image(), p.brightness, p.contrast, p.exposure)
        alpha = self.cutout_alpha()
        if p.cutout_enabled and alpha is not None:
            img = cutout.on_white(img, alpha)
        return img

    # ------------------------------------------------------------ détourage
    def _finish(self) -> cutout.Finish:
        p = self.params
        return cutout.Finish(threshold=p.cutout_threshold / 100, grow=int(p.cutout_grow),
                             feather=int(p.cutout_feather),
                             keep_largest=bool(p.cutout_keep_largest),
                             fill_holes=bool(p.cutout_fill_holes))

    def compute_cutout(self) -> np.ndarray:
        """Calcule le masque du sujet (bouton Détourer) et active le fond blanc."""
        p = self.params
        self.cutout_raw = cutout.compute_mask(self._require_image(), p.cutout_method,
                                              margin=p.cutout_margin / 100)
        self._alpha_cache = None
        p.cutout_enabled = True
        return self.cutout_raw

    def cutout_alpha(self) -> np.ndarray | None:
        """Masque final (après les réglages de finition), mis en cache."""
        if self.cutout_raw is None:
            return None
        f = self._finish()
        key = (id(self.cutout_raw), f)
        if self._alpha_cache is None or self._alpha_cache[0] != key:
            self._alpha_cache = (key, cutout.finish_mask(self.cutout_raw, f))
        return self._alpha_cache[1]

    def reset_adjustments(self):
        self.params.brightness = self.params.contrast = 0
        self.params.exposure = 0.0

    def apply_filter(self) -> np.ndarray:
        """Bouton Filter : flou + gris + postérisation, gardé pour la spirale."""
        p = self.params
        self.filtered = imaging.filtrage(self.adjusted_image(), p.blur, p.posterize)
        return self.filtered

    def reset(self) -> np.ndarray:
        """Bouton Réinitialiser : oublie le filtre, les réglages de lumière et le
        fond blanc (le masque calculé est gardé : on peut le réactiver)."""
        self.filtered = None
        self.reset_adjustments()
        self.params.cutout_enabled = False
        return self._require_image()

    # ---------------------------------------------------------- mise en page
    def layout(self) -> PageLayout:
        """Mise en page de l'image courante sur le format choisi (avec sa taille
        et son déplacement choisis dans l'onglet Image)."""
        p = self.params
        return framed_layout(image_rect(self._require_image().shape), p.paper, p.margin_mm,
                             p.orientation, self.image_zoom, self.image_offset,
                             area=self.work_area())

    # ---------------------------------------------------------- cadrage
    def frame_image(self, rotation: float | None = None, crop="keep", zoom: float | None = None,
                    offset=None) -> list[Result]:
        """Cadrage de l'image (onglet Image).

        `rotation` (degrés, sens horaire) et `crop` (x0, y0, x1, y1 en fractions
        de l'image tournée, None pour tout garder) changent l'image elle-même :
        le filtre, le détourage et les vectorisations sont à refaire.
        `zoom` (1 = ajustée à la feuille) et `offset` (mm) ne changent que sa
        place sur la feuille : les fichiers déjà produits sont réécrits."""
        self._require_image()
        pixels = False
        if rotation is not None and float(rotation) % 360 != self.image_rotation % 360:
            self.image_rotation = float(rotation) % 360
            self.image_crop = None             # le recadrage d'avant ne correspond plus
            pixels = True
        if crop != "keep" and crop != self.image_crop:
            if crop is not None:
                x0, y0, x1, y1 = (min(max(float(v), 0.0), 1.0) for v in crop)
                if x1 - x0 < 0.01 or y1 - y0 < 0.01:
                    raise ValueError("Recadrage trop petit.")
                crop = (x0, y0, x1, y1)
            self.image_crop = crop
            pixels = True
        if zoom is not None:
            self.image_zoom = min(max(float(zoom), 0.05), 20.0)
        if offset is not None:
            self.image_offset = (float(offset[0]), float(offset[1]))
        if pixels:
            self.image = imaging.frame_image(self.image_original, self.image_rotation,
                                             self.image_crop)
            self.filtered = None
            self.cutout_raw = None
            self._alpha_cache = None
            self.params.cutout_enabled = False
            for k in (*VECTOR_KINDS, "merge", "art_cut", "vector_cut"):
                r = self.results.pop(k, None)
                if r is not None:
                    Path(r.svg_path).unlink(missing_ok=True)
                    Path(r.svg_path).with_suffix(".gcode").unlink(missing_ok=True)
            self.vector_parts.clear()
            self.mix_selection = None
            self.merge_selection = None
            self.merge_hatches = []
            self.merge_pen_layers = []
            return []
        return [r for r in self.reexport() if r.kind in VECTOR_KINDS]

    def crop_image_mm(self, rect_mm) -> list[Result]:
        """Recadre sur un rectangle tracé sur la feuille (x0, y0, x1, y1 en mm),
        à l'intérieur du recadrage déjà fait."""
        lx, ly, lw, lh = self.layout().image_rect_mm
        x0, y0, x1, y1 = rect_mm
        fx0, fx1 = sorted(((x0 - lx) / lw, (x1 - lx) / lw))
        fy0, fy1 = sorted(((y0 - ly) / lh, (y1 - ly) / lh))
        fx0, fy0 = max(fx0, 0.0), max(fy0, 0.0)
        fx1, fy1 = min(fx1, 1.0), min(fy1, 1.0)
        if fx1 - fx0 < 0.01 or fy1 - fy0 < 0.01:
            raise ValueError("Recadrage trop petit ou hors de l'image.")
        c = self.image_crop or (0.0, 0.0, 1.0, 1.0)
        cw, ch = c[2] - c[0], c[3] - c[1]
        return self.frame_image(crop=(c[0] + fx0 * cw, c[1] + fy0 * ch,
                                      c[0] + fx1 * cw, c[1] + fy1 * ch))

    def framing_preview(self, rotation: float) -> tuple[np.ndarray, tuple]:
        """Aperçu rapide d'une autre rotation (petite image) et sa place (mm)."""
        small = self.image_original
        k = 700 / max(small.shape[:2])
        if k < 1:
            small = cv2.resize(small, (round(small.shape[1] * k), round(small.shape[0] * k)),
                               interpolation=cv2.INTER_AREA)
        img = imaging.frame_image(small, rotation, None)
        p = self.params
        lay = framed_layout(image_rect(img.shape), p.paper, p.margin_mm, p.orientation,
                            self.image_zoom, self.image_offset, area=self.work_area())
        return img, lay.image_rect_mm

    @property
    def image_framed(self) -> bool:
        return bool(self.image_rotation % 360 or self.image_crop or self.image_zoom != 1.0
                    or tuple(self.image_offset) != (0.0, 0.0))

    def _save(self, kind: str, drawing: Drawing, layout: PageLayout | None = None,
              desc: str | None = None, path: Path | None = None) -> Result:
        """Met le tracé à l'échelle de la feuille, écrit son SVG et le garde en mémoire.
        Une nouvelle vectorisation remplace la précédente (un seul fichier)."""
        layout = layout or self.layout()
        drawing_mm = layout.to_mm(drawing)
        svg_path = self._write_svg(path or self.svg_path_for(kind), drawing_mm, layout, desc,
                                   kind)
        if kind in VECTOR_KINDS:
            for k in VECTOR_KINDS:
                self.results.pop(k, None)
        if kind in VECTOR_PARTS:
            self.vector_parts[kind] = ([np.asarray(p, float) for p in drawing], desc)
        result = Result(kind, drawing, layout, drawing_mm, svg_path, desc)
        self.results[kind] = result
        self.gcode_stats.pop(kind, None)
        if kind in VECTOR_KINDS:
            for k in VECTOR_KINDS:
                self.gcode_stats.pop(k, None)
        return result

    @property
    def pen_width(self) -> float:
        lo, hi = PEN_WIDTH_RANGE
        return min(max(float(self.params.pen_width_mm), lo), hi)

    @staticmethod
    def frame_rect(width_mm: float, height_mm: float) -> tuple[float, float, float, float]:
        """Cadre de la feuille, exactement aux dimensions du format (repère de mise
        en page pour le logiciel de GCODE, pas destiné à être tracé)."""
        return (0.0, 0.0, float(width_mm), float(height_mm))

    def _write_svg(self, path: Path, drawing_mm: Drawing, layout: PageLayout,
                   desc: str | None = None, kind: str | None = None) -> Path:
        frame = self.frame_rect(layout.width_mm, layout.height_mm) \
            if self.params.draw_frame else None
        layers = stroke = None
        pl = self.pen_layers(kind, drawing_mm) if kind else None
        if pl and len(pl) > 1:
            # un calque par stylo, dans sa couleur
            layers = [(pen_label(n), PEN_COLORS[n][1], d) for n, d in pl]
        elif pl:
            stroke = pen_color(pl[0][0])
        return svg_io.write_svg(path, drawing_mm, width=layout.width_mm,
                                height=layout.height_mm, unit="mm",
                                stroke_width=self.pen_width, desc=desc, frame=frame,
                                layers=layers, stroke=stroke)

    def pen_of(self, element: str) -> int:
        return min(max(int(self.merge_pens.get(element, DEFAULT_PENS.get(element, 1))), 1), 8)

    def set_pen(self, element: str, pen: int) -> list[Result]:
        """Change le stylo d'un élément (voir PEN_ELEMENTS, et "stl") ; les SVG
        concernés sont réécrits dans la couleur du stylo."""
        if element not in DEFAULT_PENS:
            raise ValueError(f"Élément inconnu : {element}")
        self.merge_pens[element] = min(max(int(pen), 1), 8)
        done = []
        for kind, r in list(self.results.items()):
            if KIND_ELEMENT.get(kind) == element or (kind == "stl" and element == "stl_shadow") or \
                    (kind == "svgfill" and element.startswith("svg_")):
                self._write_svg(r.svg_path, r.drawing_mm, r.layout, r.desc, kind)
                done.append(r)
        return done

    def pen_layers(self, kind: str | None, drawing_mm: Drawing | None = None) -> list:
        """Le tracé d'un type de résultat, réparti par stylo : [(stylo, tracés mm)],
        dans l'ordre des stylos (celui du GCODE)."""
        if kind is None:
            return []
        if drawing_mm is None:
            r = self.results.get(kind)
            drawing_mm = r.drawing_mm if r is not None else []
        if kind == "merge":
            if self.merge_pen_layers:
                return list(self.merge_pen_layers)
            return [(1, list(drawing_mm))]
        if kind == "svgfill" and self.hatcher is not None:
            by: dict[int, Drawing] = {}
            for elem, d in self.hatcher.pen_parts().items():
                if d:
                    by.setdefault(self.pen_of(elem), []).extend(d)
            return [(n, by[n]) for n in sorted(by)]
        if kind == "stl" and self.stl_split is not None and self.stl_split < len(drawing_mm):
            by = {}
            by.setdefault(self.pen_of("stl"), []).extend(drawing_mm[:self.stl_split])
            by.setdefault(self.pen_of("stl_shadow"), []).extend(drawing_mm[self.stl_split:])
            return [(n, by[n]) for n in sorted(by)]
        elem = KIND_ELEMENT.get(kind)
        if elem is None:
            return [(1, list(drawing_mm))]
        return [(self.pen_of(elem), list(drawing_mm))]

    def reset_merge(self):
        """Efface l'assemblage : la fusion, les calques découpés, l'ordre, les
        options et les stylos de l'assemblage reviennent par défaut. Les fichiers
        déjà écrits dans le dossier du projet restent."""
        for k in ("merge", "art_cut", "vector_cut", "svg_cut"):
            self.results.pop(k, None)
            self.gcode_stats.pop(k, None)
        self.merge_selection = None
        self.merge_hatches = []
        self.merge_pen_layers = []
        for k in ("vector", "art", "svg_contours", "svg_hatch", "svg_shadow", "svg_shadow_hatch"):
            self.merge_pens[k] = DEFAULT_PENS[k]

    def rewrite_svgs(self) -> list[Path]:
        """Réécrit les SVG déjà produits (ex. après un changement d'épaisseur de
        trait, ou du cadre)."""
        return [self._write_svg(r.svg_path, r.drawing_mm, r.layout, r.desc, r.kind)
                for r in list(self.results.values())]

    def save_as(self, kind: str, svg_path: str | Path) -> Path:
        """Enregistre un tracé déjà calculé sous un autre nom (SVG)."""
        r = self.results[kind]
        return self._write_svg(Path(svg_path).with_suffix(".svg"), r.drawing_mm, r.layout, r.desc,
                               kind)

    def save_image_as(self, path: str | Path, filtered: bool = False) -> Path:
        """Enregistre l'image réglée (ou filtrée) en PNG / JPEG."""
        from PIL import Image
        img = self.filtered if filtered and self.filtered is not None else self.adjusted_image()
        path = Path(path)
        if path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".tif", ".tiff"):
            path = path.with_suffix(".png")
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(img).save(path)
        return path

    def reexport(self) -> list[Result]:
        """Réécrit tous les fichiers déjà produits avec le format de papier
        courant (sans recalculer les tracés)."""
        done = []
        for kind, r in list(self.results.items()):
            if kind in ("merge", "art_cut", "vector_cut", "svg_cut"):   # refaits à la fin
                continue
            if kind == "svgfill":             # le SVG est replacé sur la nouvelle feuille
                done.append(self.place_svg())
                continue
            if kind == "art":                 # la page change de proportion : on régénère
                done.append(self.make_art())
                continue
            if kind == "stl":                 # l'objet est replacé sur la nouvelle feuille
                done.append(self.export_stl())
                continue
            layout = None
            if kind == "import":
                layout = compute_layout(drawing_rect(r.drawing), self.params.paper,
                                        self.params.margin_mm, self.params.orientation,
                                        self.work_area())
            done.append(self._save(kind, r.drawing, layout, desc=r.desc))
        if "merge" in self.results and self.merge_selection:
            try:
                mask, opts = self.merge_selection
                done.append(self.merge_layers(mask, **opts))
            except RuntimeError:
                pass
        return done

    # ------------------------------------------------------------- tracés
    def _wave_source(self) -> np.ndarray:
        """Image utilisée par la spirale et les lignes : l'image filtrée si
        Filter a été appliqué, sinon l'image en gris postérisée à 32 niveaux."""
        if self.filtered is not None:
            return self.filtered
        return imaging.filtrage(self.adjusted_image(), 0, 32)

    def _blurred(self, src: np.ndarray, blur_mm: float) -> np.ndarray:
        sigma = max(blur_mm, 0.0) / self.layout().scale
        return src if sigma <= 0.3 else cv2.GaussianBlur(src, (0, 0), sigma)

    def _wave_zones(self, src: np.ndarray):
        """Spirale et lignes : image (floutée selon la zone) et réglages hors des
        zones (spiral.WaveZones), ou (image, None) sans zones."""
        p = self.params
        mask = self.zone_mask(src.shape)
        if mask is None:
            return self._blurred(src, p.wave_blur), None
        q = self.rest_params()
        m = mask[..., None]
        img = np.rint(self._blurred(src, p.wave_blur) * m +
                      self._blurred(src, q.wave_blur) * (1 - m)).astype(src.dtype)
        white = np.all(src == 255, axis=-1)
        img[white] = 255                          # le blanc pur reste « stylo levé »
        img[~white & np.all(img == 255, axis=-1)] = 254
        zones = spiral.WaveZones(mask, float(q.amplitude), float(q.wave_width),
                                 float(q.smoothing), q.flatten / 100, q.rounding / 100)
        return img, zones

    def _zone_desc(self, rest: str) -> str:
        n = len(self.sketch_zones)
        return (f" ; {n} zone{'s' * (n > 1)} de détail (fondu "
                f"{self.params.sketch_zone_feather:g} mm), ailleurs {rest}") if n else ""

    def make_spiral(self) -> Result:
        """Bouton spiral."""
        p = self.params
        src, zones = self._wave_zones(self._wave_source())
        drawing = spiral.norvegian(src, distance=p.distance, amplitude=p.amplitude,
                                   wave_width=p.wave_width, smoothing=p.smoothing,
                                   flatten=p.flatten / 100, rounding=p.rounding / 100,
                                   zones=zones)
        drawing = geo(drawing, p.simplify2)
        # Comme l'original : le filtre est oublié après une spirale.
        self.filtered = None
        return self._save("spiral", drawing, desc=self._wave_desc("Spirale"))

    def make_lines(self) -> Result:
        """Bouton Lines : lignes parallèles ondulées, mêmes réglages que la
        spirale plus l'angle. Le filtre est conservé."""
        p = self.params
        src, zones = self._wave_zones(self._wave_source())
        drawing = lines.wave_lines(src, distance=p.distance,
                                   amplitude=p.amplitude, angle=p.angle,
                                   wave_width=p.wave_width, smoothing=p.smoothing,
                                   flatten=p.flatten / 100, rounding=p.rounding / 100,
                                   zones=zones)
        drawing = geo(drawing, p.simplify2)
        return self._save("lines", drawing, desc=self._wave_desc("Lignes"))

    def _wave_desc(self, name: str) -> str | None:
        if not self.sketch_zones:
            return None
        p, q = self.params, self.rest_params()
        return (f"{name} : écart {p.distance}, amplitude {p.amplitude}, vagues "
                f"×{p.wave_width}" + self._zone_desc(
                    f"amplitude {q.amplitude}, vagues ×{q.wave_width}, flou {q.wave_blur:g} mm"))

    def make_outline(self) -> Result:
        """Bouton Outline : contours des aplats de l'image postérisée."""
        p = self.params
        processed = imaging.filtrage(self.adjusted_image(), min(p.blur + p.outline_blur, 8),
                                     p.posterize)
        # fond détouré (blanc) : on ne trace pas son bord, qui ferait un cadre
        skip = [(255, 255, 255)] if p.cutout_enabled and self.cutout_raw is not None else []
        drawing = geo(tracing.trace_image(processed, skip_colours=skip), p.simplify)
        drawing = smooth_drawing(drawing, p.outline_smooth / 100)
        if not self.sketch_zones:
            return self._save("outline", drawing)
        # zones de détail : contours fins dedans, contours simplifiés ailleurs
        q = self.rest_params()
        coarse_img = imaging.filtrage(self.adjusted_image(), min(p.blur + q.outline_blur, 8),
                                      p.posterize)
        coarse = geo(tracing.trace_image(coarse_img, skip_colours=skip), q.simplify)
        coarse = smooth_drawing(coarse, q.outline_smooth / 100)
        zone = self._zone_polygon(processed.shape)
        drawing = _clip_lines(drawing, zone, inside=True) + \
            _clip_lines(coarse, zone, inside=False)
        return self._save("outline", drawing, desc="Contour" + self._zone_desc(
            f"simplification {q.simplify}, flou {q.outline_blur}"))

    def _zone_polygon(self, shape):
        """Union des zones de détail, en pixels du cadre (shapely)."""
        import shapely
        h, w = shape[:2]
        x0, y0, _w, _h = image_rect(shape)
        polys = [shapely.Polygon(np.asarray(z) * (w, h) + (x0, y0)).buffer(0)
                 for z in self.sketch_zones if len(z) >= 3]
        return shapely.union_all(polys)

    def _tone_source(self) -> np.ndarray:
        """Image en niveaux de gris continus (filtrée si le filtre a été appliqué)."""
        return self.filtered if self.filtered is not None else \
            imaging.gray(self.adjusted_image())

    @staticmethod
    def _in_frame(drawing, src) -> Drawing:
        """Coordonnées de l'image `src` → cadre (l'image y est centrée)."""
        x0, y0, _w, _h = image_rect(src.shape)
        return [np.asarray(l, float) + (x0, y0) for l in drawing]

    def sketch_reset(self) -> None:
        """Remet les réglages du Sketch à leurs valeurs par défaut."""
        d = Params()
        for f in fields(Params):
            if f.name.startswith("sketch_") and f.name not in ("sketch_seed",
                                                                "sketch_zone_feather"):
                setattr(self.params, f.name, getattr(d, f.name))

    SURPRISE_KINDS = ("outline", "spiral", "lines", "stipple", "sketch", "streamlines")

    def vector_surprise(self, kind: str, seed: int | None = None) -> dict:
        """Tire au hasard des réglages pour la vectorisation `kind`, dans des plages
        qui donnent de beaux résultats, et les applique. Renvoie les valeurs."""
        if kind == "sketch":
            return self.sketch_surprise(seed)
        if kind not in self.SURPRISE_KINDS:
            raise ValueError(f"Pas de surprise pour : {kind}")
        rng = random.Random(seed)
        u, ri, ch = rng.uniform, rng.randint, rng.choice
        if kind == "outline":
            v = {"simplify": ch([0, 2, 4, 8, 12, 20, 30]), "outline_smooth": ri(0, 100)}
        elif kind in ("spiral", "lines"):
            v = {"amplitude": ri(2, 16), "distance": ri(5, 14), "wave_width": ch([1, 1, 2, 3, 5, 8]),
                 "smoothing": ch([0, 0, 3, 8, 15]), "flatten": ch([0, 0, 10, 25, 40]),
                 "rounding": ch([0, 30, 60, 100]), "simplify2": ch([0, 0, 2, 4])}
            if kind == "lines":
                v["angle"] = ch([0, 15, 30, 45, 60, 90, 120, 135, 150, ri(0, 180)])
        elif kind == "stipple":
            render = ch(["circle", "circle", "square", "triangle", "tsp", "tsp", "voronoi",
                         "cells", "delaunay"])
            pts = {"tsp": ri(80, 200), "voronoi": ri(20, 60), "cells": ri(20, 60),
                   "delaunay": ri(20, 60)}.get(render, ri(15, 80)) * 100
            rmin = round(u(0.2, 0.6), 1)
            v = {"stipple_shape": render, "stipple_points": pts,
                 "stipple_method": ch(["lbg", "lbg", "lbg", "lloyd"]),
                 "stipple_iterations": ri(10, 40), "stipple_gamma": round(u(0.7, 2.0), 2),
                 "stipple_rmin": rmin, "stipple_rmax": round(u(max(rmin, 0.8), 2.5), 1),
                 "shape_rotation": ri(0, 180), "shape_random_rotation": rng.random() < 0.3,
                 "stipple_no_overlap": rng.random() < 0.8,
                 "stipple_fill": "hatched" if rng.random() < 0.3 else "empty",
                 "hatch_spacing": round(u(0.3, 1.0), 1), "hatch_angle": ri(0, 180),
                 "stipple_tsp_smooth": ri(0, 3), "stipple_cell_inset": round(u(0.2, 1.0), 1),
                 "stipple_max_edge": ch([0, 0, round(u(4, 12), 1)])}
        else:                                   # streamlines
            lo = round(u(0.4, 1.5), 1)
            v = {"stream_min": lo, "stream_max": round(u(max(lo, 2.0), 8.0), 1),
                 "stream_gamma": round(u(0.6, 2.5), 1), "stream_white": ri(85, 99),
                 "stream_smooth": round(u(0.5, 6.0), 1), "stream_edges": ch([40, 70, 100, 100]),
                 "stream_angle": ri(0, 179), "stream_min_length": ri(1, 8),
                 "stream_max_length": 0}
        for k, x in v.items():
            setattr(self.params, k, x)
        seed_attr = {"stipple": "stipple_seed", "streamlines": "stream_seed"}.get(kind)
        if seed_attr:
            setattr(self.params, seed_attr, rng.randrange(1, 1 << 30))
        return v

    def sketch_surprise(self, seed: int | None = None) -> dict:
        """Tire au hasard un style de Sketch (crayon libre, hachures, géométrique,
        griffonné…) et l'applique aux réglages. Renvoie les valeurs choisies."""
        from . import sketch
        rng = random.Random(seed)
        values = sketch.surprise_params(rng)
        self.sketch_reset()
        for k, v in values.items():
            setattr(self.params, k, v)
        self.params.sketch_seed = rng.randrange(1, 1 << 30)
        return values

    # ---------------------------------------------- zones de détail
    def rest_value(self, attr: str):
        """Valeur d'un réglage hors des zones de détail (réglée, sinon une valeur
        par défaut plus grossière, sinon la même que dans la zone)."""
        rest = self.params.zone_rest
        if attr in rest:
            return rest[attr]
        if attr in REST_DEFAULTS:
            return type(getattr(self.params, attr))(REST_DEFAULTS[attr])
        return getattr(self.params, attr)

    def set_rest_value(self, attr: str, value) -> None:
        if attr not in REST_ATTR_SET:
            raise KeyError(f"{attr} : réglage commun aux zones")
        self.params.zone_rest[attr] = value

    def rest_params(self) -> Params:
        """Les réglages hors des zones de détail (copie des réglages)."""
        return replace(self.params, **{a: self.rest_value(a) for a in REST_ATTR_SET})

    def zone_add(self, poly_fraction) -> None:
        """Ajoute une zone de détail (polygone en fractions de l'image)."""
        z = np.clip(np.asarray(poly_fraction, float), -0.05, 1.05)
        if len(z) < 3 or abs(_poly_area(z)) < 1e-5:
            raise RuntimeError("Zone trop petite.")
        self.sketch_zones.append(z)

    def zone_add_ellipse(self, cx, cy, rx, ry, n: int = 72) -> None:
        """Zone elliptique (centre et rayons en fractions de l'image)."""
        t = np.linspace(0, 2 * np.pi, n, endpoint=False)
        self.zone_add(np.column_stack([cx + rx * np.cos(t), cy + ry * np.sin(t)]))

    def zone_undo(self) -> bool:
        if not self.sketch_zones:
            return False
        self.sketch_zones.pop()
        return True

    def zone_clear(self) -> None:
        self.sketch_zones = []

    def zone_from_cutout(self) -> int:
        """Zones = le sujet détouré (onglet Image). Renvoie le nombre de zones."""
        alpha = self.cutout_alpha()
        if alpha is None:
            raise RuntimeError("Faites d'abord un détourage du sujet (onglet Image).")
        a = (np.asarray(alpha) > 0.5).astype(np.uint8)
        h, w = a.shape
        cs, _ = cv2.findContours(a, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cs = [c for c in cs if cv2.contourArea(c) > 0.002 * h * w]
        if not cs:
            raise RuntimeError("Le détourage est vide.")
        for c in cs:
            c = cv2.approxPolyDP(c, 1.0, True).reshape(-1, 2).astype(float)
            self.sketch_zones.append((c + 0.5) / (w, h))
        return len(cs)

    def zone_mask(self, shape) -> np.ndarray | None:
        """Masque 0..1 des zones à la taille `shape`, fondu compris (None : aucune)."""
        if not self.sketch_zones:
            return None
        from . import sketch
        px_per_mm = 1.0 / self.layout().scale
        return sketch.zone_mask(shape, self.sketch_zones,
                                max(self.params.sketch_zone_feather, 0) * px_per_mm)

    def make_sketch(self, progress=None) -> Result:
        """Bouton Sketch : traits continus qui suivent les zones sombres et
        « effacent » ce qu'ils couvrent (style DrawingBotV3). Longueurs en mm.
        Avec des zones de détail : la zone avec ces réglages, le reste avec les
        réglages « Reste de l'image » (plus grossiers)."""
        from . import sketch
        p = self.params
        px_per_mm = 1.0 / self.layout().scale
        src = self._tone_source()
        erase_r = max(self.pen_width * px_per_mm / 2, 0.5)

        def opts(q: Params, max_seg: int, seed: int) -> dict:
            return dict(density=q.sketch_density, seg_min=max(q.sketch_seg_min, 0.1) * px_per_mm,
                        seg_max=max(q.sketch_seg_max, q.sketch_seg_min, 0.1) * px_per_mm,
                        angle_tests=int(q.sketch_angles),
                        squiggle_max=q.sketch_squiggle * px_per_mm,
                        deviation=q.sketch_deviation, erase=q.sketch_erase,
                        erase_radius=erase_r * q.sketch_erase_width / 100,
                        directionality=q.sketch_direction, edge_power=q.sketch_edges,
                        max_segments=int(max_seg), seed=seed,
                        start_angle_min=q.sketch_start_min, start_angle_max=q.sketch_start_max,
                        delta_angle=q.sketch_delta, shading=q.sketch_shading,
                        shading_delta=q.sketch_shading_delta, progress=progress)

        mask = self.zone_mask(src.shape)
        limit = int(p.sketch_max_segments)
        if mask is None:
            drawing = sketch.sketch_lines(src, **opts(p, limit, int(p.sketch_seed)))
        else:
            q = self.rest_params()
            zone = opts(p, limit - limit // 3 if limit else 0, int(p.sketch_seed))
            rest = opts(q, max(limit // 3, 1) if limit else 0, int(p.sketch_seed) + 7919)
            drawing = sketch.sketch_zones(src, mask, zone, rest)
        drawing = self._in_frame(drawing, src)
        if not drawing:
            raise RuntimeError("Rien à tracer : l'image est trop claire pour ces réglages.")
        desc = (f"Sketch : densité {p.sketch_density:g} %, segments "
                f"{p.sketch_seg_min:g}–{p.sketch_seg_max:g} mm, "
                f"{p.sketch_angles} directions, traits ≤ {p.sketch_squiggle:g} mm")
        if mask is not None:
            desc += self._zone_desc(f"densité {q.sketch_density:g} %, segments "
                                    f"{q.sketch_seg_min:g}–{q.sketch_seg_max:g} mm")
        return self._save("sketch", drawing, desc=desc)

    def _stream_kw(self, q: Params) -> dict:
        px_per_mm = 1.0 / self.layout().scale
        return dict(spacing_min=max(q.stream_min, 0.1) * px_per_mm,
                    spacing_max=max(q.stream_max, q.stream_min, 0.1) * px_per_mm,
                    gamma=q.stream_gamma, white=255 * q.stream_white / 100,
                    smooth=max(q.stream_smooth, 0.1) * px_per_mm, edge_power=q.stream_edges,
                    angle=q.stream_angle, min_length=q.stream_min_length * px_per_mm,
                    max_length=q.stream_max_length * px_per_mm)

    def make_streamlines(self, progress=None) -> Result:
        """Bouton Lignes de flux : lignes qui suivent les contours et les dégradés
        de l'image, serrées dans le sombre, écartées dans le clair. Écarts en mm."""
        from . import sketch
        p = self.params
        px_per_mm = 1.0 / self.layout().scale
        src = self._tone_source()
        drawing = sketch.streamlines(
            src, spacing_min=max(p.stream_min, 0.1) * px_per_mm,
            spacing_max=max(p.stream_max, p.stream_min, 0.1) * px_per_mm,
            gamma=p.stream_gamma, white=255 * p.stream_white / 100,
            smooth=max(p.stream_smooth, 0.1) * px_per_mm, edge_power=p.stream_edges,
            angle=p.stream_angle, min_length=p.stream_min_length * px_per_mm,
            max_length=p.stream_max_length * px_per_mm, seed=int(p.stream_seed),
            zone_mask=self.zone_mask(src.shape), rest=self._stream_kw(self.rest_params()),
            progress=progress)
        drawing = self._in_frame(drawing, src)
        if not drawing:
            raise RuntimeError("Rien à tracer : l'image est trop claire pour ces réglages.")
        return self._save("streamlines", drawing,
                          desc=f"Lignes de flux : écart {p.stream_min:g}–{p.stream_max:g} mm, "
                               f"contours {p.stream_edges:g} %, repli {p.stream_angle:g}°"
                               + self._zone_desc(
                                   f"écart {self.rest_value('stream_min'):g}–"
                                   f"{self.rest_value('stream_max'):g} mm"))

    def _stipple_rest(self, px_per_mm: float) -> dict:
        q = self.rest_params()
        return dict(n_points=int(q.stipple_points), iterations=int(q.stipple_iterations),
                    gamma=float(q.stipple_gamma),
                    r_min=max(0.05, q.stipple_rmin) * px_per_mm,
                    r_max=max(q.stipple_rmin, q.stipple_rmax) * px_per_mm,
                    rotation=q.shape_rotation,
                    hatch_spacing=max(0.05, q.hatch_spacing) * px_per_mm,
                    hatch_angle=q.hatch_angle)

    def make_stipple(self) -> Result:
        """Bouton Pointillisme : cercles, carrés ou triangles répartis selon les
        tons de l'image.

        Source : l'image filtrée si le filtre a été appliqué, sinon l'image
        réglée en niveaux de gris (sans postérisation, pour des tons continus).
        Les tailles sont données en mm et converties en pixels du cadre."""
        p = self.params
        src = self.filtered if self.filtered is not None else \
            imaging.gray(self.adjusted_image())
        px_per_mm = 1.0 / self.layout().scale
        rmin = max(0.05, p.stipple_rmin) * px_per_mm
        rmax = max(p.stipple_rmin, p.stipple_rmax) * px_per_mm
        drawing, _ = stipple.stipple_image(
            src, fill=p.stipple_fill, hatch_spacing=max(0.05, p.hatch_spacing) * px_per_mm,
            hatch_angle=p.hatch_angle, pen=self.pen_width * px_per_mm,
            shape=p.stipple_shape, rotation=p.shape_rotation,
            random_rotation=bool(p.shape_random_rotation),
            n_points=int(p.stipple_points), iterations=int(p.stipple_iterations),
            gamma=float(p.stipple_gamma), r_min=rmin, r_max=rmax,
            no_overlap=bool(p.stipple_no_overlap), method=p.stipple_method,
            seed=int(p.stipple_seed),
            tsp_time=4.0 if p.stipple_shape == "tsp" else 0.0,
            tsp_smooth=int(p.stipple_tsp_smooth),
            cell_inset=max(0.0, p.stipple_cell_inset) * px_per_mm,
            max_edge=max(0.0, p.stipple_max_edge) * px_per_mm,
            zone_mask=self.zone_mask(src.shape), rest=self._stipple_rest(px_per_mm))
        if not drawing:
            raise RuntimeError("Rien à tracer : l'image est trop claire pour ces réglages.")
        names = {"circle": "cercles", "square": "carrés", "triangle": "triangles",
                 "tsp": "trait continu (TSP)", "voronoi": "Voronoï",
                 "cells": "cellules de Voronoï", "delaunay": "triangulation de Delaunay"}
        desc = (f"Pointillisme {'LBG' if p.stipple_method == 'lbg' else 'Lloyd'} : "
                f"{names.get(p.stipple_shape, p.stipple_shape)}, {int(p.stipple_points)} points"
                + self._zone_desc(f"{int(self.rest_value('stipple_points'))} points"))
        return self._save("stipple", drawing, desc=desc)

    # ------------------------------------------------------- mix des vectorisations
    def mix_vectors(self, order, boolean_op: str = "zone", clearance_mm: float = 1.0,
                    fill_mm: float = 3.0) -> Result:
        """Mixe plusieurs vectorisations déjà calculées (contour, spirale, lignes,
        pointillisme) en une seule, comme l'Assemblage : `order` va du dessus vers
        le dessous ; le premier reste entier, chacun des suivants est découpé par
        ceux du dessus (`boolean_op` : "zone", "strokes" ou "none"). Le résultat
        devient la vectorisation courante (<projet>_vectorisation.svg)."""
        if boolean_op not in BOOLEANS:
            raise ValueError("Opération inconnue.")
        order = [k for k in dict.fromkeys(order) if k in VECTOR_PARTS]
        if len(order) < 2:
            raise RuntimeError("Choisissez au moins deux vectorisations à mixer.")
        missing = [VECTOR_PART_LABELS[k] for k in order if k not in self.vector_parts]
        if missing:
            raise RuntimeError("Calculez d'abord : " + ", ".join(missing) + ".")
        lay = self.layout()
        pw, ph = self.page_mm
        mm = {k: lay.to_mm(self.vector_parts[k][0]) for k in order}
        if boolean_op != "none":
            for i, k in enumerate(order[1:], start=1):
                cutter = [p for a in order[:i] for p in mm[a]]
                mask, res = boolean.footprint(cutter, (pw, ph), self.pen_width, boolean_op,
                                              fill_mm, clearance_mm)
                mm[k] = boolean.cut(mm[k], mask, res)
        a = np.array([lay.left_mm, lay.top_mm])
        b = np.array([lay.x0_px, lay.y0_px])
        drawing = [(np.asarray(p) - a) / lay.scale + b for k in reversed(order) for p in mm[k]
                   if len(p) > 1]
        if not drawing:
            raise RuntimeError("Rien à tracer : l'opération a tout supprimé.")
        self.mix_selection = dict((self.mix_selection or {}), mode="layers",
                                  order=list(order), boolean_op=boolean_op,
                                  clearance_mm=float(clearance_mm), fill_mm=float(fill_mm))
        names = " + ".join(VECTOR_PART_LABELS[k] for k in order)
        return self._save("mix", drawing,
                          desc=f"Mix des vectorisations (du dessus vers le dessous) : {names} ; "
                               f"opération : {BOOLEANS[boolean_op]}")

    def mix_mosaic(self, kinds, n: int = 6, sizes: str = "equal", gap_mm: float = 0.0,
                   frames: bool = False, seed: int | None = None, max_angle: float = 0.0,
                   angles: dict | None = None) -> Result:
        """Mix en mosaïque : la zone de l'image est découpée en `n` rectangles
        (1 à 30), de tailles égales (`sizes`="equal") ou au hasard ("random") ;
        chacun reçoit au hasard une des vectorisations `kinds` déjà calculées.
        `gap_mm` : espace entre deux cases ; `frames` : trace leur bord ;
        `max_angle` : rotation au hasard de chaque case (± degrés) ; `angles` :
        rotations imposées {numéro de case: degrés} (souris)."""
        from . import mosaic
        kinds = [k for k in dict.fromkeys(kinds) if k in VECTOR_PARTS]
        if not kinds:
            raise RuntimeError("Choisissez au moins une vectorisation pour la mosaïque.")
        missing = [VECTOR_PART_LABELS[k] for k in kinds if k not in self.vector_parts]
        if missing:
            raise RuntimeError("Calculez d'abord : " + ", ".join(missing) + ".")
        if sizes not in ("equal", "random"):
            raise ValueError("Tailles : equal ou random.")
        n = int(min(max(int(n), 1), 30))
        if seed is None:
            seed = int(np.random.default_rng().integers(1, 1 << 30))
        lay = self.layout()
        x0, y0 = lay.x0_px, lay.y0_px
        area = (x0, y0, x0 + lay.image_w_px, y0 + lay.image_h_px)
        parts = {k: self.vector_parts[k][0] for k in kinds}
        angles = {int(k): float(v) for k, v in (angles or {}).items() if 0 <= int(k) < n}
        manual = list(angles)
        drawing, tiles = mosaic.mosaic(parts, area, n, sizes, gap_mm / lay.scale, frames, seed,
                                       float(max_angle), angles)
        if not drawing:
            raise RuntimeError("Rien à tracer dans la mosaïque.")
        self.mix_selection = dict((self.mix_selection or {}), mode="mosaic",
                                  mosaic=dict(kinds=list(kinds), n=n, sizes=sizes,
                                              gap_mm=float(gap_mm), frames=bool(frames),
                                              seed=int(seed), max_angle=float(max_angle),
                                              angles={str(k): v for k, v in angles.items()}))
        # cases en mm (rotation à la souris)
        self.mosaic_tiles = [mosaic.Tile(tuple(lay.to_mm([np.array(
            [[t.rect[0], t.rect[1]], [t.rect[2], t.rect[3]]])])[0].ravel()), t.kind, t.angle)
            for t in tiles]
        self.mosaic_order = [i for i in range(len(tiles)) if i not in angles] + manual
        used = sorted({t.kind for t in tiles}, key=kinds.index)
        names = ", ".join(VECTOR_PART_LABELS[k] for k in used)
        return self._save("mix", drawing,
                          desc=f"Mosaïque de {n} case{'s' * (n > 1)} "
                               f"({'tailles égales' if sizes == 'equal' else 'tailles au hasard'}"
                               f"{f', rotation ±{max_angle:g}°' if max_angle else ''}"
                               f"{f', {len(angles)} tournée(s) à la main' if angles else ''}"
                               f") : {names}")

    def mosaic_rotate(self, index: int, angle: float) -> Result:
        """Rotation à la souris d'une case de la dernière mosaïque (degrés)."""
        m = (self.mix_selection or {}).get("mosaic")
        if not m:
            raise RuntimeError("Faites d'abord une mosaïque.")
        angles = dict(m.get("angles") or {})
        angles.pop(str(int(index)), None)            # la case retouchée passe au-dessus
        angles[str(int(index))] = float(angle)
        return self.mix_mosaic(m["kinds"], m["n"], m["sizes"], m["gap_mm"], m["frames"],
                               m["seed"], m.get("max_angle", 0.0), angles)

    def merge_available(self) -> list[str]:
        """Calques qu'on peut assembler maintenant (voir MERGE_LAYERS)."""
        out = []
        if self.last_vector is not None:
            out.append("vector")
        if "art" in self.results:
            out.append("art")
        if "svgfill" in self.results:
            out.append("svg")
        return out

    def merge_layers(self, art_mask: str = "none", boolean_op: str = "zone",
                     cut_layer: str = "art", clearance_mm: float = 1.0,
                     fill_mm: float = 3.0, include_subject: bool = True,
                     order=None) -> Result:
        """Bouton Fusionner les calques : réunit sur la même feuille (en mm) les
        calques choisis parmi la dernière vectorisation ("vector"), la création
        ("art") et le SVG de l'Édition SVG ("svg"). Écrit <nom>_fusion.svg et,
        pour chaque calque découpé, <nom>_<calque>_apres_booleen.svg.

        `order` : calques à assembler, **du dessus vers le dessous** (au moins
        deux). Le premier reste intact ; chacun des suivants est découpé par
        tous ceux qui sont au-dessus de lui. Le SVG édité a la priorité : il
        est toujours au-dessus (jamais découpé). Sans `order` (ancienne forme) :
        vectorisation + création, `cut_layer` disant lequel est découpé.

        `art_mask` limite d'abord la création à une zone : "image" / "outside_image"
        (rectangle de la photo) ou "subject" / "background" (sujet détouré).

        `boolean_op` empêche les calques de se superposer : "zone" (la surface
        occupée par un calque est retirée de ceux du dessous), "strokes" (seuls
        les traits sont évités) ou "none" (superposés).
        `clearance_mm` : écart minimal entre deux encres ; `fill_mm` : pour la
        zone, taille des espaces entre traits qui sont bouchés.
        `include_subject` : avec « zone » et un fond détouré actif, toute la
        silhouette du sujet compte dans la zone de la vectorisation."""
        if boolean_op not in BOOLEANS or cut_layer not in CUT_LAYERS:
            raise ValueError("Opération d'assemblage inconnue.")
        if order is None:
            order = ["vector", "art"] if cut_layer == "art" else ["art", "vector"]
        order = list(dict.fromkeys(order))
        if any(k not in MERGE_LAYERS for k in order):
            raise ValueError("Calque d'assemblage inconnu.")
        if "svg" in order:                    # le SVG édité passe toujours devant
            order = ["svg"] + [k for k in order if k != "svg"]
        if len(order) < 2:
            raise RuntimeError("Choisissez au moins deux calques à assembler.")
        missing = [k for k in order if k not in self.merge_available()]
        if missing:
            where = {"vector": "une vectorisation (onglet Vectorisation)",
                     "art": "une création (onglet Création)",
                     "svg": "un SVG ouvert (onglet Édition SVG)"}
            raise RuntimeError("Il faut d'abord " + " et ".join(where[k] for k in missing) + ".")
        vector = self.last_vector
        kinds = {"vector": vector, "art": "art", "svg": "svgfill"}
        paper = self.params.paper
        if any((self.results[kinds[k]].layout.paper, self.results[kinds[k]].layout.orientation)
               != (paper, self.params.orientation) for k in order):
            raise RuntimeError("Les calques n'ont pas tous le format choisi : "
                               "régénérez-les ou changez de format.")
        pw, ph = self.page_mm

        # chaque calque en mm ; le SVG garde ses hachures à part (1er stylo)
        parts_of: dict[str, dict[str, Drawing]] = {}
        for k in order:
            if k == "svg" and self.hatcher is not None:
                parts_of[k] = self.hatcher.pen_parts()
            else:
                parts_of[k] = {"contours": list(self.results[kinds[k]].drawing_mm)}
        if "art" in parts_of and art_mask != "none":
            parts_of["art"]["contours"] = self._mask_drawing(parts_of["art"]["contours"],
                                                             art_mask)

        cut_done = []
        if boolean_op != "none":
            alpha = self.cutout_alpha() if self.params.cutout_enabled else None
            for i, k in enumerate(order[1:], start=1):
                above = order[:i]
                cutter = [p for a in above for sub in parts_of[a].values() for p in sub]
                extra = None
                if (boolean_op == "zone" and include_subject and alpha is not None
                        and "vector" in above):
                    rect = self.layout().image_rect_mm
                    extra = lambda shape, res: boolean.place_image_mask(alpha, rect, shape, res)  # noqa: E731,B023
                if not cutter and extra is None:
                    continue
                mask, res = boolean.footprint(cutter, (pw, ph), self.pen_width, boolean_op,
                                              fill_mm, clearance_mm, extra=extra)
                for name, sub in parts_of[k].items():
                    parts_of[k][name] = boolean.cut(sub, mask, res)
                cut_done.append(k)

        # un calque par stylo (élément -> stylo choisi), dans l'ordre des stylos
        by_pen: dict[int, Drawing] = {}
        for k in ("art", "vector", "svg"):
            if k not in parts_of:
                continue
            for name, sub in parts_of[k].items():
                elem = k if k != "svg" else name
                pen = int(self.merge_pens.get(elem, DEFAULT_PENS.get(elem, 2)))
                by_pen.setdefault(min(max(pen, 1), 8), []).extend(p for p in sub if len(p) > 1)
        self.merge_pen_layers = [(n, by_pen[n]) for n in sorted(by_pen) if by_pen[n]]
        if not self.merge_pen_layers:
            raise RuntimeError("Rien à assembler : l'opération a tout supprimé.")
        page = compute_layout((0.0, 0.0, pw, ph), paper, 0.0,     # identité : mm -> mm
                              self.params.orientation)
        self.merge_selection = (art_mask, dict(boolean_op=boolean_op, cut_layer=cut_layer,
                                               clearance_mm=clearance_mm, fill_mm=fill_mm,
                                               include_subject=include_subject,
                                               order=list(order)))
        # chaque calque tel qu'il est après l'opération
        cut_kinds = {"art": "art_cut", "vector": "vector_cut", "svg": "svg_cut"}
        for k, kind in cut_kinds.items():
            if k == "art" and "art" in order:               # toujours écrit (comme avant)
                self._save("art_cut", parts_of["art"]["contours"], page)
            elif k in cut_done:
                self._save(kind, [p for sub in parts_of[k].values() for p in sub], page)
            else:
                self.results.pop(kind, None)
                Path(self.svg_path_for(kind)).unlink(missing_ok=True)
        self.merge_hatches = []
        return self._save("merge", [p for _n, d in self.merge_pen_layers for p in d], page)

    def _mask_drawing(self, drawing_mm: Drawing, mode: str) -> Drawing:
        """Garde la partie du tracé (en mm sur la feuille) dans / hors d'une zone."""
        if mode not in ART_MASKS:
            raise ValueError(f"Masque inconnu : {mode}")
        if self.image is None:
            raise RuntimeError("Ce masque a besoin d'une image ouverte.")
        lay = self.layout()
        left, top, iw, ih = lay.image_rect_mm
        alpha = None
        if mode in ("subject", "background"):
            alpha = self.cutout_alpha()
            if alpha is None:
                raise RuntimeError("Ce masque a besoin d'un détourage : cliquez d'abord "
                                   "sur « Détourer » (onglet Image).")
        h, w = self.image.shape[:2]
        out: Drawing = []
        for poly in drawing_mm:
            p = densify(poly, 0.5)
            x, y = p[:, 0], p[:, 1]
            in_rect = (x >= left) & (x <= left + iw) & (y >= top) & (y <= top + ih)
            if alpha is None:
                inside = in_rect
            else:
                ix = np.clip(((x - left) / lay.scale).astype(int), 0, w - 1)
                iy = np.clip(((y - top) / lay.scale).astype(int), 0, h - 1)
                inside = in_rect & (alpha[iy, ix] > 0.5)
            keep = inside if mode in ("image", "subject") else ~inside
            edges = np.diff(np.r_[0, keep.astype(np.int8), 0])
            for a, b in zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)):
                if b - a >= 2:
                    out.append(p[a:b])
        return out

    # ------------------------------------------------------- création
    ART_NAME = DEFAULT_PROJECT

    @property
    def art_params(self):
        """Réglages du générateur choisi."""
        return self.art if self.art_kind == "radial" else self.gen[self.art_kind]

    def set_art(self, kind: str, params) -> None:
        self.art_kind = kind
        if kind == "radial":
            self.art = params
        else:
            self.gen[kind] = params

    def make_art(self) -> Result:
        """Section Création : dessin génératif (sans image) avec le générateur choisi.
        Les réglages sont enregistrés dans le SVG (élément <desc>)."""
        paper = self.page_mm
        drawing, (w, h) = generators.generate(self.art_kind, self.art_params, paper)
        if not drawing:
            raise RuntimeError("Rien à dessiner : vérifiez les réglages.")
        self._art_raw = (drawing, (w, h), generators.describe(self.art_kind, self.art_params),
                         paper)
        return self._place_art()

    def art_layout(self, size=None) -> PageLayout:
        w, h = size or self._art_raw[1]
        return compute_layout((0.0, 0.0, w, h), self.params.paper, self.params.margin_mm,
                              self.params.orientation, self.work_area())

    def art_placed(self, place: ArtPlace | None = None):
        """La création placée (px du générateur), sans la découper ni l'écrire."""
        drawing, (w, h), _desc, _paper = self._art_raw
        place = place or self.art_place
        if place.is_identity:
            return [np.asarray(p, float) for p in drawing]
        lay = self.art_layout()
        return place_3d(drawing, (w / 2, h / 2), place, max(w, h), 1.0 / lay.scale)

    def _place_art(self) -> Result:
        drawing, (w, h), desc, _paper = self._art_raw
        lay = self.art_layout()
        placed = self.art_placed()
        if not self.art_place.is_identity:
            # ce qui sort de la feuille est coupé
            pw, ph = self.page_mm
            a = np.array([lay.left_mm, lay.top_mm])
            x0, y0 = (np.array([0.0, 0.0]) - a) / lay.scale
            x1, y1 = (np.array([pw, ph]) - a) / lay.scale
            placed = _clip_rect(placed, (x0, y0, x1, y1), max(w, h) / 500)
            pl = self.art_place
            desc = (f"{desc} | placement : taille {pl.scale * 100:.0f} %, rotation X "
                    f"{pl.rx:g}° Y {pl.ry:g}° Z {pl.rz:g}°, perspective {pl.perspective:g}, "
                    f"décalage {pl.offset[0]:g} × {pl.offset[1]:g} mm")
        if not placed:
            raise RuntimeError("La création est entièrement hors de la feuille.")
        return self._save("art", placed, lay, desc=desc)

    def set_art_place(self, **kw) -> Result:
        """Change la taille (scale), le déplacement (offset, mm), les rotations
        rx / ry / rz (degrés) ou la perspective de la création, sans la
        régénérer. reset=True : retour au placement d'origine."""
        if kw.pop("reset", False):
            self.art_place = ArtPlace()
        if kw:
            self.art_place = replace(self.art_place, **kw)
        if self._art_raw is None or self._art_raw[3] != self.page_mm:
            return self.make_art()
        return self._place_art()

    # ------------------------------------------------------- GCODE
    GCODE_KINDS = (*VECTOR_KINDS, "art", "merge", "art_cut", "vector_cut", "stl", "svgfill")
    GCODE_LABELS = {"vector": "Vectorisation", "art": "Création", "merge": "Fusion",
                    "art_cut": "Création après booléen",
                    "vector_cut": "Vectorisation après booléen",
                    "stl": "3D", "svgfill": "SVG hachuré"}

    def gcode_candidates(self) -> list[str]:
        """Tracés calculés pour lesquels on peut produire un GCODE (un par SVG créé)."""
        return [k for k in self.GCODE_KINDS if k in self.results]

    def make_gcode(self, kinds=None, out_dir=None) -> list[tuple[str, Path, "gcode.Stats"]]:
        """Écrit un fichier .gcode à côté de chaque SVG demandé (par défaut : tous),
        ou dans `out_dir` s'il est donné (export)."""
        kinds = self.gcode_candidates() if kinds is None else \
            [k for k in kinds if k in self.results]
        if not kinds:
            raise RuntimeError("Aucun tracé à convertir : générez d'abord une vectorisation, "
                               "une création ou un assemblage.")
        done = []
        for k in kinds:
            r = self.results[k]
            target = r.svg_path.with_suffix(".gcode") if out_dir is None else \
                Path(out_dir) / (r.svg_path.stem + ".gcode")
            if not any(len(p) > 1 for p in r.drawing_mm):     # rien à tracer
                if out_dir is None:
                    target.unlink(missing_ok=True)
                continue
            page = (r.layout.width_mm, r.layout.height_mm)
            layers = names = None
            pl = self.pen_layers(k, r.drawing_mm)
            if len(pl) > 1:
                # un passage par stylo (stylo 1 d'abord), pause entre deux
                layers = [d for _n, d in pl]
                names = [pen_label(n) for n, _d in pl]
            elif k == "merge" and self.merge_hatches:
                # fusion avec un SVG hachuré : ses hachures d'abord, puis le reste
                n = len(self.merge_hatches)
                layers = [r.drawing_mm[:n], r.drawing_mm[n:]]
                names = ["hachures", "contours"]
            path, st = gcode.write(target, r.drawing_mm, page,
                                   self.gcode, r.svg_path.stem, layers, names)
            self.gcode_stats[k] = st
            done.append((k, path, st))
        return done

    def gcode_from_svg(self, svg_path, out_path=None) -> tuple[Path, "gcode.Stats"]:
        """GCODE d'un fichier SVG quelconque (le cadre de repère n'est pas tracé)."""
        svg_path = Path(svg_path)
        drawing, page = gcode.svg_to_drawing_mm(svg_path)
        if not drawing:
            raise RuntimeError(f"Aucun tracé dans {svg_path.name}.")
        return gcode.write(out_path or svg_path.with_suffix(".gcode"), drawing, page,
                           self.gcode, svg_path.stem)

    # ------------------------------------------------------- export
    def export_svgs(self, folder, kinds=None) -> list[Path]:
        """Copie les SVG produits dans un dossier (mêmes noms de fichiers)."""
        folder = Path(folder)
        kinds = list(self.results) if kinds is None else [k for k in kinds if k in self.results]
        if not kinds:
            raise RuntimeError("Aucun SVG à exporter : générez d'abord un tracé.")
        return [self.save_as(k, folder / self.results[k].svg_path.name) for k in kinds]

    def export_gcodes(self, folder, kinds=None) -> list[tuple[str, Path, "gcode.Stats"]]:
        """Génère les GCODE (réglages de la section GCODE) dans un dossier."""
        return self.make_gcode(kinds, out_dir=folder)

    # ------------------------------------------------------- projet
    def save_project(self, path) -> Path:
        """Enregistre tout le travail en cours dans un fichier .AAD."""
        from . import project
        self.project_file = project.save(self, path)
        return self.project_file

    @classmethod
    def load_project(cls, path, output_dir=None) -> "Session":
        """Rouvre un fichier .AAD (ou .eatyone, ancienne version) : nouvelle session."""
        from . import project
        return project.load(path, output_dir)

    # ------------------------------------------------------- hachures dans un SVG
    @property
    def svg_rotation(self) -> float:
        """Rotation de l'objet SVG actif (degrés, sens horaire)."""
        return self.hatcher.rotation if self.hatcher is not None else 0.0

    def _new_placement(self) -> str:
        return self.svg_placement if self.svg_placement in ("fit", "original") else "fit"

    def open_svg(self, path) -> Result:
        """Ouvre un SVG dans l'Édition SVG (nouveau document), recentré sur la feuille."""
        p = self.params
        path = self.import_source(path)           # copié dans le dossier du projet
        self.hatcher = svgedit.SvgHatcher(path, self.page_mm, p.margin_mm,
                                          self._new_placement(), self.pen_width,
                                          self.svg_gap_mm, area=self.work_area())
        return self._save_svgfill()

    def add_svg(self, path) -> Result:
        """Ajoute un SVG au document ouvert (concaténation) ; sans document,
        c'est une simple ouverture. Le nouvel objet devient l'objet actif."""
        if self.hatcher is None:
            return self.open_svg(path)
        self.hatcher.add_file(self.import_source(path), self._new_placement())
        return self._save_svgfill()

    EDITABLE = {"vector": "Vectorisation", "art": "Création", "stl": "3D", "merge": "Fusion"}

    def editable_results(self) -> list[str]:
        """Tracés qu'on peut reprendre dans l'Édition SVG (voir EDITABLE)."""
        kinds = {"vector": self.last_vector, "art": "art", "stl": "stl", "merge": "merge"}
        return [k for k, kind in kinds.items() if kind and kind in self.results]

    def edit_result(self, which: str) -> Result:
        """Reprend la vectorisation ("vector"), la création ("art") ou la fusion
        ("merge") dans l'Édition SVG, comme un SVG de plus, à sa place exacte
        sur la feuille et à sa taille. On peut ensuite la déplacer, l'unir, la
        hachurer, lui ajouter une ombre… comme n'importe quel SVG."""
        kind = {"vector": self.last_vector, "art": "art", "stl": "stl",
                "merge": "merge"}.get(which)
        if kind is None or kind not in self.results:
            raise RuntimeError(f"Pas encore de {self.EDITABLE.get(which, which).lower()} "
                               "à reprendre.")
        r = self.results[kind]
        if not r.svg_path.exists():
            self._write_svg(r.svg_path, r.drawing_mm, r.layout, r.desc, kind)
        if self.hatcher is None:
            p = self.params
            self.hatcher = svgedit.SvgHatcher(r.svg_path, self.page_mm, p.margin_mm, "fit",
                                              self.pen_width, self.svg_gap_mm,
                                              source=r.drawing_mm, keep_position=True,
                                              area=self.work_area())
        else:
            self.hatcher.add_file(r.svg_path, source=r.drawing_mm, keep_position=True)
        return self._save_svgfill()

    def remove_svg(self, oid: int | None = None) -> Result:
        """Retire un SVG du document (par défaut l'objet actif)."""
        if self.hatcher is None:
            raise RuntimeError("Aucun SVG ouvert.")
        if not self.hatcher.remove_object(oid):
            raise RuntimeError("Le document doit garder au moins un SVG.")
        return self._save_svgfill()

    def place_svg(self) -> Result:
        """Replace le document (format, marges, épaisseur, interstices)."""
        if self.hatcher is None:
            raise RuntimeError("Aucun SVG ouvert.")
        p = self.params
        self.hatcher.area = self.work_area()
        self.hatcher.configure(self.page_mm, p.margin_mm, None, self.pen_width,
                               self.svg_gap_mm)
        return self._save_svgfill()

    def transform_svg(self, rotation: float | None = None, width_mm: float | None = None,
                      height_mm: float | None = None, keep_ratio: bool = True,
                      placement: str | None = None, translate=None, position=None,
                      oid: int | None = None, record: bool = True) -> Result:
        """Déplace / tourne / redimensionne un SVG du document (par défaut
        l'objet actif ; `oid` le rend actif).

        `rotation` : angle absolu en degrés (sens horaire). `width_mm` /
        `height_mm` : dimensions avant rotation ; avec `keep_ratio`, l'autre
        dimension suit (placement « dimensions choisies »). `placement` "fit" /
        "original" recalcule l'échelle. `translate` (dx, dy) déplace de tant de
        mm ; `position` (x, y) met le centre de l'objet à cet endroit de la
        feuille ; `placement="center"` le recentre."""
        h = self.hatcher
        if h is None:
            raise RuntimeError("Aucun SVG ouvert.")
        if oid is not None and not h.set_active(oid):
            raise ValueError("Objet inconnu.")
        o = h.obj
        if placement == "center":
            placement, center = None, True
        else:
            center = False
        if placement is not None and placement not in svgedit.PLACEMENTS:
            raise ValueError(f"Placement inconnu : {placement}")
        scale = None
        if width_mm is not None or height_mm is not None:
            if width_mm is not None and width_mm <= 0 or height_mm is not None and height_mm <= 0:
                raise ValueError("Les dimensions doivent être positives.")
            sx, sy = o.sx, o.sy
            w0, h0 = (float(v) for v in o.source_size)
            if width_mm is not None:
                nsx = width_mm / w0
                nsy = nsx / sx * sy if keep_ratio and height_mm is None else sy
                sx, sy = nsx, nsy
            if height_mm is not None:
                nsy = height_mm / h0
                if keep_ratio and width_mm is None:
                    sx = nsy / sy * sx
                sy = nsy
            scale = (sx, sy)
        if record:
            h.push_history()
        if center or placement == "fit":         # ajuster = remplir la feuille, recentré
            o.tx = o.ty = 0.0
        h.set_transform(rotation=rotation, scale=scale, placement=placement,
                        translate=translate, position=position)
        return self._save_svgfill()

    def hatch_selection(self) -> Result:
        if self.hatcher is None:
            raise RuntimeError("Aucun SVG ouvert.")
        if not self.hatcher.selected_labels():
            raise RuntimeError("Sélectionnez d'abord des surfaces (clic dans l'aperçu).")
        self.hatcher.push_history()
        self.hatcher.hatch_selection(self.hatch)
        return self._save_svgfill()

    # ---- hachures en flux
    def add_guide(self, points_mm, center: bool = True) -> bool:
        if self.hatcher is None:
            raise RuntimeError("Aucun SVG ouvert.")
        self.hatcher.push_history()
        ok = self.hatcher.add_guide(points_mm, center)
        if not ok:
            self.hatcher.history.pop()
        return ok

    def clear_guides(self) -> int:
        if self.hatcher is None or not self.hatcher.guides:
            return 0
        self.hatcher.push_history()
        return self.hatcher.clear_guides()

    def flow_selection(self) -> Result:
        """Remplit les surfaces sélectionnées de hachures qui suivent les guides
        (en travers, ou le long avec flow_perpendicular=False)."""
        if self.hatcher is None:
            raise RuntimeError("Aucun SVG ouvert.")
        if not self.hatcher.selected_labels():
            raise RuntimeError("Sélectionnez d'abord des surfaces (clic dans l'aperçu).")
        if not self.hatcher.guides:
            raise RuntimeError("Tracez d'abord au moins un guide (outil Guide) dans les "
                               "surfaces choisies.")
        self.hatcher.push_history()
        self.hatcher.flow_selection(self.hatch, self.flow_perpendicular)
        return self._save_svgfill()

    def reset_svg(self):
        """Vide l'Édition SVG : document, sélection, hachures, ombres, guides et
        historique. Le fichier déjà enregistré dans le projet n'est pas effacé."""
        self.hatcher = None
        self.results.pop("svgfill", None)
        self.gcode_stats.pop("svgfill", None)

    def stl_to_svg_edit(self) -> Result:
        """Exporte l'objet 3D en SVG (lignes visibles) et l'ouvre dans l'Édition
        SVG, prêt pour les ombres et les hachures."""
        r = self.export_stl()
        return self.open_svg(r.svg_path)

    def unhatch_selection(self) -> Result:
        if self.hatcher is None:
            raise RuntimeError("Aucun SVG ouvert.")
        if self.hatcher.filled_labels() & self.hatcher.selected_labels():
            self.hatcher.push_history()
        self.hatcher.remove_fill_selection()
        return self._save_svgfill()

    def hatch_polygons(self, remove: bool = False) -> Result:
        """Hachure (ou vide) les formes choisies dans les modes Union / Ombre,
        avec les réglages de hachures, comme si on avait cliqué leurs surfaces."""
        self._need_polygons()
        h = self.hatcher
        seeds = [q for q in h.polygon_seeds() if h._region_src(q)]
        if not seeds:
            raise RuntimeError("Ces formes sont trop petites pour être hachurées.")
        keep = h.selection
        h.selection = seeds
        try:
            if remove:
                if not h.filled_labels() & h.selected_labels():
                    return self._save_svgfill()
                h.push_history()
                h.remove_fill_selection()
            else:
                h.push_history()
                h.hatch_selection(self.hatch)
        finally:
            h.selection = keep
        return self._save_svgfill()

    # ---- formes : union et ombre portée
    def _need_polygons(self):
        if self.hatcher is None:
            raise RuntimeError("Aucun SVG ouvert.")
        if not self.hatcher.selected_polygons():
            raise RuntimeError("Sélectionnez d'abord des formes fermées (clic dans l'aperçu).")

    # ---- gouttes d'eau sur les contours
    def drip_selection(self, **kw) -> Result:
        """Gouttes au hasard sur les formes sélectionnées, avec les réglages
        self.drip (modifiables ici : count, length_min, length_max, width,
        inside, seed)."""
        self._need_polygons()
        if kw:
            self.drip = replace(self.drip, **kw)
        if not self.hatcher.generate_drips(self.drip):
            raise RuntimeError("Aucune goutte n'a pu être placée sur ces formes.")
        return self._save_svgfill()

    def undrip_selection(self) -> Result:
        self._need_polygons()
        self.hatcher.remove_drips_selection()
        return self._save_svgfill()

    def move_drip(self, i: int, x: float, y: float) -> Result:
        """Fait glisser la goutte i le long de son contour, au plus près de (x, y)."""
        h = self.hatcher
        if h is None or not (0 <= i < len(h.drips)):
            raise RuntimeError("Goutte inconnue.")
        h.move_drip(i, h.drip_t_at(i, x, y))
        return self._save_svgfill()

    def union_selection(self) -> Result:
        """Unit les formes sélectionnées (contours intérieurs supprimés)."""
        self._need_polygons()
        self.hatcher.union_selection()
        return self._save_svgfill()

    def shadow_selection(self, tag=None) -> Result:
        """Ombre portée des formes sélectionnées, avec les réglages `self.shadow`."""
        self._need_polygons()
        self.hatcher.shadow_selection(self.shadow, tag)
        return self._save_svgfill()

    def hatch_shadows(self, on: bool = True) -> Result:
        """Hachure (réglages `self.hatch`) ou vide les ombres des formes choisies."""
        self._need_polygons()
        if not self.hatcher.shadowed(self.hatcher.selected_polygons()):
            raise RuntimeError("Les formes choisies n'ont pas d'ombre.")
        self.hatcher.hatch_shadow_selection(self.hatch if on else None)
        return self._save_svgfill()

    def unshadow_selection(self) -> Result:
        self._need_polygons()
        self.hatcher.remove_shadow_selection()
        return self._save_svgfill()

    def border_svg(self, tag=None) -> Result:
        """Ajoute (ou met à jour) la bordure autour du SVG, réglages `self.border`."""
        if self.hatcher is None:
            raise RuntimeError("Aucun SVG ouvert.")
        self.hatcher.set_border(self.border, tag)
        return self._save_svgfill()

    def unborder_svg(self) -> Result:
        if self.hatcher is None:
            raise RuntimeError("Aucun SVG ouvert.")
        self.hatcher.set_border(None)
        return self._save_svgfill()

    def undo_svg(self) -> Result:
        """Annule la dernière modification du SVG (union, ombre, hachures)."""
        if self.hatcher is None or not self.hatcher.undo():
            raise RuntimeError("Rien à annuler.")
        return self._save_svgfill()

    def _save_svgfill(self) -> Result:
        h = self.hatcher
        pw, ph = h.page_mm
        page = compute_layout((0.0, 0.0, pw, ph), self.params.paper, 0.0,
                              self.params.orientation)
        stem = re.sub(r'[\\/:*?"<>|]+', "_", h.stem).strip(" .") or "svg"
        folder = Path(self.output_dir) if self.title else Path(self.output_dir) / stem
        path = folder / f"{stem}_hachures.svg"
        return self._save("svgfill", h.result(), page, path=path)

    # ------------------------------------------------------- STL
    def open_stl(self, path) -> "stl3d.Mesh":
        """Ouvre un fichier STL (copié dans le dossier du projet) ; vue de 3/4
        ajustée à la feuille."""
        path = self.import_source(path)
        mesh = stl3d.Mesh(stl3d.read_stl(path))
        self.stl_path, self.stl_mesh = path, mesh
        self.stl_view = stl3d.StlView()
        self.stl_svg = None
        self.results.pop("stl", None)
        return mesh

    def open_svg_extrude(self, path, **kw) -> "stl3d.Mesh":
        """Importe un SVG dans l'onglet 3D : ses formes fermées deviennent des
        solides (trous compris), ses tracés ouverts des parois, sur l'épaisseur
        choisie. L'objet obtenu est écrit en <svg>_extrusion.stl dans le projet,
        puis se manipule comme un STL."""
        path = self.import_source(path)
        if not stl3d.svg_outlines(path):
            raise ValueError("Ce SVG ne contient aucun tracé.")
        self.stl_svg = path
        self.stl_extrude = replace(self.stl_extrude, **kw)
        mesh = self._build_extrusion()
        self.stl_view = stl3d.StlView()
        return mesh

    def set_extrude(self, **kw) -> "stl3d.Mesh":
        """Change l'épaisseur (depth_mm), le chanfrein (bevel_mm) ou le mode
        (solid) de l'extrusion ; l'orientation et le placement sont gardés."""
        if self.stl_svg is None:
            raise RuntimeError("Importez d'abord un SVG à extruder.")
        old = self.stl_extrude
        self.stl_extrude = replace(old, **kw)
        try:
            return self._build_extrusion()
        except Exception:
            self.stl_extrude = old
            raise

    def _build_extrusion(self) -> "stl3d.Mesh":
        tris = stl3d.extrude(stl3d.svg_outlines(self.stl_svg), self.stl_extrude)
        folder = self.project_dir
        folder.mkdir(parents=True, exist_ok=True)
        out = folder / f"{Path(self.stl_svg).stem}_extrusion.stl"
        stl3d.write_stl(out, tris)
        self.stl_path, self.stl_mesh = out, stl3d.Mesh(tris)
        self.results.pop("stl", None)
        return self.stl_mesh

    def export_extrusion_stl(self, path=None) -> Path:
        """Enregistre l'objet extrudé en fichier STL (binaire, en mm). Par
        défaut dans le dossier du projet : <projet>_<svg>_extrusion.stl."""
        if self.stl_svg is None:
            raise RuntimeError("Importez d'abord un SVG à extruder (onglet 3D).")
        tris = stl3d.extrude(stl3d.svg_outlines(self.stl_svg), self.stl_extrude)
        if path is None:
            self.project_dir.mkdir(parents=True, exist_ok=True)
            path = self.project_dir / f"{self.project_name}_{Path(self.stl_svg).stem}_extrusion.stl"
        path = Path(path)
        if path.suffix.lower() != ".stl":
            path = path.with_suffix(".stl")
        path.parent.mkdir(parents=True, exist_ok=True)
        stl3d.write_stl(path, tris)
        return path

    def _need_stl(self) -> "stl3d.Mesh":
        if self.stl_mesh is None:
            if self.stl_path is None or not Path(self.stl_path).exists():
                raise RuntimeError("Ouvrez d'abord un fichier STL.")
            self.stl_mesh = stl3d.Mesh(stl3d.read_stl(self.stl_path))
        return self.stl_mesh

    def stl_projection(self, view=None) -> "stl3d.Projection":
        return stl3d.Projection(self._need_stl(), view or self.stl_view, self.page_mm,
                                self.params.margin_mm, area=self.work_area())

    def stl_orbit(self, dx_deg: float, dy_deg: float, view=None) -> "stl3d.StlView":
        """Tourne l'objet comme une boule sous la souris : un glissé horizontal
        tourne autour de la verticale de l'écran, un glissé vertical autour de
        l'horizontale. Renvoie la nouvelle vue (sans la garder)."""
        v = view or self.stl_view
        from scipy.spatial.transform import Rotation
        turn = Rotation.from_euler("yx", [dx_deg, dy_deg], degrees=True).as_matrix()
        rx, ry, rz = stl3d.euler(turn @ v.matrix)
        return replace(v, rx=rx, ry=ry, rz=rz)

    def set_stl_view(self, **kw) -> "stl3d.StlView":
        """Change l'orientation (rx, ry, rz), la largeur (width_mm, None :
        ajustée), le déplacement (offset) ou le seuil des arêtes vives (crease)."""
        self._need_stl()
        if "view" in kw:
            kw = dict(zip(("rx", "ry", "rz"), stl3d.VIEWS[kw.pop("view")]), **kw)
        if "width_mm" in kw and kw["width_mm"] is not None and kw["width_mm"] <= 0:
            raise ValueError("La largeur doit être positive.")
        self.stl_view = replace(self.stl_view, **kw)
        return self.stl_view

    def stl_parts(self, view=None) -> tuple[Drawing, Drawing]:
        """(objet : lignes visibles et remplissage, ombre portée) sur la feuille."""
        v = view or self.stl_view
        pr = self.stl_projection(v)
        lines = stl3d.hidden_lines(pr, v.crease)
        obj = lines + stl3d.fill_faces(pr, lines, self.stl_fill)
        return obj, stl3d.shadow_lines(pr, self.stl_shadow)

    def stl_lines(self, view=None) -> Drawing:
        """Lignes visibles de l'objet sur la feuille, puis son ombre (sans rien
        enregistrer)."""
        obj, shadow = self.stl_parts(view)
        return obj + shadow

    def set_stl_shadow(self, **kw) -> "stl3d.StlShadow":
        """Ombre portée de l'objet : enabled, distance (mm), angle (°), hatch,
        hatch_spacing (mm), hatch_angle (°). Elle fait partie du SVG exporté, pas
        du fichier STL de l'extrusion."""
        self.stl_shadow = replace(self.stl_shadow, **kw)
        self.results.pop("stl", None)
        return self.stl_shadow

    def set_stl_fill(self, **kw) -> "stl3d.StlFill":
        """Remplissage des faces visibles : enabled, faces ("top" / "sides" /
        "all"), angle (°), spacing (mm, écart moyen), randomness (0-100 %)."""
        if "faces" in kw and kw["faces"] not in stl3d.STL_FILL_FACES:
            raise ValueError("Faces inconnues.")
        self.stl_fill = replace(self.stl_fill, **kw)
        self.results.pop("stl", None)
        return self.stl_fill

    def export_stl(self) -> Result:
        """Enregistre <projet>_stl.svg : les contours visibles de l'objet, tel
        qu'il est orienté et placé."""
        obj, shadow = self.stl_parts()
        if not obj:
            raise RuntimeError("Aucune ligne visible avec ces réglages.")
        lines = obj + shadow
        self.stl_split = len(obj)
        pw, ph = self.page_mm
        page = compute_layout((0.0, 0.0, pw, ph), self.params.paper, 0.0,
                              self.params.orientation)
        v = self.stl_view
        src = f"SVG extrudé {Path(self.stl_svg).name} ({self.stl_extrude.depth_mm:g} mm)" \
            if self.stl_svg is not None else f"STL {Path(self.stl_path).name}"
        desc = (f"{src} · rotation {v.rx:g}/{v.ry:g}/{v.rz:g}° · "
                f"arêtes vives > {v.crease:g}°")
        f = self.stl_fill
        if f.enabled:
            desc += (f" · remplissage {stl3d.STL_FILL_FACES[f.faces].lower()} : {f.angle:g}°, "
                     f"écart {f.spacing:g} mm, aléa {f.randomness:g} %")
        sh = self.stl_shadow
        if sh.enabled:
            desc += (f" · ombre {sh.distance:g} mm à {sh.angle:g}°"
                     + (f", hachurée (écart {sh.hatch_spacing:g} mm)" if sh.hatch else ""))
        return self._save("stl", lines, page, desc=desc)

    # ------------------------------------------------------- SVG externe
    def import_svg(self, path: str | Path) -> Result:
        """Import d'un SVG externe (fileSelected2 / GeoLoad, désactivés dans
        l'interface d'origine), mis à l'échelle du format de papier."""
        path = Path(path)
        drawing = svg_io.geo_load(path)
        if not drawing:
            raise RuntimeError(f"Aucun tracé trouvé dans {path}.")
        if not self.image_name:
            self.image_name = path.stem
        layout = compute_layout(drawing_rect(drawing), self.params.paper, self.params.margin_mm,
                                self.params.orientation, self.work_area())
        return self._save("import", drawing, layout)

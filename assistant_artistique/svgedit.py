"""Édition de fichiers SVG : placement, union, ombre, bordure, hachures.

0. Un document contient un ou plusieurs **objets** : un par fichier SVG ouvert.
   Chacun a sa propre transformation (position, rotation, échelles) ; tous
   ensemble forment un seul dessin, enregistré dans un seul fichier SVG
   (concaténation).
1. Chaque SVG est lu (courbes aplaties, en mm), puis placé sur la feuille
   choisie : ajusté à la feuille (marges comprises) ou à sa taille d'origine,
   centré puis éventuellement déplacé.
2. Les **surfaces** sont les zones fermées par les traits. Elles sont repérées sur
   une carte fine de la feuille (≈ 0,1 mm) : les traits y sont dessinés à
   l'épaisseur du stylo (plus une éventuelle « fermeture » des petits interstices),
   et chaque zone d'un seul tenant entre les traits devient une surface.
   Une surface est désignée par un point (clic), mémorisé dans les coordonnées
   de l'objet SVG sous le clic : sélection et remplissages suivent l'objet quand
   il est replacé (autre format, déplacement, rotation, taille, épaisseur…).
3. Les surfaces choisies sont remplies de **hachures** : lignes parallèles
   (écart, angle, croisillons, marge au bord), éventuellement reliées en zigzag
   pour lever le stylo moins souvent.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from pathlib import Path

import cv2
import numpy as np

from . import boolean
from .geometry import Drawing

PLACEMENTS = {"fit": "Ajuster à la feuille (marges)", "original": "Taille d'origine",
              "custom": "Dimensions choisies"}


@dataclass
class HatchParams:
    spacing: float = 1.0        # mm entre deux hachures
    angle: float = 45.0         # degrés
    cross: bool = False         # croisillons (second passage à +90°)
    inset: float = 0.3          # mm laissés libres le long des traits (en plus du ½ stylo)
    connect: bool = True        # relier les hachures en zigzag (moins de levers de stylo)


@dataclass
class Fill:
    """Remplissage d'une ou plusieurs surfaces, désignées par des points
    (coordonnées du SVG d'origine)."""
    seeds: list
    params: HatchParams
    lines: Drawing = field(default_factory=list)
    # hachures en flux : guides (oid, points dans le repère du SVG) ; None :
    # hachures droites ordinaires
    guides: list | None = None
    perpendicular: bool = True          # hachures en travers des guides (sinon le long)

    def copy(self) -> "Fill":
        return Fill(list(self.seeds), replace(self.params), list(self.lines),
                    None if self.guides is None else [(o, np.array(g)) for o, g in self.guides],
                    self.perpendicular)


EDIT_MODES = {"hatch": "Hachures", "union": "Union", "shadow": "Ombre", "drips": "Gouttes",
              "border": "Bordure"}
BORDER_SHAPES = {"rect": "Rectangle", "round": "Rectangle arrondi", "contour": "Contour du dessin"}


@dataclass
class BorderParams:
    shape: str = "rect"         # voir BORDER_SHAPES
    distance: float = 5.0       # écart entre le dessin et la bordure (mm, d'axe à axe)
    radius: float = 5.0         # rayon des coins (rectangle arrondi, mm)


@dataclass
class ShadowParams:
    distance: float = 3.0       # décalage de l'ombre sur la feuille (mm)
    angle: float = 45.0         # direction de l'ombre : 0° = droite, 90° = bas (sens horaire)


@dataclass
class DripParams:
    """Effet « gouttes d'eau » : des coulures qui pendent des contours."""
    count: int = 4              # gouttes par forme
    length_min: float = 6.0     # longueur (mm), du contour au bas de la goutte
    length_max: float = 18.0
    width: float = 4.0          # diamètre de la goutte (mm)
    inside: bool = False        # à l'intérieur de la forme (sinon à l'extérieur)
    seed: int = 1


@dataclass
class Drip:
    owner: int                  # forme qui porte la goutte
    t: float                    # position le long du contour (0 à 1)
    length: float               # mm
    width: float                # mm
    inside: bool = False

    def copy(self) -> "Drip":
        return replace(self)


@dataclass
class Shadow:
    owners: list                # identifiants des polygones qui portent cette ombre
    params: ShadowParams
    hatch: "HatchParams | None" = None   # hachures dans l'ombre (None : vide)

    def copy(self) -> "Shadow":
        return Shadow(list(self.owners), replace(self.params),
                      replace(self.hatch) if self.hatch else None)


def _usable(page_mm, margin_mm, area):
    from .layout import usable_rect
    try:
        return usable_rect(page_mm, margin_mm, area)
    except ValueError:
        pw, ph = page_mm
        return (0.0, 0.0, pw, ph)


NET_BASE = 1_000_000          # numéros des faces de réseau : -(objet × NET_BASE + k + 1)


def _polygonal(geom):
    """Partie surfacique d'une géométrie shapely (polygones valides)."""
    from shapely.geometry import MultiPolygon, Polygon
    if geom.is_empty:
        return Polygon()
    if not geom.is_valid:
        import shapely
        geom = shapely.make_valid(geom)
    if isinstance(geom, (Polygon, MultiPolygon)):
        return geom
    parts = [g for g in getattr(geom, "geoms", []) if isinstance(g, (Polygon, MultiPolygon))]
    from shapely.ops import unary_union
    return unary_union(parts) if parts else Polygon()


def _lines(geom) -> list[np.ndarray]:
    """Polylignes (N, 2) d'une géométrie linéaire shapely, morceaux raccordés."""
    from shapely.ops import linemerge
    if geom.is_empty:
        return []
    if geom.geom_type == "MultiLineString":
        geom = linemerge(geom)
    parts = getattr(geom, "geoms", [geom])
    out = []
    for g in parts:
        if g.geom_type in ("LineString", "LinearRing") and len(g.coords) > 1:
            out.append(np.asarray(g.coords, float))
        elif hasattr(g, "geoms"):
            out += _lines(g)
    return out


class SvgObject:
    """Un fichier SVG du document, avec sa transformation sur la feuille.

    Coordonnées « locales » : celles du fichier (mm). Sur la feuille :
        page = M · (local − centre) + décalage
    avec M = rotation · échelles ; le décalage centre l'objet transformé sur la
    feuille, plus la translation (tx, ty) choisie à la souris ou au clavier."""

    def __init__(self, oid: int, path, source: Drawing, ids: list[int],
                 placement: str = "fit"):
        self.oid = oid
        self.path = Path(path)
        self.source: Drawing = list(source)
        self.ids: list[int] = list(ids)
        self.placement = placement
        self.rotation, self.sx, self.sy = 0.0, 1.0, 1.0
        self.tx, self.ty = 0.0, 0.0
        self.matrix = np.eye(2)
        self.offset = np.zeros(2)
        self.center = np.zeros(2)
        self.source_size = np.ones(2)

    def copy(self) -> "SvgObject":
        o = SvgObject(self.oid, self.path, self.source, self.ids, self.placement)
        o.rotation, o.sx, o.sy, o.tx, o.ty = self.rotation, self.sx, self.sy, self.tx, self.ty
        o.matrix, o.offset = self.matrix.copy(), self.offset.copy()
        o.center, o.source_size = self.center.copy(), self.source_size.copy()
        return o

    def state(self) -> dict:
        return {"placement": self.placement, "rotation": self.rotation, "sx": self.sx,
                "sy": self.sy, "tx": self.tx, "ty": self.ty}

    def _rot(self) -> np.ndarray:
        t = math.radians(self.rotation)
        c, s = math.cos(t), math.sin(t)
        return np.array([[c, -s], [s, c]])       # y vers le bas : sens horaire à l'écran

    def place(self, page_mm, margin_mm: float, room_mm: float = 0.0, area=None):
        pts = np.vstack(self.source)
        lo, hi = pts.min(axis=0), pts.max(axis=0)
        self.center = (lo + hi) / 2
        self.source_size = np.maximum(hi - lo, 1e-9)
        pw, ph = page_mm
        if self.placement == "original":
            self.sx = self.sy = 1.0
        elif self.placement == "fit":
            q = (pts - self.center) @ self._rot().T
            ext = np.maximum(q.max(axis=0) - q.min(axis=0), 1e-9)
            ux0, uy0, ux1, uy1 = _usable(page_mm, margin_mm + room_mm, area)
            s = min(max(ux1 - ux0, 1.0) / ext[0], max(uy1 - uy0, 1.0) / ext[1])
            self.sx = self.sy = max(s, 1e-6)
        self.matrix = self._rot() @ np.diag([self.sx, self.sy])
        q = (pts - self.center) @ self.matrix.T
        ux0, uy0, ux1, uy1 = _usable(page_mm, margin_mm + room_mm, area)
        self.offset = (np.array([ux0 + ux1, uy0 + uy1]) / 2 + [self.tx, self.ty]
                       - (q.min(axis=0) + q.max(axis=0)) / 2)

    def apply(self, p) -> np.ndarray:
        return (np.asarray(p, float) - self.center) @ self.matrix.T + self.offset

    def inverse(self, q) -> np.ndarray:
        return (np.asarray(q, float) - self.offset) @ np.linalg.inv(self.matrix).T + self.center

    @property
    def scale(self) -> float:
        return math.sqrt(abs(self.sx * self.sy))

    @property
    def dims_mm(self) -> tuple[float, float]:
        return (float(self.source_size[0] * abs(self.sx)), float(self.source_size[1] * abs(self.sy)))

    def corners(self) -> np.ndarray:
        (x0, y0), (x1, y1) = self.center - self.source_size / 2, self.center + self.source_size / 2
        return self.apply(np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]]))

    @property
    def page_center(self) -> tuple[float, float]:
        pts = np.vstack([self.apply(p) for p in self.source])
        return tuple(((pts.min(axis=0) + pts.max(axis=0)) / 2).tolist())


def _affine(g, obj: SvgObject):
    """Géométrie shapely locale -> feuille."""
    from shapely import affinity
    m = obj.matrix
    c = obj.center
    t = obj.offset - m @ c
    return affinity.affine_transform(g, [m[0, 0], m[0, 1], m[1, 0], m[1, 1], t[0], t[1]])


class SvgHatcher:
    """Document de l'Édition SVG : un ou plusieurs SVG sur une même feuille.

    Les propriétés de placement (rotation, sx, dims_mm, to_page…) concernent
    l'objet **actif** (le dernier ouvert ou celui choisi à la souris)."""

    def __init__(self, path, page_mm: tuple[float, float], margin_mm: float = 10.0,
                 placement: str = "fit", pen_mm: float = 0.3, gap_mm: float = 0.0,
                 rotation: float = 0.0, scale=(1.0, 1.0), source: Drawing | None = None,
                 keep_position: bool = False, area=None):
        self.objects: list[SvgObject] = []
        self.active = 0                                      # oid de l'objet actif
        self._next_oid = 1
        self._next_id = 1
        self.fills: list[Fill] = []
        self.selection: list[tuple] = []                    # (oid, x, y) locaux
        self.shadows: list[Shadow] = []
        self.drips: list[Drip] = []                         # gouttes d'eau sur les contours
        self.poly_selection: list[int] = []                 # polygones choisis (union / ombre)
        self.guides: list[tuple] = []                       # guides en attente (oid, points)
        self.history: list[tuple] = []                      # pour « Annuler »
        self._last_tag = None
        self._poly_cache: dict[int, object] = {}
        self._page_poly: dict[int, object] = {}
        self.shadow_lines: Drawing = []                     # mm sur la feuille
        self.shadow_regions: list = []                      # (surface, hachures) des ombres
        self.shadow_hatch_lines: Drawing = []
        self.border: BorderParams | None = None
        self.border_lines: Drawing = []                     # mm sur la feuille
        self.page_mm, self.margin_mm = tuple(page_mm), float(margin_mm)
        self.area = area                     # surface de travail du traceur (feuille)
        self.pen_mm, self.gap_mm = float(pen_mm), float(gap_mm)
        obj = self._load(path, placement, source)
        obj.rotation = float(rotation) % 360.0
        obj.sx, obj.sy = float(scale[0]), float(scale[1])
        if keep_position:
            self._keep_position(obj)
        self.objects.append(obj)
        self.active = obj.oid
        self.configure(page_mm, margin_mm, None, pen_mm, gap_mm)

    # ------------------------------------------------------------ objets
    def _load(self, path, placement: str, source: Drawing | None = None) -> SvgObject:
        """Nouvel objet : les tracés du fichier `path`, ou `source` (mm sur la
        feuille) s'ils sont donnés (vectorisation, création… déjà calculées)."""
        path = Path(path)
        if source is None:
            from .gcode import svg_to_drawing_mm
            source, _page = svg_to_drawing_mm(path)
        source = [np.asarray(p, float) for p in source if len(p) > 1]
        if not source:
            raise ValueError(f"Aucun tracé dans {path.name}.")
        ids = list(range(self._next_id, self._next_id + len(source)))
        self._next_id += len(source)
        obj = SvgObject(self._next_oid, path, source, ids, placement)
        self._next_oid += 1
        return obj

    def _keep_position(self, obj: SvgObject):
        """Taille d'origine, sans rotation, à l'endroit exact où sont ses tracés
        sur la feuille (pour une vectorisation ou une création déjà placée)."""
        pts = np.vstack(obj.source)
        centre = (pts.min(axis=0) + pts.max(axis=0)) / 2
        obj.placement, obj.rotation, obj.sx, obj.sy = "custom", 0.0, 1.0, 1.0
        obj.tx, obj.ty = (centre - np.array(self.page_mm) / 2).tolist()

    def add_file(self, path, placement: str = "fit", source: Drawing | None = None,
                 keep_position: bool = False) -> SvgObject:
        """Ajoute un SVG au document (il devient l'objet actif). Avec `source`,
        les tracés sont pris tels quels (mm) ; `keep_position` les laisse où ils
        sont sur la feuille."""
        obj = self._load(path, placement, source)
        if keep_position:
            self._keep_position(obj)
        self.push_history()
        self.objects.append(obj)
        self.active = obj.oid
        self.refresh()
        return obj

    def remove_object(self, oid: int | None = None) -> bool:
        """Retire un objet (par défaut l'actif) ; il en reste toujours un."""
        oid = self.active if oid is None else oid
        if len(self.objects) < 2 or self.obj_by_oid(oid) is None:
            return False
        self.push_history()
        gone = set(self.obj_by_oid(oid).ids) | set(self._net_ids(self.obj_by_oid(oid)))
        self.objects = [o for o in self.objects if o.oid != oid]
        self.poly_selection = [i for i in self.poly_selection if i not in gone]
        self._drop_shadows(gone)
        self.drips = [d for d in self.drips if d.owner not in gone]
        self.selection = [p for p in self.selection if p[0] != oid]
        for f in self.fills:
            f.seeds = [p for p in f.seeds if p[0] != oid]
            if f.guides:
                f.guides = [g for g in f.guides if g[0] != oid] or f.guides
        self.fills = [f for f in self.fills if f.seeds]
        self.guides = [g for g in self.guides if g[0] != oid]
        self.active = self.objects[-1].oid
        self._poly_cache.clear()
        self.refresh()
        return True

    def obj_by_oid(self, oid) -> SvgObject | None:
        for o in self.objects:
            if o.oid == oid:
                return o
        return None

    @property
    def obj(self) -> SvgObject:
        """Objet actif."""
        return self.obj_by_oid(self.active) or self.objects[0]

    def set_active(self, oid: int) -> bool:
        if self.obj_by_oid(oid) is None:
            return False
        self.active = oid
        return True

    def object_at(self, x_mm: float, y_mm: float, near_mm: float = 3.0) -> int:
        """Objet sous le point : le plus petit dont le cadre contient le point,
        sinon le plus proche à moins de `near_mm`. 0 s'il n'y en a pas."""
        from shapely.geometry import Point, Polygon
        q = Point(x_mm, y_mm)
        best, best_key = 0, (2, math.inf)
        for o in self.objects:
            box = Polygon(o.corners())
            d = box.distance(q)
            key = (0, box.area) if d == 0 else (1, d)
            if d <= near_mm and key < best_key:
                best, best_key = o.oid, key
        return best

    def _obj_of_id(self, pid: int) -> SvgObject | None:
        if pid < 0:                                          # face d'un réseau de traits
            return self.obj_by_oid((-pid - 1) // NET_BASE)
        for o in self.objects:
            if pid in o.ids:
                return o
        return None

    # ---- vues d'ensemble (compatibilité : un seul SVG)
    @property
    def path(self) -> Path:
        return self.objects[0].path

    @property
    def stem(self) -> str:
        """Nom du document : « dessin », ou « dessin+autre » pour plusieurs SVG."""
        names = list(dict.fromkeys(o.path.stem for o in self.objects))
        if len(names) <= 3:
            return "+".join(names)
        return "+".join(names[:2]) + f"+{len(names) - 2}autres"

    @property
    def source(self) -> Drawing:
        return [p for o in self.objects for p in o.source]

    @property
    def ids(self) -> list[int]:
        return [i for o in self.objects for i in o.ids]

    # ------------------------------------------------------------ placement
    def configure(self, page_mm, margin_mm=10.0, placement=None, pen_mm=0.3, gap_mm=0.0,
                  rotation=None, scale=None):
        """Place le document sur la feuille. `placement`, `rotation` et `scale`
        (s'ils sont donnés) s'appliquent à l'objet actif :
          * placement "fit"      : échelle uniforme, l'objet tourné tient
                                   dans la feuille (marges comprises) ;
          * placement "original" : taille d'origine (échelle 1) ;
          * placement "custom"   : échelles `scale` = (sx, sy) imposées.
        Rotation en degrés, sens horaire à l'écran."""
        self.page_mm = tuple(page_mm)
        self.margin_mm = float(margin_mm)
        self.pen_mm, self.gap_mm = float(pen_mm), float(gap_mm)
        o = self.obj
        if placement is not None:
            if placement not in PLACEMENTS:
                raise ValueError(f"Placement inconnu : {placement}")
            o.placement = placement
        if rotation is not None:
            o.rotation = float(rotation) % 360.0
        if scale is not None:
            o.sx, o.sy = (float(scale[0]), float(scale[1]))
        self._place()
        self._build_regions()
        # les remplissages sont recalculés sur la nouvelle carte
        for f in self.fills:
            f.lines = self._fill_lines(f)
        self.shadow_hatch_lines = self._shadow_hatches()

    def refresh(self):
        """Recalcule placement, surfaces et remplissages après une modification."""
        self.configure(self.page_mm, self.margin_mm, None, self.pen_mm, self.gap_mm)

    def set_transform(self, oid=None, rotation=None, scale=None, placement=None,
                      translate=None, position=None):
        """Change la transformation d'un objet (par défaut l'actif).
        `translate` : déplacement relatif (mm) ; `position` : centre voulu sur
        la feuille (mm)."""
        o = self.obj_by_oid(self.active if oid is None else oid)
        if o is None:
            raise ValueError("Objet inconnu.")
        if placement is not None:
            if placement not in PLACEMENTS:
                raise ValueError(f"Placement inconnu : {placement}")
            o.placement = placement
        if rotation is not None:
            o.rotation = float(rotation) % 360.0
        if scale is not None:
            o.sx, o.sy = float(scale[0]), float(scale[1])
            o.placement = "custom"
        if translate is not None:
            o.tx += float(translate[0])
            o.ty += float(translate[1])
        if position is not None:
            o.place(self.page_mm, self.margin_mm, self._room(), self.area)
            cx, cy = o.page_center
            o.tx += float(position[0]) - cx
            o.ty += float(position[1]) - cy
        self.refresh()

    def _room(self) -> float:
        return self.border.distance if self.border else 0.0

    def _place(self):
        for o in self.objects:
            o.place(self.page_mm, self.margin_mm, self._room(), self.area)
        self._page_poly.clear()
        body = [o.apply(p) for o in self.objects for p in o.source]
        body, self.drip_lines = self._apply_drips(body)
        self.shadow_lines = self._shadow_lines()
        self.drawing: Drawing = body + self.drip_lines + self.shadow_lines
        self.border_lines = self._border_lines(self.drawing)
        self.drawing += self.border_lines

    # ---- objet actif
    @property
    def rotation(self) -> float:
        return self.obj.rotation

    @property
    def sx(self) -> float:
        return self.obj.sx

    @property
    def sy(self) -> float:
        return self.obj.sy

    @property
    def placement(self) -> str:
        return self.obj.placement

    @property
    def center(self) -> np.ndarray:
        return self.obj.center

    @property
    def source_size(self) -> np.ndarray:
        return self.obj.source_size

    @property
    def matrix(self) -> np.ndarray:
        return self.obj.matrix

    @property
    def scale(self) -> float:
        return self.obj.scale

    @property
    def dims_mm(self) -> tuple[float, float]:
        """Largeur × hauteur de l'objet actif avant rotation (mm)."""
        return self.obj.dims_mm

    def corners(self) -> np.ndarray:
        """Coins du cadre de l'objet actif (avant rotation), sur la feuille."""
        return self.obj.corners()

    @property
    def page_center(self) -> tuple[float, float]:
        """Centre de l'objet actif sur la feuille (mm)."""
        return self.obj.page_center

    def to_page(self, p) -> tuple[float, float]:
        """Point de l'objet actif -> feuille."""
        return tuple(self.obj.apply(p).tolist())

    def to_source_array(self, q) -> np.ndarray:
        return self.obj.inverse(q)

    def to_source(self, p) -> tuple[float, float]:
        return tuple(self.obj.inverse(p).tolist())

    def preview(self, rotation: float | None = None, scale=None, translate=None):
        """Tracés (traits + hachures) et coins du cadre de l'objet actif pour une
        autre rotation / échelle / position, sans recalculer les surfaces :
        aperçu rapide pendant un glissé de souris. Rien n'est modifié."""
        o = self.obj
        saved_obj = o.copy()
        saved = (self.drawing, self.shadow_lines, self.border_lines, dict(self._page_poly),
                 self.shadow_regions)
        before = o.copy()
        try:
            if rotation is not None:
                o.rotation = float(rotation) % 360.0
            if scale is not None:
                o.sx, o.sy = float(scale[0]), float(scale[1])
                o.placement = "custom"
            if translate is not None:
                o.tx += float(translate[0])
                o.ty += float(translate[1])
            self._place()
            hatches = []
            for f in self.fills:
                mine = any(sd[0] == o.oid for sd in f.seeds)
                for l in f.lines:
                    hatches.append(o.apply(before.inverse(l)) if mine else l)
            return [*self.drawing, *hatches, *self.shadow_hatch_lines], o.corners()
        finally:
            idx = self.objects.index(o)
            self.objects[idx] = saved_obj
            (self.drawing, self.shadow_lines, self.border_lines, self._page_poly,
             self.shadow_regions) = saved

    @property
    def size_mm(self) -> tuple[float, float]:
        pts = np.vstack(self.drawing)
        return tuple((pts.max(axis=0) - pts.min(axis=0)).tolist())

    # ------------------------------------------------------------ surfaces
    def _build_regions(self):
        self.res = boolean.resolution(self.page_mm)
        strokes = boolean.rasterize(self.drawing, self.page_mm, self.res, self.pen_mm)
        if self.gap_mm > 0:
            k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * max(1, round(
                self.gap_mm / 2 / self.res)) + 1,) * 2)
            strokes = cv2.dilate(strokes, k)
        self.strokes = strokes
        free = (strokes == 0).astype(np.uint8)
        self.n_regions, self.labels = cv2.connectedComponents(free, connectivity=4)
        border = np.unique(np.r_[self.labels[0], self.labels[-1],
                                 self.labels[:, 0], self.labels[:, -1]])
        self.outside = set(int(v) for v in border if v != 0)

    def region_at(self, x_mm: float, y_mm: float) -> int:
        """Numéro de la surface sous le point (0 = sur un trait, hors feuille)."""
        h, w = self.labels.shape
        ix, iy = int(round(x_mm / self.res)), int(round(y_mm / self.res))
        if not (0 <= ix < w and 0 <= iy < h):
            return 0
        lab = int(self.labels[iy, ix])
        if lab:
            return lab
        # clic sur un trait : surface la plus proche (quelques dixièmes de mm)
        r = max(2, int(round(self.pen_mm / self.res)) + 2)
        win = self.labels[max(0, iy - r):iy + r + 1, max(0, ix - r):ix + r + 1]
        vals, counts = np.unique(win[win > 0], return_counts=True)
        return int(vals[np.argmax(counts)]) if len(vals) else 0

    def regions_mask(self, labels) -> np.ndarray:
        labels = [l for l in set(labels) if l > 0]
        return np.isin(self.labels, labels) if labels else np.zeros_like(self.labels, bool)

    # ---- points mémorisés : (objet, x, y) dans les coordonnées de l'objet
    def _seed(self, x_mm: float, y_mm: float) -> tuple:
        oid = self.object_at(x_mm, y_mm, near_mm=0.0) or self.active
        o = self.obj_by_oid(oid)
        lx, ly = o.inverse((x_mm, y_mm))
        return (o.oid, float(lx), float(ly))

    def seed_page(self, seed) -> tuple[float, float] | None:
        if len(seed) == 2:                                  # ancien format : 1er objet
            seed = (self.objects[0].oid, *seed)
        o = self.obj_by_oid(seed[0])
        if o is None:
            return None
        return tuple(o.apply((seed[1], seed[2])).tolist())

    def _region_src(self, seed) -> int:
        q = self.seed_page(seed)
        return self.region_at(*q) if q is not None else 0

    # ------------------------------------------------------------ sélection
    def toggle(self, x_mm: float, y_mm: float) -> int:
        """Ajoute / retire la surface sous le point de la sélection."""
        lab = self.region_at(x_mm, y_mm)
        if not lab:
            return 0
        kept = [p for p in self.selection if self._region_src(p) != lab]
        if len(kept) == len(self.selection):
            kept.append(self._seed(x_mm, y_mm))
        self.selection = kept
        return lab

    def selected_labels(self) -> set[int]:
        return {self._region_src(p) for p in self.selection} - {0}

    def clear_selection(self):
        self.selection = []

    # ------------------------------------------------------------ annuler
    def _snapshot(self):
        return ([o.copy() for o in self.objects], self.active, self._next_id,
                [sh.copy() for sh in self.shadows],
                [f.copy() for f in self.fills],
                list(self.selection), list(self.poly_selection),
                replace(self.border) if self.border else None, list(self.guides),
                [d.copy() for d in self.drips])

    def push_history(self, tag=None):
        """Mémorise l'état avant une modification. Des modifications successives
        de même `tag` (réglage au curseur) comptent pour une seule."""
        if tag is not None and tag == self._last_tag:
            return
        self._last_tag = tag
        self.history.append(self._snapshot())
        del self.history[:-40]

    @property
    def can_undo(self) -> bool:
        return bool(self.history)

    def undo(self) -> bool:
        if not self.history:
            return False
        (self.objects, self.active, self._next_id, self.shadows, self.fills, self.selection,
         self.poly_selection, self.border, self.guides, self.drips) = self.history.pop()
        self._last_tag = None
        self._poly_cache.clear()
        self.refresh()
        return True

    # ------------------------------------------------------------ formes (union, ombre)
    def is_closed(self, p: np.ndarray, obj: SvgObject | None = None) -> bool:
        tol = 0.3 / max((obj or self.obj).scale, 1e-9)       # 0,3 mm sur la feuille
        return len(p) >= 4 and float(np.hypot(*(p[0] - p[-1]))) <= tol

    def polygon(self, pid: int):
        """Surface shapely (coord. de son objet) du tracé fermé `pid`, ou None."""
        if pid in self._poly_cache:
            return self._poly_cache[pid]
        from shapely.geometry import Polygon
        poly = None
        o = self._obj_of_id(pid)
        if pid < 0:
            if o is None:
                return None
            faces = self._net_faces(o)
            k = (-pid - 1) % NET_BASE
            return faces[k] if k < len(faces) else None
        if o is not None:
            p = o.source[o.ids.index(pid)]
            if self.is_closed(p, o):
                g = _polygonal(Polygon(p))
                poly = g if not g.is_empty and g.area > 0 else None
        self._poly_cache[pid] = poly
        return poly

    def ring_polygon(self, pid: int):
        """Tout l'intérieur du contour fermé `pid` sur la feuille (mm), ou None."""
        key = ("ring", pid)
        if key not in self._page_poly:
            g = self.polygon(pid)
            self._page_poly[key] = None if g is None else _affine(g, self._obj_of_id(pid))
        return self._page_poly[key]

    def _nesting(self) -> tuple[dict, dict]:
        """Imbrication des contours fermés (feuille) : parent direct et enfants
        directs de chacun. Un contour contenu dans un autre en est un trou ; un
        contour dans ce trou est de nouveau une forme pleine (règle pair-impair
        des SVG)."""
        if "nesting" in self._page_poly:
            return self._page_poly["nesting"]
        from shapely import STRtree
        pids = self.polygon_ids()
        rings = [self.ring_polygon(p) for p in pids]
        parent: dict[int, int] = {}
        children: dict[int, list[int]] = {p: [] for p in pids}
        if rings:
            areas = [g.area for g in rings]
            tree = STRtree(rings)
            for i, g in enumerate(rings):
                best = None
                for j in tree.query(g, predicate="within"):
                    j = int(j)
                    if j == i or areas[j] < areas[i] or (areas[j] == areas[i] and j > i):
                        continue
                    if best is None or areas[j] < areas[best]:
                        best = j
                if best is not None:
                    parent[pids[i]] = pids[best]
                    children[pids[best]].append(pids[i])
        self._page_poly["nesting"] = (parent, children)
        return parent, children

    def depth(self, pid: int) -> int:
        """0 : forme pleine extérieure, 1 : trou, 2 : forme dans un trou…"""
        parent, _ = self._nesting()
        d = 0
        while pid in parent:
            pid, d = parent[pid], d + 1
        return d

    def holes(self, pid: int) -> list[int]:
        """Contours fermés directement à l'intérieur de `pid` (ses trous)."""
        return list(self._nesting()[1].get(pid, []))

    def page_polygon(self, pid: int):
        """Surface de la forme `pid` sur la feuille (mm) : l'intérieur de son
        contour, moins ses trous, avec ses gouttes d'eau (ajoutées à l'extérieur,
        creusées à l'intérieur) : elles font partie de la forme pour l'ombre, la
        sélection, l'union et les hachures. None si le tracé n'est pas fermé."""
        key = ("drip", pid)
        if key not in self._page_poly:
            g = self.base_polygon(pid)
            mine = [d for d in self.drips if d.owner == pid] if g is not None else []
            if mine:
                from shapely.ops import unary_union
                out = [sh for sh, d in ((self.drip_shape(d), d) for d in mine)
                       if sh is not None and not d.inside]
                ins = [sh for sh, d in ((self.drip_shape(d), d) for d in mine)
                       if sh is not None and d.inside]
                if out:
                    g = _polygonal(unary_union([g, *out]))
                if ins:
                    g = _polygonal(g.difference(unary_union(ins)))
            self._page_poly[key] = g
        return self._page_poly[key]

    def base_polygon(self, pid: int):
        """La forme `pid` sans ses gouttes (voir page_polygon)."""
        key = ("face", pid)
        if key not in self._page_poly:
            g = self.ring_polygon(pid)
            if g is not None:
                kids = [self.ring_polygon(k) for k in self.holes(pid)]
                if kids:
                    from shapely.ops import unary_union
                    g = _polygonal(g.difference(unary_union(kids)))
                    if g.is_empty:
                        g = self.ring_polygon(pid)
            self._page_poly[key] = g
        return self._page_poly[key]

    def polygon_ids(self) -> list[int]:
        out = [i for i in self.ids if self.polygon(i) is not None]
        for o in self.objects:
            out += self._net_ids(o)
        return out

    # ---- formes dessinées par des traits ouverts (dessin au trait, export STL…)
    def _net_faces(self, o: SvgObject) -> list:
        """Surfaces délimitées par les tracés ouverts de l'objet : un dessin fait
        de segments (lignes visibles d'un STL, croquis…) n'a aucun tracé fermé,
        mais ses traits se rejoignent et enferment des formes. Coordonnées de
        l'objet ; même ordre tant que les tracés ne changent pas."""
        key = ("net", o.oid)
        if key in self._poly_cache:
            return self._poly_cache[key]
        import shapely
        from shapely.geometry import LineString
        from shapely.ops import polygonize, unary_union
        sc = max(o.scale, 1e-9)
        lines = [LineString(p) for p in o.source if len(p) > 1 and not self.is_closed(p, o)]
        faces = []
        if lines and sum(len(p) for p in o.source) <= 400_000:
            grid = 0.01 / sc                                    # 0,01 mm sur la feuille
            net = unary_union(shapely.set_precision(shapely.GeometryCollection(lines), grid))
            faces = [shapely.normalize(f) for f in polygonize(net)
                     if f.is_valid and f.area * sc * sc >= 0.3]
            faces.sort(key=lambda f: (round(f.bounds[1] / grid), round(f.bounds[0] / grid),
                                      -f.area))
        self._poly_cache[key] = faces
        return faces

    def _net_ids(self, o: SvgObject | None) -> list[int]:
        if o is None:
            return []
        return [-(o.oid * NET_BASE + k + 1) for k in range(len(self._net_faces(o)))]

    def _net_pid_at(self, o: SvgObject, x_mm: float, y_mm: float) -> int:
        from shapely.geometry import Point
        q = Point(*o.inverse((x_mm, y_mm)))
        for pid, f in zip(self._net_ids(o), self._net_faces(o)):
            if f.contains(q):
                return pid
        return 0

    def polygon_at(self, x_mm: float, y_mm: float) -> int:
        """Polygone (tracé fermé) sous le point : le plus petit qui le contient,
        ou celui dont le contour est tout près. 0 s'il n'y en a pas."""
        from shapely.geometry import Point
        q = Point(x_mm, y_mm)
        near = self.pen_mm / 2 + 0.6
        best, best_area = 0, math.inf
        for pid in self.polygon_ids():
            g = self.page_polygon(pid)
            x0, y0, x1, y1 = g.bounds                    # tri rapide (milliers de formes)
            if not (x0 - near <= x_mm <= x1 + near and y0 - near <= y_mm <= y1 + near):
                continue
            if g.contains(q) or g.boundary.distance(q) <= near:
                if g.area < best_area:
                    best, best_area = pid, g.area
        return best

    def toggle_polygon(self, x_mm: float, y_mm: float) -> int:
        pid = self.polygon_at(x_mm, y_mm)
        if pid:
            if pid in self.poly_selection:
                self.poly_selection.remove(pid)
            else:
                self.poly_selection.append(pid)
        return pid

    def clear_poly_selection(self):
        self.poly_selection = []

    def select_all_polygons(self):
        """Choisit toutes les formes pleines (pas les trous)."""
        self.poly_selection = [p for p in self.polygon_ids() if self.depth(p) % 2 == 0]

    def selected_polygons(self) -> list[int]:
        return [i for i in self.poly_selection if self.polygon(i) is not None]

    def polygons_mask(self, pids) -> np.ndarray:
        """Carte (comme `labels`) des polygones donnés, pour l'aperçu."""
        mask = np.zeros(self.labels.shape, np.uint8)
        for pid in pids:
            g = self.page_polygon(pid)
            if g is None:
                continue
            for part in getattr(g, "geoms", [g]):
                rings = [part.exterior, *part.interiors]
                pts = [np.round(np.asarray(r.coords) / self.res).astype(np.int32)
                       for r in rings]
                cv2.fillPoly(mask, pts, 1)          # règle pair-impair : les trous restent vides
        return mask.astype(bool)

    def union_selection(self) -> int:
        """Unit les polygones sélectionnés (même s'ils viennent de SVG
        différents) : les contours qui se croisent à l'intérieur disparaissent.
        Le résultat rejoint l'objet de la première forme choisie. Renvoie le
        nombre de contours obtenus."""
        from shapely.ops import unary_union
        pids = self.selected_polygons()
        if not pids:
            return 0
        if all(p < 0 for p in pids):
            return self._union_net(pids)
        self.push_history()
        target = self._obj_of_id(next((p for p in pids if p > 0), pids[0]))
        u = _polygonal(unary_union([self.page_polygon(i) for i in pids]))
        rings, outer = [], []
        for part in getattr(u, "geoms", [u]):
            outer.append(len(rings))
            rings.append(np.asarray(part.exterior.coords, float))
            rings += [np.asarray(r.coords, float) for r in part.interiors]
        rings = [target.inverse(r) for r in rings]           # feuille -> objet cible
        new_ids = list(range(self._next_id, self._next_id + len(rings)))
        self._next_id += len(rings)
        # les trous des formes choisies sont refaits par l'union (ou bouchés)
        gone = set(pids) | {k for i in pids for k in self.holes(i)}
        self.drips = [d for d in self.drips if d.owner not in gone]
        at = min((target.ids.index(i) for i in pids if i in target.ids),
                 default=len(target.ids))
        self._cut_net_lines(pids, u)
        for o in self.objects:
            keep = [(i, p) for i, p in zip(o.ids, o.source) if i not in gone]
            if o is target:
                before = [kp for kp in keep if o.ids.index(kp[0]) < at]
                after = keep[len(before):]
                keep = before + list(zip(new_ids, rings)) + after
            o.ids = [i for i, _ in keep]
            o.source = [p for _, p in keep]
        # un objet vidé par l'union disparaît
        self.objects = [o for o in self.objects if o.source]
        if self.obj_by_oid(self.active) is None:
            self.active = target.oid
        # les ombres des formes unies passent à la forme obtenue
        moved = [sh for sh in self.shadows if set(sh.owners) & gone]
        self.shadows = [sh for sh in self.shadows if sh not in moved]
        new_outer = [new_ids[k] for k in outer]
        if moved:
            owners = new_outer + [o for sh in moved for o in sh.owners if o not in gone]
            self.shadows.append(Shadow(list(dict.fromkeys(owners)), replace(moved[0].params),
                                       next((replace(m.hatch) for m in moved if m.hatch),
                                            None)))
        self.poly_selection = new_outer
        self._poly_cache.clear()
        self.refresh()
        return len(rings)

    def _cut_net_lines(self, pids, u):
        """Efface les traits ouverts qui passent à l'intérieur de `u` (feuille),
        dans les objets dont des faces de réseau sont unies."""
        from shapely.geometry import LineString
        objs = {self._obj_of_id(p).oid for p in pids if p < 0 and self._obj_of_id(p)}
        if not objs:
            return
        inner = u.buffer(-0.02)
        # les autres faces de réseau de ces objets vont changer de numéro : on
        # retient un point de chacune (ombres) pour les retrouver ensuite
        def affected(o):
            return o < 0 and o not in pids and (-o - 1) // NET_BASE in objs
        pts = {o: self.page_polygon(o).representative_point()
               for sh in self.shadows for o in sh.owners
               if affected(o) and self.page_polygon(o) is not None}
        for o in self.objects:
            if o.oid not in objs:
                continue
            ids, src = [], []
            for i, p in zip(o.ids, o.source):
                if self.is_closed(p, o):
                    ids.append(i)
                    src.append(p)
                    continue
                rest = LineString(o.apply(p)).difference(inner)
                for k, piece in enumerate(_lines(rest)):
                    if np.hypot(*(piece[-1] - piece[0])) < 1e-6 and len(piece) < 3:
                        continue
                    ids.append(i if k == 0 else self._next_id)
                    if k:
                        self._next_id += 1
                    src.append(o.inverse(piece))
            o.ids, o.source = ids, src
        self._poly_cache.clear()
        self._page_poly.clear()
        for sh in self.shadows:
            sh.owners = list(dict.fromkeys(
                (self.polygon_at(pts[o].x, pts[o].y) if o in pts else o)
                for o in sh.owners if not affected(o) or o in pts))
            sh.owners = [o for o in sh.owners if o]
        self.shadows = [sh for sh in self.shadows if sh.owners]

    def _union_net(self, pids) -> int:
        """Union de faces d'un dessin au trait : les traits entre elles sont
        effacés, la forme obtenue apparaît d'elle-même."""
        from shapely.ops import unary_union
        self.push_history()
        u = _polygonal(unary_union([self.page_polygon(i) for i in pids]))
        for sh in self.shadows:                 # l'ombre des faces unies ira à la forme
            if set(sh.owners) & set(pids):
                sh.owners = [o for o in sh.owners if o not in pids] + [pids[0]]
        self.drips = [d for d in self.drips if d.owner not in pids]
        self._cut_net_lines(pids, u)
        moved = [sh for sh in self.shadows if pids[0] in sh.owners]
        self.refresh()
        new = []
        for part in getattr(u, "geoms", [u]):
            q = part.representative_point()
            pid = self.polygon_at(q.x, q.y)
            if pid and pid not in new:
                new.append(pid)
        others = [o for sh in moved for o in sh.owners if o != pids[0]]
        self.shadows = [sh for sh in self.shadows if sh not in moved]
        if moved:
            self.shadows.append(Shadow(list(dict.fromkeys(new + others)),
                                       replace(moved[0].params),
                                       next((replace(m.hatch) for m in moved if m.hatch),
                                            None)))
        self.poly_selection = new
        self.refresh()
        return len(new)

    def polygon_seeds(self, pids=None) -> list[tuple]:
        """Un point (graine de surface) à l'intérieur de chaque forme choisie,
        pour la remplir de hachures comme une surface cliquée."""
        out = []
        for pid in (self.selected_polygons() if pids is None else pids):
            g = self.page_polygon(pid)
            if g is None or g.is_empty:
                continue
            for part in getattr(g, "geoms", [g]):
                # point le plus loin des bords (pas sur un trait épais)
                import shapely
                q = shapely.maximum_inscribed_circle(part, 0.05).coords[0] \
                    if hasattr(shapely, "maximum_inscribed_circle") \
                    else part.representative_point().coords[0]
                out.append(self._seed(*q))
        return out

    def shadow_selection(self, params: ShadowParams, tag=None) -> int:
        """Ombre portée des polygones sélectionnés (remplace leur ombre)."""
        pids = self.selected_polygons()
        if not pids:
            return 0
        self.push_history(tag)
        hatch = next((sh.hatch for sh in self.shadows
                      if sh.hatch and set(sh.owners) & set(pids)), None)
        self._drop_shadows(pids)
        self.shadows.append(Shadow(list(pids), replace(params),
                                   replace(hatch) if hatch else None))
        self.refresh()
        return len(pids)

    def hatch_shadow_selection(self, params: HatchParams | None) -> int:
        """Hachure (ou vide, avec None) les ombres des formes sélectionnées.
        Renvoie le nombre d'ombres changées."""
        pids = set(self.selected_polygons())
        mine = [sh for sh in self.shadows if set(sh.owners) & pids]
        if not mine or (params is None and not any(sh.hatch for sh in mine)):
            return 0
        self.push_history()
        for sh in mine:
            sh.hatch = replace(params) if params is not None else None
        self.refresh()
        return len(mine)

    def remove_shadow_selection(self) -> int:
        pids = self.selected_polygons()
        if not any(set(sh.owners) & set(pids) for sh in self.shadows):
            return 0
        self.push_history()
        self._drop_shadows(pids)
        self.refresh()
        return len(pids)

    def _drop_shadows(self, pids):
        out = []
        for sh in self.shadows:
            rest = [o for o in sh.owners if o not in pids]
            if rest:
                out.append(Shadow(rest, sh.params, sh.hatch))
        self.shadows = out

    def shadowed(self, pids=None) -> set[int]:
        """Polygones (parmi `pids`) qui ont une ombre."""
        have = {o for sh in self.shadows for o in sh.owners}
        return have if pids is None else have & set(pids)

    def shadow_of(self, pid: int) -> ShadowParams | None:
        for sh in self.shadows:
            if pid in sh.owners:
                return sh.params
        return None

    # ---- gouttes d'eau
    def _ring(self, pid):
        """Contour extérieur (feuille, mm) de la forme `pid` (sans ses gouttes)."""
        g = self.base_polygon(pid)
        if g is None or g.is_empty:
            return None, None
        if g.geom_type != "Polygon":
            g = max(getattr(g, "geoms", [g]), key=lambda q: q.area)
        return g.exterior, g

    def drip_anchor(self, d: Drip):
        ring, _g = self._ring(d.owner)
        if ring is None:
            return None
        q = ring.interpolate(d.t % 1.0, normalized=True)
        return np.array([q.x, q.y])

    def _room_below(self, g, px, py, inside: bool) -> float:
        """Place libre sous le point (px, py) : jusqu'au bord de la forme pour
        une goutte intérieure, jusqu'à la forme suivante pour une extérieure."""
        from shapely.geometry import LineString
        ray = LineString([(px, py + 0.05), (px, py + 1e4)])
        inter = ray.intersection(g.boundary)
        ys = [p.y for p in getattr(inter, "geoms", [inter])
              if not p.is_empty and p.geom_type == "Point"]
        ys = [y - py for y in ys if y - py > 0.05]
        return min(ys) if ys else float("inf")

    def drip_shape(self, d: Drip):
        """La goutte (polygone sur la feuille, tout en courbes) : elle part du
        contour en s'évasant (raccord arrondi), descend verticalement — la
        gravité — en s'affinant un peu, et finit par une goutte ronde."""
        from shapely.geometry import Polygon
        ring, g = self._ring(d.owner)
        if ring is None:
            return None
        q = ring.interpolate(d.t % 1.0, normalized=True)
        px, py = q.x, q.y
        r = max(d.width / 2, 0.3)
        length = max(d.length, 2.6 * r)
        room = self._room_below(g, px, py, d.inside)
        if room < float("inf"):
            length = min(length, 0.85 * room)
            if length < 2.6 * r:
                r = length / 2.8
                if r < 0.25:
                    return None
        stem = r * 0.42                                  # demi-largeur de la coulure
        over = r                                         # entre dans le contour
        cy = length - r                                  # centre de la goutte ronde
        # profil de la coulure : échantillons resserrés en bas (fond bien rond)
        u = np.linspace(0, 1, 140)
        s_ = -over + (length + over) * (1 - (1 - u) ** 1.6)
        bulb = np.sqrt(np.clip(r * r - (s_ - cy) ** 2, 0, None))
        v = np.clip(s_ / max(cy, 1e-6), 0, 1)
        stem_h = stem * (1.0 - 0.28 * np.sin(np.pi * v))          # taille de guêpe
        stem_h *= np.where(s_ > cy, np.sqrt(np.clip(1 - ((s_ - cy) / r) ** 2, 0, 1)), 1.0)
        k = 6.0
        h = (stem_h ** k + bulb ** k) ** (1 / k)                  # union arrondie
        h[-1] = 0.0
        left = np.c_[px - h, py + s_]
        right = np.c_[px + h, py + s_][::-1]
        core = Polygon(np.vstack([left, right[1:]])).buffer(0)
        # raccord arrondi avec le contour, quelle que soit sa pente : fermeture
        # (extérieur) ou ouverture (intérieur) de la forme autour du départ
        from shapely.geometry import Point
        fil = r * 0.75
        near = Point(px, py).buffer(2.2 * r + 2 * fil, 32)
        loc = g.intersection(Point(px, py).buffer(4 * r + 4 * fil, 32))
        if d.inside:
            rest = loc.difference(core)
            opened = rest.buffer(-fil, 16).buffer(fil, 16)
            extra = rest.difference(opened).intersection(near)
        else:
            merged = loc.union(core)
            closed = merged.buffer(fil, 16).buffer(-fil, 16)
            extra = closed.difference(loc).intersection(near)
        # seuls les raccords collés à la coulure (pas les coins de la forme voisins)
        touch = core.buffer(0.02)
        extra = [q for q in getattr(extra, "geoms", [extra])
                 if q.geom_type == "Polygon" and q.intersects(touch)]
        from shapely.ops import unary_union
        out = _polygonal(unary_union([core, *extra]))
        if out.geom_type != "Polygon":
            out = max(getattr(out, "geoms", [out]), key=lambda q: q.area)
        return out

    def _drip_ok(self, pid, t: float, inside: bool) -> bool:
        """Une goutte peut-elle partir de là ? (bord tourné vers le bas pour une
        goutte extérieure, vers le haut pour une intérieure)."""
        import shapely
        ring, g = self._ring(pid)
        if ring is None:
            return False
        L = max(ring.length, 1e-9)
        a = np.array(ring.interpolate((t - 0.3 / L) % 1.0, normalized=True).coords[0])
        b = np.array(ring.interpolate((t + 0.3 / L) % 1.0, normalized=True).coords[0])
        tan = b - a
        n = np.array([tan[1], -tan[0]]) / max(float(np.hypot(*tan)), 1e-12)
        m = (a + b) / 2
        if shapely.contains_xy(g, *(m + n * 0.05)):
            n = -n                                         # normale vers l'extérieur
        return n[1] < -0.55 if inside else n[1] > 0.55

    def valid_drip_ts(self, pid, inside: bool, n: int = 400, margin_mm: float = 0.0):
        """Positions (0-1) d'où une goutte peut couler, à `margin_mm` au moins
        d'un bord qui ne convient pas (pas d'évasement par-dessus un coin)."""
        ts = (np.arange(n) + 0.5) / n
        ok = np.array([self._drip_ok(pid, t, inside) for t in ts])
        ring, _g = self._ring(pid)
        if margin_mm > 0 and ring is not None and ok.any() and not ok.all():
            k = int(math.ceil(margin_mm / max(ring.length / n, 1e-9)))
            keep = ok.copy()
            for j in range(1, k + 1):
                keep &= np.roll(ok, j) & np.roll(ok, -j)
            ok = keep
        return ts[ok]

    def _apply_drips(self, body: Drawing):
        """Ajoute les gouttes : leurs contours, et retire du dessin le bout de
        contour qu'elles recouvrent (la goutte coule de la forme sans trait)."""
        if not self.drips:
            return body, []
        from shapely.geometry import LineString
        from shapely.ops import unary_union
        added: Drawing = []
        erase = []
        by_owner: dict[int, list] = {}
        for d in self.drips:
            by_owner.setdefault(d.owner, []).append(d)
        for owner, ds in by_owner.items():
            _ring, g = self._ring(owner)
            if g is None:
                continue
            shapes = [sh for sh in (self.drip_shape(d) for d in ds) if sh is not None]
            if not shapes:
                continue
            for inside in (False, True):
                part = [sh for sh, d in zip(shapes, ds) if d.inside == inside]
                if not part:
                    continue
                u = unary_union(part)
                lines = u.boundary.intersection(g) if inside else u.boundary.difference(g)
                added += [l for l in _lines(lines) if len(l) > 1]
                erase.append(u.buffer(-0.01))
        if not erase:
            return body, added
        er = unary_union(erase)
        x0, y0, x1, y1 = er.bounds
        out = []
        for p in body:
            p = np.asarray(p)
            if len(p) < 2 or p[:, 0].max() < x0 or p[:, 0].min() > x1 or \
                    p[:, 1].max() < y0 or p[:, 1].min() > y1:
                out.append(p)
                continue
            rest = LineString(p).difference(er)
            out += [l for l in _lines(rest) if len(l) > 1]
        return out, added

    def generate_drips(self, params: DripParams) -> int:
        """Gouttes au hasard sur les formes sélectionnées (remplace les leurs) :
        `count` par forme, à l'extérieur sous les bords tournés vers le bas, ou
        à l'intérieur sous les bords tournés vers le haut."""
        import shapely
        pids = self.selected_polygons()
        if not pids:
            return 0
        if params.count < 1:
            raise ValueError("Au moins une goutte.")
        rng = np.random.default_rng(int(params.seed))
        self.push_history()
        self.drips = [d for d in self.drips if d.owner not in pids]
        lo, hi = sorted((max(params.length_min, 0.5), max(params.length_max, 0.5)))
        n_made = 0
        for pid in pids:
            ring, g = self._ring(pid)
            if ring is None:
                continue
            cand_ts = self.valid_drip_ts(pid, params.inside, margin_mm=params.width * 1.6)
            if len(cand_ts) == 0:
                cand_ts = self.valid_drip_ts(pid, params.inside)
            if len(cand_ts) == 0:
                continue                                   # aucun bord qui convienne
            gap = max(params.width * 1.6, 1.0) / max(ring.length, 1e-9)
            chosen: list[float] = []
            for k in rng.permutation(len(cand_ts)):
                t = float(cand_ts[k])
                if all(min(abs(t - c), 1 - abs(t - c)) >= gap for c in chosen):
                    chosen.append(t)
                if len(chosen) >= params.count:
                    break
            # tailles toutes différentes : réparties sur la plage, puis mélangées
            m = len(chosen)
            sizes = (np.arange(m) + rng.uniform(0.15, 0.85, m)) / max(m, 1)
            widths = params.width * (0.55 + 0.9 * rng.permutation(sizes))
            lengths = lo + (hi - lo) * rng.permutation(
                (np.arange(m) + rng.uniform(0.15, 0.85, m)) / max(m, 1))
            for t, w, ln in zip(chosen, widths, lengths):
                self.drips.append(Drip(pid, t, float(max(ln, w * 1.3)), float(w),
                                       bool(params.inside)))
                n_made += 1
        self.refresh()
        return n_made

    def remove_drips_selection(self) -> int:
        pids = set(self.selected_polygons())
        mine = [d for d in self.drips if d.owner in pids]
        if not mine:
            return 0
        self.push_history()
        self.drips = [d for d in self.drips if d.owner not in pids]
        self.refresh()
        return len(mine)

    def drip_at(self, x: float, y: float, tol: float = 4.0) -> int | None:
        """Indice de la goutte sous la souris (ou la plus proche, à `tol` mm)."""
        from shapely.geometry import Point
        best, bd = None, tol
        q = Point(x, y)
        for i, d in enumerate(self.drips):
            sh = self.drip_shape(d)
            dist = 0.0 if sh is not None and sh.contains(q) else None
            a = self.drip_anchor(d)
            if a is not None:
                da = float(np.hypot(a[0] - x, a[1] - y))
                dist = da if dist is None else min(dist, da)
            if dist is not None and dist <= bd:
                best, bd = i, dist
        return best

    def drip_t_at(self, i: int, x: float, y: float) -> float:
        """Position (0-1) sur le contour de sa forme la plus proche de (x, y)."""
        from shapely.geometry import Point
        d = self.drips[i]
        ring, _g = self._ring(d.owner)
        if ring is None:
            return d.t
        t = float(ring.project(Point(x, y), normalized=True))
        if self._drip_ok(d.owner, t, d.inside):
            return t
        # bord qui ne convient pas (la goutte remonterait) : le plus proche qui va
        ok = self.valid_drip_ts(d.owner, d.inside)
        if len(ok) == 0:
            return d.t
        dist = np.minimum(np.abs(ok - t), 1 - np.abs(ok - t))
        return float(ok[np.argmin(dist)])

    def move_drip(self, i: int, t: float, history: bool = True):
        if history:
            self.push_history()
        self.drips[i].t = float(t) % 1.0
        self.refresh()

    def preview_lines(self) -> Drawing:
        """Le dessin sans recalculer les surfaces (aperçu pendant un glissé)."""
        body = [o.apply(p) for o in self.objects for p in o.source]
        body, drips = self._apply_drips(body)
        return body + drips + list(self.shadow_lines) + list(self.border_lines) + \
            [l for f in self.fills for l in f.lines] + list(self.shadow_hatch_lines)

    def _shadow_lines(self) -> Drawing:
        """Contours des ombres (mm sur la feuille). L'ombre est la forme décalée
        (distance en mm, direction fixe sur la feuille), privée de la partie
        cachée par la forme elle-même."""
        self.shadow_regions = []
        if not self.shadows:
            return []
        from shapely import affinity
        from shapely.ops import unary_union
        out: Drawing = []
        for sh in self.shadows:
            polys = [self.page_polygon(o) for o in sh.owners]
            polys = [g for g in polys if g is not None]
            if not polys or sh.params.distance <= 0:
                continue
            u = unary_union(polys)
            t = math.radians(sh.params.angle)
            v = sh.params.distance * np.array([math.cos(t), math.sin(t)])
            moved = affinity.translate(u, float(v[0]), float(v[1]))
            out += [l for l in _lines(moved.boundary.difference(u)) if len(l) > 1]
            if sh.hatch is not None:
                self.shadow_regions.append((_polygonal(moved.difference(u)), sh.hatch))
        return out

    def _shadow_hatches(self) -> Drawing:
        """Hachures des ombres : la surface entre la forme et le contour de son
        ombre, à `inset` mm des traits (comme les autres surfaces)."""
        out: Drawing = []
        free = (self.strokes == 0)
        for region, hp in self.shadow_regions:
            if region.is_empty:
                continue
            mask = np.zeros(self.labels.shape, np.uint8)
            for part in getattr(region, "geoms", [region]):
                rings = [part.exterior, *part.interiors]
                cv2.fillPoly(mask, [np.round(np.asarray(r.coords) / self.res).astype(np.int32)
                                    for r in rings], 1)
            mask &= free.astype(np.uint8)
            if hp.inset > 0:
                r = max(1, int(round(hp.inset / self.res)))
                mask = cv2.erode(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE,
                                                                 (2 * r + 1, 2 * r + 1)))
            for a in [hp.angle] + ([hp.angle + 90] if hp.cross else []):
                out += hatch_mask(mask, self.res, hp.spacing, a, hp.connect)
        return out

    # ------------------------------------------------------------ bordure
    def set_border(self, params: BorderParams | None, tag=None):
        """Ajoute / remplace (ou retire, avec None) la bordure autour du dessin."""
        if params is not None and params.shape not in BORDER_SHAPES:
            raise ValueError(f"Forme de bordure inconnue : {params.shape}")
        if params is None and self.border is None:
            return
        self.push_history(tag)
        self.border = replace(params) if params is not None else None
        self.refresh()

    def _border_lines(self, drawing: Drawing) -> Drawing:
        """Bordure (mm sur la feuille) autour de tous les traits du dessin, à
        `distance` mm d'axe à axe. Elle reste droite sur la feuille même si le
        dessin est tourné."""
        b = self.border
        if b is None:
            return []
        lines = [p for p in drawing if len(p) > 1]
        if not lines:
            return []
        d = max(float(b.distance), 0.0)
        if b.shape in ("rect", "round"):
            pts = np.vstack(lines)
            (x0, y0), (x1, y1) = pts.min(axis=0) - d, pts.max(axis=0) + d
            r = min(max(float(b.radius), 0.0), (x1 - x0) / 2, (y1 - y0) / 2) \
                if b.shape == "round" else 0.0
            if r <= 1e-6:
                return [np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]], float)]
            from shapely.geometry import box
            g = box(x0 + r, y0 + r, x1 - r, y1 - r).buffer(r, quad_segs=16)
            return [np.asarray(g.exterior.coords, float)]
        # contour : enveloppe des traits (et des formes fermées, pleines) décalée
        from shapely.geometry import LineString, Polygon
        from shapely.ops import unary_union
        geoms = [LineString(p) for p in lines]
        geoms += [Polygon(p) for p in lines
                  if len(p) >= 4 and np.hypot(*(p[0] - p[-1])) <= 0.3]
        u = unary_union([g if g.is_valid else g.buffer(0) for g in geoms])
        g = u.buffer(max(d, 0.05), quad_segs=12).simplify(0.02)
        return [np.asarray(part.exterior.coords, float) for part in getattr(g, "geoms", [g])
                if not part.is_empty]

    def border_outside(self) -> bool:
        """La bordure dépasse-t-elle de la feuille ?"""
        if not self.border_lines:
            return False
        pts = np.vstack(self.border_lines)
        pw, ph = self.page_mm
        return bool(pts.min() < -1e-6 or pts[:, 0].max() > pw + 1e-6
                    or pts[:, 1].max() > ph + 1e-6)

    def outside_page(self) -> list[str]:
        """Noms des objets qui dépassent de la feuille."""
        pw, ph = self.page_mm
        out = []
        for o in self.objects:
            pts = np.vstack([o.apply(p) for p in o.source])
            if pts.min() < -1e-6 or pts[:, 0].max() > pw + 1e-6 or pts[:, 1].max() > ph + 1e-6:
                out.append(o.path.name)
        return out

    # ------------------------------------------------------------ hachures
    def hatch_selection(self, params: HatchParams) -> int:
        """Remplit les surfaces sélectionnées (remplace leur ancien remplissage)."""
        labs = self.selected_labels()
        if not labs:
            return 0
        self.remove_fill_selection()
        seeds = [p for p in self.selection if self._region_src(p) in labs]
        f = Fill(seeds, replace(params))
        f.lines = self._fill_lines(f)
        self.fills.append(f)
        return len(labs)

    # ---- hachures en flux, guidées par des courbes tracées à la main
    def add_guide(self, points_mm, center: bool = True) -> bool:
        """Ajoute un guide (tracé à main levée ou suite de segments, sur la
        feuille, en mm) : il est lissé en spline, recentré au milieu de la
        surface qu'il traverse (`center`), et rattaché au SVG sous son point
        de départ, pour le suivre quand on le déplace ou le tourne."""
        from .flowhatch import center_guide, smooth_guide
        g = smooth_guide(points_mm, 0.5)
        if len(g) < 2 or np.hypot(*np.diff(g, axis=0).T).sum() < 1.0:
            return False
        if center:
            g = smooth_guide(center_guide(g, self.labels, self.res), 0.5)
        oid = self.object_at(*g[0], near_mm=0.0) or self.object_at(*g[len(g) // 2],
                                                                    near_mm=0.0) or self.active
        o = self.obj_by_oid(oid)
        self.guides.append((o.oid, o.inverse(g)))
        return True

    def _guide_page(self, guide) -> np.ndarray | None:
        o = self.obj_by_oid(guide[0])
        return None if o is None else o.apply(guide[1])

    def guide_lines(self, include_fills: bool = True) -> Drawing:
        """Guides à afficher (mm sur la feuille) : en attente, puis ceux des
        remplissages en flux."""
        gs = list(self.guides)
        if include_fills:
            gs += [g for f in self.fills if f.guides for g in f.guides]
        return [q for q in (self._guide_page(g) for g in gs) if q is not None]

    def clear_guides(self) -> int:
        n = len(self.guides)
        self.guides = []
        return n

    def undo_guide(self) -> bool:
        if not self.guides:
            return False
        self.guides.pop()
        return True

    def flow_selection(self, params: HatchParams, perpendicular: bool = True) -> int:
        """Remplit les surfaces sélectionnées de hachures en flux, guidées par
        les guides en attente qui passent dans ces surfaces (ou, à défaut, par
        tous les guides en attente)."""
        labs = self.selected_labels()
        if not labs:
            return 0
        if not self.guides:
            raise ValueError("Tracez d'abord au moins un guide dans les surfaces choisies.")
        mask = self.regions_mask(labs)
        h, w = mask.shape

        def crosses(g):
            q = self._guide_page(g)
            if q is None:
                return False
            ix = np.clip((q[:, 0] / self.res).astype(int), 0, w - 1)
            iy = np.clip((q[:, 1] / self.res).astype(int), 0, h - 1)
            return bool(mask[iy, ix].any())
        used = [g for g in self.guides if crosses(g)] or list(self.guides)
        self.remove_fill_selection()
        seeds = [p for p in self.selection if self._region_src(p) in labs]
        f = Fill(seeds, replace(params), guides=used, perpendicular=bool(perpendicular))
        f.lines = self._fill_lines(f)
        self.fills.append(f)
        self.guides = [g for g in self.guides if not any(g is u for u in used)]
        return len(labs)

    def flow_labels(self) -> set[int]:
        return {self._region_src(p) for f in self.fills if f.guides
                for p in f.seeds} - {0}

    def _fill_lines(self, f: Fill) -> Drawing:
        if not f.seeds:
            return []
        if not f.guides:
            return self._hatch_seeds(f.seeds, f.params)
        from .flowhatch import flow_hatch_mask
        labs = {self._region_src(p) for p in f.seeds} - {0}
        guides = [q for q in (self._guide_page(g) for g in f.guides) if q is not None]
        if not labs or not guides:
            return []
        mask = self._inset_mask(self.regions_mask(labs).astype(np.uint8), f.params.inset)
        return flow_hatch_mask(mask, self.res, guides, f.params.spacing, f.perpendicular,
                               connect=f.params.connect)

    def _inset_mask(self, mask, inset: float):
        if inset > 0:
            r = max(1, int(round(inset / self.res)))
            mask = cv2.erode(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE,
                                                             (2 * r + 1, 2 * r + 1)))
        return mask

    def remove_fill_selection(self) -> int:
        """Retire le remplissage des surfaces sélectionnées."""
        labs = self.selected_labels()
        removed = 0
        for f in self.fills:
            keep = [p for p in f.seeds if self._region_src(p) not in labs]
            if len(keep) != len(f.seeds):
                removed += len(f.seeds) - len(keep)
                f.seeds = keep
                f.lines = self._fill_lines(f) if keep else []
        self.fills = [f for f in self.fills if f.seeds]
        return removed

    def filled_labels(self) -> set[int]:
        return {self._region_src(p) for f in self.fills for p in f.seeds} - {0}

    def _hatch_seeds(self, seeds, params: HatchParams) -> Drawing:
        labs = {self._region_src(p) for p in seeds} - {0}
        if not labs:
            return []
        mask = self._inset_mask(self.regions_mask(labs).astype(np.uint8), params.inset)
        # les hachures tournent avec l'objet de la surface
        o = self.obj_by_oid(seeds[0][0]) if len(seeds[0]) == 3 else self.objects[0]
        base = params.angle - (o.rotation if o is not None else 0.0)
        angles = [base] + ([base + 90] if params.cross else [])
        out: Drawing = []
        for a in angles:
            out += hatch_mask(mask, self.res, params.spacing, a, params.connect)
        return out

    def pen_parts(self) -> dict:
        """Le document séparé par élément, pour leur donner des stylos différents :
        contours (SVG + bordure), ombres (leurs contours), hachures des formes,
        hachures des ombres (mm sur la feuille)."""
        n_body = len(self.drawing) - len(self.shadow_lines) - len(self.border_lines)
        return {"svg_contours": [*self.drawing[:n_body], *self.border_lines],
                "svg_shadow": list(self.shadow_lines),
                "svg_hatch": [l for f in self.fills for l in f.lines],
                "svg_shadow_hatch": list(self.shadow_hatch_lines)}

    def hatches(self) -> Drawing:
        """Hachures des surfaces, puis des ombres (mm sur la feuille)."""
        return [*(l for f in self.fills for l in f.lines), *self.shadow_hatch_lines]

    def result(self) -> Drawing:
        """Tracés des SVG + ombres + bordure + hachures (mm sur la feuille)."""
        return [*self.drawing, *self.hatches()]


# --------------------------------------------------------------------------
# Hachures dans un masque
# --------------------------------------------------------------------------

def hatch_mask(mask: np.ndarray, res: float, spacing: float, angle_deg: float,
               connect: bool = True) -> Drawing:
    """Lignes parallèles à l'intérieur d'un masque (pixels de `res` mm).

    Chaque ligne est échantillonnée tous les ½ pixel ; les portions à l'intérieur
    deviennent des segments. Avec `connect`, les segments de lignes voisines sont
    reliés en zigzag quand le raccord reste dans la surface.
    """
    ys, xs = np.nonzero(mask)
    if len(xs) == 0 or spacing <= 0:
        return []
    th = math.radians(angle_deg)
    d = np.array([math.cos(th), -math.sin(th)])          # direction des hachures
    n = np.array([math.sin(th), math.cos(th)])           # perpendiculaire
    pts = np.column_stack([xs, ys]) * res
    proj_n, proj_d = pts @ n, pts @ d
    o0, o1 = proj_n.min(), proj_n.max()
    t0, t1 = proj_d.min() - res, proj_d.max() + res
    offsets = np.arange(o0 + spacing / 2, o1, spacing)
    if len(offsets) == 0:
        offsets = np.array([(o0 + o1) / 2])
    step = res / 2
    ts = np.arange(t0, t1 + step, step)
    h, w = mask.shape

    # raccords du zigzag : ils longent le bord, on tolère 2 pixels (ils restent
    # dans la marge laissée le long des traits)
    link_mask = cv2.dilate(mask.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=2)

    def inside(p, m=mask):
        ix = np.clip(np.round(p[..., 0] / res).astype(int), 0, w - 1)
        iy = np.clip(np.round(p[..., 1] / res).astype(int), 0, h - 1)
        ok = (p[..., 0] >= 0) & (p[..., 1] >= 0) & (p[..., 0] < w * res) & (p[..., 1] < h * res)
        return ok & (m[iy, ix] > 0)

    rows: list[list[tuple[np.ndarray, np.ndarray]]] = []
    for k, o in enumerate(offsets):
        line = o * n + ts[:, None] * d
        ins = inside(line)
        edges = np.diff(np.r_[0, ins.astype(np.int8), 0])
        segs = []
        for a, b in zip(np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)):
            if b - a >= 2:
                segs.append((line[a], line[b - 1]))
        if k % 2:                                      # aller-retour
            segs = [(e, s) for s, e in segs[::-1]]
        rows.append(segs)

    if not connect:
        return [np.array([s, e]) for row in rows for s, e in row]

    # zigzag : on prolonge un trait avec le segment de la ligne suivante dont le
    # début est proche, si le raccord reste dans la surface
    out: Drawing = []
    open_paths: list[list[np.ndarray]] = []
    for row in rows:
        new_paths = []
        used = [False] * len(row)
        for path in open_paths:
            end = path[-1]
            best, best_d = -1, 3 * spacing
            for j, (s, _e) in enumerate(row):
                dist = float(np.hypot(*(s - end)))
                if not used[j] and dist < best_d:
                    best, best_d = j, dist
            if best >= 0:
                s, e = row[best]
                link = end + np.linspace(0, 1, max(3, int(best_d / step)))[:, None] * (s - end)
                if inside(link, link_mask).all():
                    used[best] = True
                    path += [s, e]
                    new_paths.append(path)
                    continue
            out.append(np.array(path))
        for j, (s, e) in enumerate(row):
            if not used[j]:
                new_paths.append([s, e])
        open_paths = new_paths
    out += [np.array(p) for p in open_paths]
    return out

"""Fichiers STL : orientation d'un objet 3D et dessin de ses lignes visibles.

1. Lecture du STL (binaire ou texte) ; les sommets identiques sont réunis pour
   connaître les arêtes partagées par deux facettes.
2. Vue : l'objet est tourné (matrice de rotation), puis projeté à plat
   (projection orthogonale, comme un dessin technique) sur la feuille, à la
   taille et à la place choisies.
3. Arêtes dessinées :
     * le contour apparent (silhouette) : arête entre une facette tournée vers
       nous et une facette qui nous tourne le dos ;
     * les arêtes vives : angle entre les deux facettes plus grand que le seuil
       choisi (0° : toutes les arêtes des facettes visibles) ;
     * les bords d'une surface ouverte.
4. Lignes cachées : les facettes tournées vers nous sont peintes du fond vers
   l'avant dans une carte de la feuille (chaque point garde le numéro de la
   facette la plus proche). Chaque arête est échantillonnée : un point est
   visible si la facette peinte à cet endroit n'est pas devant lui. Seules
   les parties visibles sont gardées : une surface cache ce qui est dessous.
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

Drawing = list[np.ndarray]


# --------------------------------------------------------------------------
# lecture
# --------------------------------------------------------------------------

def read_stl(path) -> np.ndarray:
    """Triangles (N, 3, 3) d'un fichier STL binaire ou texte."""
    data = Path(path).read_bytes()
    if len(data) >= 84:
        n = struct.unpack_from("<I", data, 80)[0]
        if 84 + 50 * n == len(data) and n > 0:
            rec = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
            arr = np.frombuffer(data, rec, count=n, offset=84)
            return arr["v"].astype(np.float64)
    text = data.decode("latin-1", errors="ignore")
    if "vertex" in text:
        import re
        nums = re.findall(r"vertex\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)\s+([-+0-9.eE]+)", text)
        v = np.array(nums, dtype=np.float64)
        if len(v) >= 3:
            return v[: len(v) // 3 * 3].reshape(-1, 3, 3)
    raise ValueError(f"{Path(path).name} n'est pas un fichier STL lisible.")


def write_stl(path, tris: np.ndarray):
    """Écrit un STL binaire (utile pour les essais)."""
    tris = np.asarray(tris, np.float32)
    nrm = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-12)
    rec = np.zeros(len(tris), np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    rec["n"], rec["v"] = nrm, tris
    with open(path, "wb") as f:
        f.write(b"AAD2027 STL".ljust(80, b" "))
        f.write(struct.pack("<I", len(tris)))
        f.write(rec.tobytes())


class Mesh:
    """Maillage indexé : sommets, facettes, arêtes et facettes voisines."""

    def __init__(self, tris: np.ndarray):
        tris = np.asarray(tris, np.float64)
        area2 = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]),
                               axis=1)
        tris = tris[area2 > 1e-12 * max(1.0, float(np.ptp(tris.reshape(-1, 3), axis=0).max())) ** 2]
        if not len(tris):
            raise ValueError("Le fichier STL ne contient aucune facette.")
        size = float(np.ptp(tris.reshape(-1, 3), axis=0).max()) or 1.0
        q = np.round(tris.reshape(-1, 3) / (size * 1e-6)).astype(np.int64)
        _, first, inv = np.unique(q, axis=0, return_index=True, return_inverse=True)
        self.vertices = tris.reshape(-1, 3)[first]
        self.faces = inv.reshape(-1, 3)
        v = self.vertices
        f = self.faces
        # arêtes : paires de sommets, avec les (une ou deux) facettes voisines
        e = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
        owner = np.tile(np.arange(len(f)), 3)
        key = np.sort(e, axis=1)
        order = np.lexsort((key[:, 1], key[:, 0]))
        key, owner = key[order], owner[order]
        same = np.r_[False, np.all(key[1:] == key[:-1], axis=1)]
        starts = np.nonzero(~same)[0]
        self.edges = key[starts]
        f0 = owner[starts]
        f1 = np.full(len(starts), -1)
        nxt = starts + 1
        ok = nxt < len(key)
        ok[ok] &= same[nxt[ok]]
        f1[ok] = owner[nxt[ok]]
        self.edge_faces = np.c_[f0, f1]
        # facettes tournées vers l'intérieur (volume négatif) : on les retourne. Le
        # volume n'est compté que sur les parties fermées (une paroi isolée,
        # surface ouverte, n'a pas de volume et fausserait le signe).
        open_f = np.zeros(len(f), bool)
        open_f[f0[f1 < 0]] = True
        closed = ~open_f if (~open_f).any() else np.ones(len(f), bool)
        c0 = v.mean(0)
        fc = f[closed]
        vol = np.einsum("ij,ij->i", v[fc[:, 0]] - c0,
                        np.cross(v[fc[:, 1]] - c0, v[fc[:, 2]] - c0)).sum()
        if vol < 0:
            self.faces = f = f[:, [0, 2, 1]]
        n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
        self.normals = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        self.size = size
        self.center = (v.min(axis=0) + v.max(axis=0)) / 2

    @property
    def n_faces(self) -> int:
        return len(self.faces)


# --------------------------------------------------------------------------
# vue
# --------------------------------------------------------------------------

def rotation(rx: float, ry: float, rz: float) -> np.ndarray:
    """Matrice de rotation (degrés) : l'objet tourne d'abord autour de son axe
    Z (la verticale du STL), puis de Y, puis de X (bascule vers l'avant)."""
    from scipy.spatial.transform import Rotation
    return Rotation.from_euler("zyx", [rz, ry, rx], degrees=True).as_matrix()


def euler(R: np.ndarray) -> tuple[float, float, float]:
    """Angles (rx, ry, rz) d'une matrice de rotation (inverse de `rotation`)."""
    from scipy.spatial.transform import Rotation
    rz, ry, rx = Rotation.from_matrix(R).as_euler("zyx", degrees=True)
    return tuple(float(round(x, 6)) for x in (rx, ry, rz))


VIEWS = {  # nom : (rx, ry, rz) ; l'axe Z du STL est la hauteur (vers le haut)
    "Face": (-90.0, 0.0, 0.0),
    "Dessus": (0.0, 0.0, 0.0),
    "Droite": (-90.0, 0.0, -90.0),
    "Iso": (-60.0, 0.0, -45.0),
}


@dataclass
class StlView:
    rx: float = -60.0           # orientation (degrés)
    ry: float = 0.0
    rz: float = -45.0
    width_mm: float | None = None   # largeur du dessin ; None : ajusté à la feuille
    offset: tuple = (0.0, 0.0)  # déplacement sur la feuille (mm)
    crease: float = 30.0        # arêtes vives au-delà de cet angle (0 : toutes)

    @property
    def matrix(self) -> np.ndarray:
        return rotation(self.rx, self.ry, self.rz)


class Projection:
    """L'objet tourné et posé sur la feuille : x, y en mm, profondeur (plus
    grand = plus loin)."""

    def __init__(self, mesh: Mesh, view: StlView, page_mm, margin_mm: float = 10.0,
                 R: np.ndarray | None = None, area=None):
        R = view.matrix if R is None else R
        p = (mesh.vertices - mesh.center) @ R.T
        xy = np.c_[p[:, 0], -p[:, 1]]            # y de l'écran vers le bas
        self.depth = -p[:, 2]                     # on regarde depuis +Z
        lo, hi = xy.min(axis=0), xy.max(axis=0)
        ext = np.maximum(hi - lo, 1e-9)
        pw, ph = page_mm
        from .layout import usable_rect
        try:
            ux0, uy0, ux1, uy1 = usable_rect((pw, ph), margin_mm, area)
        except ValueError:
            ux0, uy0, ux1, uy1 = 0.0, 0.0, pw, ph
        if view.width_mm:
            s = view.width_mm / ext[0]
        else:
            s = min((ux1 - ux0) / ext[0], (uy1 - uy0) / ext[1])
        self.scale = s                            # mm par unité du STL
        c = (lo + hi) / 2
        self.xy = (xy - c) * s + np.array([(ux0 + ux1) / 2, (uy0 + uy1) / 2]) \
            + np.asarray(view.offset, float)
        self.depth = self.depth * s
        self.page_mm = tuple(page_mm)
        n = mesh.normals @ R.T
        self.facing = n[:, 2] > 1e-9              # tournée vers nous
        self.normals_view = n
        self.mesh = mesh

    def size_mm(self) -> tuple[float, float]:
        ext = self.xy.max(axis=0) - self.xy.min(axis=0)
        return float(ext[0]), float(ext[1])


def feature_edges(pr: Projection, crease_deg: float) -> np.ndarray:
    """Indices des arêtes à dessiner (voir le haut du module)."""
    m = pr.mesh
    f0, f1 = m.edge_faces[:, 0], m.edge_faces[:, 1]
    boundary = f1 < 0
    fa = pr.facing[f0]
    fb = np.where(boundary, False, pr.facing[np.maximum(f1, 0)])
    silhouette = ~boundary & (fa != fb)
    n0 = m.normals[f0]
    n1 = m.normals[np.maximum(f1, 0)]
    cosang = np.einsum("ij,ij->i", n0, n1)
    crease = ~boundary & (cosang < math.cos(math.radians(max(crease_deg, 0.0)) - 1e-9)) \
        & (fa | fb)
    if crease_deg <= 0:
        crease = ~boundary & (fa | fb)
    return np.nonzero(silhouette | crease | (boundary & fa) | (boundary & ~fa))[0]


def quick_lines(pr: Projection, crease_deg: float, limit: int = 60000) -> Drawing:
    """Arêtes à dessiner, sans enlever les parties cachées (aperçu rapide)."""
    idx = feature_edges(pr, crease_deg)
    if len(idx) > limit:
        idx = idx[np.linspace(0, len(idx) - 1, limit).astype(int)]
    e = pr.mesh.edges[idx]
    return [np.vstack([pr.xy[a], pr.xy[b]]) for a, b in e]


def zbuffer(P: np.ndarray, depth: np.ndarray, faces: np.ndarray, W: int, H: int,
            chunk: int = 4_000_000) -> np.ndarray:
    """Tampon de profondeur (H, W) : profondeur de la surface la plus proche en
    chaque pixel (inf : rien). Calcul vectoriel, par paquets de triangles."""
    zbuf = np.full(H * W, np.inf)
    T = P[faces]                                          # (n, 3, 2) pixels
    Z = depth[faces]                                      # (n, 3)
    a, b, c = T[:, 0], T[:, 1], T[:, 2]
    det = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    ok = np.abs(det) > 1e-9                               # triangles vus par la tranche : rien
    x0 = np.clip(np.floor(T[..., 0].min(axis=1)), 0, W - 1).astype(np.int64)
    x1 = np.clip(np.ceil(T[..., 0].max(axis=1)), 0, W - 1).astype(np.int64)
    y0 = np.clip(np.floor(T[..., 1].min(axis=1)), 0, H - 1).astype(np.int64)
    y1 = np.clip(np.ceil(T[..., 1].max(axis=1)), 0, H - 1).astype(np.int64)
    bw, bh = x1 - x0 + 1, y1 - y0 + 1
    area = np.where(ok, bw * bh, 0)
    idx = np.nonzero(area)[0]
    start = 0
    cum = np.cumsum(area[idx])
    while start < len(idx):
        base = cum[start - 1] if start else 0
        stop = max(start + 1, int(np.searchsorted(cum, base + chunk, side="right")))
        sel = idx[start:stop]
        n = area[sel]
        rep = np.repeat(np.arange(len(sel)), n)
        k = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
        t = sel[rep]
        px = x0[t] + k % bw[t]
        py = y0[t] + k // bw[t]
        ax, ay = a[t, 0], a[t, 1]
        d = det[t]
        w1 = ((px - ax) * (c[t, 1] - ay) - (py - ay) * (c[t, 0] - ax)) / d
        w2 = ((b[t, 0] - ax) * (py - ay) - (b[t, 1] - ay) * (px - ax)) / d
        w0 = 1 - w1 - w2
        e = -1e-6
        inside = (w0 >= e) & (w1 >= e) & (w2 >= e)
        if inside.any():
            z = (w0 * Z[t, 0] + w1 * Z[t, 1] + w2 * Z[t, 2])[inside]
            pix = (py * W + px)[inside]
            order = np.lexsort((z, pix))
            pix, z = pix[order], z[order]
            first = np.r_[True, pix[1:] != pix[:-1]]
            pix, z = pix[first], z[first]
            zbuf[pix] = np.minimum(zbuf[pix], z)
        start = stop
    return zbuf.reshape(H, W)


def hidden_lines(pr: Projection, crease_deg: float, px_per_mm: float = 5.0,
                 max_pixels: int = 6_000_000) -> Drawing:
    """Parties visibles des arêtes à dessiner (mm sur la feuille)."""
    m = pr.mesh
    xy, depth = pr.xy, pr.depth
    lo = xy.min(axis=0) - 2
    hi = xy.max(axis=0) + 2
    ext = hi - lo
    k = min(px_per_mm, math.sqrt(max_pixels / max(ext[0] * ext[1], 1e-6)))
    W, H = int(math.ceil(ext[0] * k)) + 2, int(math.ceil(ext[1] * k)) + 2
    P = (xy - lo) * k                                  # sommets en pixels

    # tampon de profondeur : pour chaque point de la carte, la surface la plus proche
    zbuf = zbuffer(P, depth, m.faces, W, H)

    edges = feature_edges(pr, crease_deg)
    if not len(edges):
        return []
    a, b = m.edges[edges, 0], m.edges[edges, 1]
    pa, pb = P[a], P[b]
    L = np.hypot(*(pb - pa).T)
    ns = np.maximum(2, np.ceil(L / 0.7).astype(int) + 1)     # un point tous les 0,7 px
    tol = 1.5 / k + 0.002 * m.size * pr.scale                 # tolérance de profondeur (mm)
    out: Drawing = []
    # traitement par paquets (mémoire)
    start = 0
    while start < len(edges):
        stop = start
        total = 0
        while stop < len(edges) and total < 2_000_000:
            total += ns[stop]
            stop += 1
        sl = slice(start, stop)
        n_e = ns[sl]
        rep = np.repeat(np.arange(start, stop), n_e)
        t = np.concatenate([np.linspace(0, 1, n) for n in n_e])
        pts = pa[rep] + (pb[rep] - pa[rep]) * t[:, None]
        z = depth[a[rep]] + (depth[b[rep]] - depth[a[rep]]) * t
        ix = np.clip(np.round(pts[:, 0]).astype(int), 0, W - 1)
        iy = np.clip(np.round(pts[:, 1]).astype(int), 0, H - 1)
        # un point est caché si une surface est nettement devant lui, là et tout
        # autour (un contour exactement au bord d'une surface reste visible)
        hidden = np.ones(len(pts), bool)
        for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            zb = zbuf[np.clip(iy + dy, 0, H - 1), np.clip(ix + dx, 0, W - 1)]
            hidden &= zb < z - tol
        vis = ~hidden
        # morceaux visibles de chaque arête
        pos = 0
        for e_i, n in zip(range(start, stop), n_e):
            v = vis[pos:pos + n].copy()
            seg = pts[pos:pos + n]
            pos += n
            if n >= 3:                                     # trous d'un point : bouchés
                lone = ~v[1:-1] & v[:-2] & v[2:]
                v[1:-1] |= lone
                lone = v[1:-1] & ~v[:-2] & ~v[2:]          # points isolés : retirés
                v[1:-1] &= ~lone
            if v.all():
                out.append(np.vstack([pa[e_i], pb[e_i]]) / k + lo)
                continue
            if not v.any():
                continue
            d = np.diff(np.r_[0, v.astype(np.int8), 0])
            for s0, s1 in zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]):
                if s1 - s0 >= 2:
                    out.append(np.vstack([seg[s0], seg[s1 - 1]]) / k + lo)
        start = stop
    return join_segments(out)


def join_segments(segs: Drawing, tol: float = 1e-6) -> Drawing:
    """Réunit en polylignes les segments qui se suivent (moins de levers de stylo)."""
    if not segs:
        return []
    pts = np.vstack([np.vstack([s[0], s[-1]]) for s in segs])
    key = np.round(pts / max(tol, 1e-9)).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    ends = inv.reshape(-1, 2)
    adj: dict[int, list[int]] = {}
    for i, (u, v) in enumerate(ends):
        adj.setdefault(int(u), []).append(i)
        adj.setdefault(int(v), []).append(i)
    used = np.zeros(len(segs), bool)
    out: Drawing = []
    # on part des extrémités libres (degré impair), puis des boucles
    starts = [n for n, l in adj.items() if len(l) % 2 == 1] + list(adj)
    for n0 in starts:
        while True:
            nxt = next((i for i in adj[n0] if not used[i]), None)
            if nxt is None:
                break
            chain = []
            node = n0
            while nxt is not None:
                used[nxt] = True
                u, v = ends[nxt]
                seg = segs[nxt] if u == node else segs[nxt][::-1]
                chain.append(seg if not chain else seg[1:])
                node = int(v if u == node else u)
                nxt = next((i for i in adj[node] if not used[i]), None)
            out.append(np.vstack(chain))
    return out


# --------------------------------------------------------------------------
# objets d'essai
# --------------------------------------------------------------------------

def box_tris(x0, y0, z0, x1, y1, z1) -> np.ndarray:
    """Pavé (12 triangles, normales vers l'extérieur)."""
    v = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
                  [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]], float)
    q = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    t = []
    for a, b, c, d in q:
        t += [[v[a], v[b], v[c]], [v[a], v[c], v[d]]]
    return np.array(t)


def sphere_tris(cx, cy, cz, r, n=24) -> np.ndarray:
    th = np.linspace(0, math.pi, n + 1)
    ph = np.linspace(0, 2 * math.pi, 2 * n + 1)
    P = np.array([[[cx + r * math.sin(t) * math.cos(p), cy + r * math.sin(t) * math.sin(p),
                    cz + r * math.cos(t)] for p in ph] for t in th])
    t = []
    for i in range(n):
        for j in range(2 * n):
            a, b, c, d = P[i, j], P[i + 1, j], P[i + 1, j + 1], P[i, j + 1]
            if i > 0:
                t.append([a, b, d])
            if i < n - 1:
                t.append([b, c, d])
    return np.array(t)


# --------------------------------------------------------------------------
# extrusion d'un dessin 2D (SVG)
# --------------------------------------------------------------------------

@dataclass
class ExtrudeParams:
    depth_mm: float = 10.0      # épaisseur de l'extrusion
    solid: bool = True          # formes fermées pleines (sinon : parois seules)
    bevel_mm: float = 0.0       # chanfrein du dessus (0 : arêtes droites)


PX_TO_MM = 25.4 / 96.0          # unités de svgelements (px à 96 ppp) -> mm


def svg_outlines(path) -> list[np.ndarray]:
    """Tracés d'un SVG en mm, y vers le bas, sans le cadre de feuille."""
    from .svg_io import read_svg
    d = [np.asarray(p, float) * PX_TO_MM for p in read_svg(path, curve_step=1.0)]
    return [p for p in d if len(p) > 1]


def _rings_and_paths(drawing, tol: float):
    """Sépare les tracés fermés (anneaux) des tracés ouverts."""
    from shapely.geometry import LineString
    rings, paths = [], []
    for p in drawing:
        if len(p) < 2:
            continue
        g = LineString(p).simplify(tol)
        q = np.asarray(g.coords, float)
        if len(q) >= 4 and np.hypot(*(q[0] - q[-1])) <= max(tol * 2, 1e-6):
            q[-1] = q[0]
            rings.append(q)
        elif len(q) >= 2:
            paths.append(q)
    return rings, paths


def drawing_area(drawing, tol: float):
    """Surface pleine d'un dessin (règle pair-impair, comme un SVG rempli :
    une forme dans une forme fait un trou)."""
    import shapely
    from shapely.geometry import Polygon
    from .svgedit import _polygonal
    area = Polygon()
    for r in drawing:
        poly = _polygonal(shapely.make_valid(Polygon(r)))
        if not poly.is_empty:
            area = _polygonal(area.symmetric_difference(poly))
    return shapely.normalize(_polygonal(area.buffer(0)))


def _cap(poly, z: float, up: bool) -> list:
    """Triangles d'une face plane (polygone à trous)."""
    import shapely
    from shapely.geometry.polygon import orient
    tris = []
    for t in shapely.get_parts(shapely.constrained_delaunay_triangles(poly)):
        c = np.asarray(orient(t, 1.0).exterior.coords)[:3]        # sens direct
        if not up:
            c = c[::-1]
        tris.append(np.c_[c, np.full(3, z)])
    return tris


def _wall(ring: np.ndarray, z0: float, z1: float, ring1: np.ndarray | None = None) -> list:
    """Paroi verticale (ou inclinée, vers ring1) sous un anneau orienté."""
    top = ring if ring1 is None else ring1
    out = []
    for i in range(len(ring) - 1):
        p, q = ring[i], ring[i + 1]
        P, Q = top[i], top[i + 1]
        a, b = np.r_[p, z0], np.r_[q, z0]
        c, d = np.r_[Q, z1], np.r_[P, z1]
        out += [np.array([a, b, c]), np.array([a, c, d])]
    return out


def extrude(drawing, params: ExtrudeParams) -> np.ndarray:
    """Objet 3D (triangles) : le dessin posé à plat (x vers la droite, y vers le
    haut) et extrudé sur la hauteur Z. Les formes fermées deviennent des solides
    (trous compris), les tracés ouverts des parois minces."""
    from shapely.geometry import Polygon
    from shapely.geometry.polygon import orient
    if params.depth_mm <= 0:
        raise ValueError("L'épaisseur de l'extrusion doit être positive.")
    pts = np.concatenate([np.asarray(p, float) for p in drawing if len(p)])
    size = float(np.ptp(pts, axis=0).max()) or 1.0
    tol = size * 2e-4
    flip = [np.c_[p[:, 0], -p[:, 1]] for p in drawing]           # y vers le haut
    rings, paths = _rings_and_paths(flip, tol)
    d = float(params.depth_mm)
    tris: list = []
    if params.solid and rings:
        area = drawing_area(rings, tol)
        bevel = min(max(float(params.bevel_mm), 0.0), d * 0.95)
        for poly in getattr(area, "geoms", [area]):
            if poly.is_empty or poly.area <= tol * tol:
                continue
            poly = orient(poly, 1.0)                              # contour direct, trous inverses
            inner = _inset(poly, bevel) if bevel > 0 else None
            tris += _cap(poly, 0.0, up=False)
            if inner is not None:
                # chanfrein : paroi droite jusqu'à d - bevel, puis pente vers le dessus rétréci
                tris += _cap(inner, d, up=True)
                for r0, r1 in zip([poly.exterior, *poly.interiors],
                                  [inner.exterior, *inner.interiors]):
                    r, t = np.asarray(r0.coords), np.asarray(r1.coords)
                    tris += _wall(r, 0.0, d - bevel)
                    tris += _wall(r, d - bevel, d, t)
            else:
                tris += _cap(poly, d, up=True)
                for r0 in [poly.exterior, *poly.interiors]:
                    tris += _wall(np.asarray(r0.coords), 0.0, d)
    else:
        paths = paths + rings
    for p in paths:
        tris += _wall(p, 0.0, d)
    if not tris:
        raise ValueError("Le SVG ne contient aucune forme à extruder.")
    return np.asarray(tris, float)


def _inset(poly, dist: float):
    """Le polygone rétréci de `dist`, sommet par sommet (mêmes sommets que
    l'original, pour relier les deux par une bande). None si le rétrécissement
    retourne la forme (parties trop fines)."""
    from shapely.geometry import Polygon
    from shapely.geometry.polygon import orient

    def ring(r):
        q = np.asarray(r.coords)[:-1]
        e1 = q - np.roll(q, 1, axis=0)                 # arête entrante
        e2 = np.roll(q, -1, axis=0) - q                # arête sortante
        n1 = np.c_[-e1[:, 1], e1[:, 0]] / np.maximum(np.linalg.norm(e1, axis=1), 1e-12)[:, None]
        n2 = np.c_[-e2[:, 1], e2[:, 0]] / np.maximum(np.linalg.norm(e2, axis=1), 1e-12)[:, None]
        m = n1 + n2
        m /= np.maximum(np.linalg.norm(m, axis=1), 1e-12)[:, None]
        k = np.einsum("ij,ij->i", m, n1)
        q2 = q + m * (dist / np.maximum(k, 1 / 3))[:, None]   # matière à gauche
        return np.vstack([q2, q2[:1]])
    rings = [ring(r) for r in [poly.exterior, *poly.interiors]]
    out = Polygon(rings[0], rings[1:])
    if not out.is_valid or out.area <= 0:
        return None
    o = orient(out, 1.0)
    if not np.allclose(np.asarray(o.exterior.coords), rings[0]):   # retourné
        return None
    for a, b in zip(o.interiors, rings[1:]):
        if not np.allclose(np.asarray(a.coords), b):
            return None
    # le rétréci doit rester dans l'original, sans croiser ses trous
    if not poly.buffer(1e-9).contains(out):
        return None
    return o


# --------------------------------------------------------------------------
# remplissage des faces visibles : traits orientés, espacement aléatoire
# --------------------------------------------------------------------------

STL_FILL_FACES = {"top": "Dessus", "sides": "Côtés", "all": "Toutes"}


@dataclass
class StlFill:
    enabled: bool = False
    faces: str = "top"          # "top" (faces tournées vers le haut de l'objet), "sides", "all"
    angle: float = 90.0         # orientation des traits sur la feuille (degrés)
    spacing: float = 1.5        # écart moyen entre deux traits (mm) : la densité
    randomness: float = 70.0    # 0 : écart régulier ; 100 : très irrégulier (code-barre)
    inset: float = 0.3          # marge au bord des faces (mm)
    seed: int = 1


def barcode_lines(poly, angle: float, spacing: float, randomness: float, rng) -> Drawing:
    """Traits parallèles (angle en degrés) dans un polygone, à écarts aléatoires :
    l'écart moyen vaut `spacing` ; avec `randomness` élevé, des traits se
    serrent et d'autres s'espacent, comme un code-barre."""
    from shapely import affinity
    from shapely.geometry import MultiLineString
    if poly.is_empty or spacing <= 0:
        return []
    c = poly.centroid
    g = affinity.rotate(poly, angle, origin=c)
    x0, y0, x1, y1 = g.bounds
    r = min(max(randomness, 0.0), 100.0) / 100.0
    ys, y = [], y0 + spacing * rng.random()
    while y < y1:
        ys.append(y)
        y += spacing * ((1 - r) + r * rng.exponential(1.0))
    if not ys:
        return []
    # traits horizontaux dans le repère tourné : à `angle` degrés sur la feuille
    lines = MultiLineString([[(x0 - 1, y), (x1 + 1, y)] for y in ys])
    cut = affinity.rotate(g.intersection(lines), -angle, origin=c)
    out = []
    for part in getattr(cut, "geoms", [cut]):
        if part.geom_type == "LineString" and part.length > 0.05:
            out.append(np.asarray(part.coords, float))
    return out


def visible_faces(pr: "Projection", lines: Drawing, min_area: float = 0.5):
    """Faces visibles de l'objet dessiné (polygones délimités par les lignes
    visibles), avec la normale (repère de l'objet) de la facette vue devant."""
    from shapely.geometry import LineString
    from shapely.ops import polygonize, unary_union
    import shapely
    if not lines:
        return []
    from shapely.geometry import Point
    from shapely.ops import nearest_points
    from shapely.strtree import STRtree
    geoms = [LineString(p) for p in lines if len(p) > 1]
    # les lignes visibles s'arrêtent parfois un peu avant celle qui les cache :
    # on referme ces petits jours pour que chaque face soit bien entourée
    tree = STRtree(geoms)
    links = []
    tol = 0.6
    for i, g in enumerate(geoms):
        for end in (g.coords[0], g.coords[-1]):
            pt = Point(end)
            best = None
            for j in tree.query(pt.buffer(tol)):
                if j == i:
                    continue
                d = geoms[j].distance(pt)
                if 1e-6 < d < tol and (best is None or d < best[0]):
                    best = (d, j)
            if best is not None:
                q = nearest_points(pt, geoms[best[1]])[1]
                links.append(LineString([end, q.coords[0]]))
    net = unary_union(shapely.set_precision(shapely.GeometryCollection(geoms + links), 0.005))
    polys = [f for f in polygonize(net) if f.is_valid and f.area >= min_area]
    if not polys:
        return []
    m = pr.mesh
    A, B, C = (pr.xy[m.faces[:, i]] for i in range(3))
    D = pr.depth[m.faces].mean(axis=1)
    out = []
    for f in polys:
        q = np.asarray(f.representative_point().coords[0])
        v0, v1, v2 = C - A, B - A, q - A
        d00 = (v0 * v0).sum(1)
        d01 = (v0 * v1).sum(1)
        d11 = (v1 * v1).sum(1)
        d20 = (v2 * v0).sum(1)
        d21 = (v2 * v1).sum(1)
        den = d00 * d11 - d01 * d01
        ok = np.abs(den) > 1e-12
        u = np.where(ok, (d11 * d20 - d01 * d21) / np.where(ok, den, 1), -1)
        w = np.where(ok, (d00 * d21 - d01 * d20) / np.where(ok, den, 1), -1)
        inside = ok & (u >= -1e-6) & (w >= -1e-6) & (u + w <= 1 + 1e-6)
        if not inside.any():
            continue
        k = np.flatnonzero(inside)[np.argmin(D[inside])]           # la plus proche
        out.append((f, m.normals[k]))
    return out


def fill_faces(pr: "Projection", lines: Drawing, fill: StlFill) -> Drawing:
    """Traits « code-barre » dans les faces visibles choisies."""
    if not fill.enabled:
        return []
    rng = np.random.default_rng(int(fill.seed))
    out: Drawing = []
    for poly, n in visible_faces(pr, lines):
        nz = float(n[2])
        kind = "top" if nz > 0.7 else ("bottom" if nz < -0.7 else "sides")
        if fill.faces == "top" and kind != "top":
            continue
        if fill.faces == "sides" and kind == "top":
            continue
        g = poly.buffer(-fill.inset) if fill.inset > 0 else poly
        out += barcode_lines(g, fill.angle, fill.spacing, fill.randomness, rng)
    return out


# --------------------------------------------------------------------------
# ombre portée de l'objet sur la feuille (comme l'ombre de l'Édition SVG)
# --------------------------------------------------------------------------

@dataclass
class StlShadow:
    enabled: bool = False
    distance: float = 5.0       # décalage de l'ombre (mm)
    angle: float = 45.0         # direction : 0° = droite, 90° = bas (sens horaire)
    hatch: bool = False         # hachures dans l'ombre
    hatch_spacing: float = 1.0  # écart des hachures (mm)
    hatch_angle: float = 45.0   # angle des hachures (degrés)
    inset: float = 0.3          # marge des hachures aux traits (mm)


def silhouette(pr: "Projection", res: float = 0.1):
    """Surface couverte par l'objet sur la feuille (polygone shapely, trous
    compris : on voit la feuille à travers le trou d'un anneau)."""
    import cv2
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    tri = pr.xy[pr.mesh.faces]                                   # (n, 3, 2) mm
    lo = pr.xy.min(axis=0) - 2
    hi = pr.xy.max(axis=0) + 2
    span = hi - lo
    res = max(res, float(span.max()) / 4000)                    # au plus 4000 px de côté
    w, h = (np.ceil(span / res).astype(int) + 1)
    mask = np.zeros((h, w), np.uint8)
    pts = np.round((tri - lo) / res * 16).astype(np.int32)       # précision 1/16 px
    # une facette à la fois : fillPoly sur toutes à la fois ferait un « pair-impair »
    for t in pts:
        cv2.fillConvexPoly(mask, t, 1, lineType=cv2.LINE_8, shift=4)
    # les facettes vues par la tranche (épaisseur nulle) ne laissent pas de jour
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    contours, hier = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if hier is None:
        return Polygon()
    hier = hier[0]
    polys = []
    for i, c in enumerate(contours):
        if hier[i][3] != -1 or len(c) < 3:                      # un trou : traité avec son parent
            continue
        shell = c[:, 0, :] * res + lo
        holes = []
        j = hier[i][2]
        while j != -1:
            if len(contours[j]) >= 3:
                holes.append(contours[j][:, 0, :] * res + lo)
            j = hier[j][0]
        p = Polygon(shell, holes).buffer(0)
        if not p.is_empty:
            polys.append(p)
    return unary_union(polys).simplify(res / 2)


def shadow_lines(pr: "Projection", sh: StlShadow) -> Drawing:
    """Contour de l'ombre (la silhouette décalée, sans ce que l'objet cache) et,
    si demandé, ses hachures."""
    from shapely import affinity
    import math
    if not sh.enabled or sh.distance <= 0:
        return []
    u = silhouette(pr)
    if u.is_empty:
        return []
    t = math.radians(sh.angle)
    moved = affinity.translate(u, sh.distance * math.cos(t), sh.distance * math.sin(t))
    out: Drawing = []
    geom = moved.boundary.difference(u)
    for g in getattr(geom, "geoms", [geom]):
        if g.geom_type == "LineString" and len(g.coords) > 1:
            out.append(np.asarray(g.coords, float))
    if sh.hatch:
        region = moved.difference(u)
        if sh.inset > 0:
            region = region.buffer(-sh.inset)
        rng = np.random.default_rng(0)
        for part in getattr(region, "geoms", [region]):
            if part.geom_type == "Polygon" and not part.is_empty:
                out += barcode_lines(part, sh.hatch_angle, sh.hatch_spacing, 0.0, rng)
    return out

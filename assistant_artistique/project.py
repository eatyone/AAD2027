"""Fichier projet (.AAD ; ancien nom : .eatyone) : tout le travail en cours dans un seul fichier.

C'est une archive zip qui contient :
    project.json     réglages (image, vectorisation, création, assemblage,
                     édition SVG, GCODE) et description des tracés
    image.png        l'image ouverte (déjà tournée / redimensionnée)
    filtered.npy     l'image filtrée, si le filtre est appliqué
    cutout.npy       le masque de détourage, s'il a été calculé
    drawings.npz     les tracés calculés (pixels du cadre)
    sources/…        le SVG ouvert dans l'Édition SVG (ses formes modifiées
                     par union et ses ombres sont dans drawings.npz /
                     project.json) et la forme SVG
                     personnalisée de la Création

Aucun code n'est exécuté à l'ouverture (pas de pickle) : on peut échanger des
projets sans risque. Les fichiers SVG / GCODE ne sont pas dans le projet : on
les réexporte (onglet Fichiers) ou ils sont réécrits au prochain calcul.
"""

from __future__ import annotations

import dataclasses
import io
import json
import tempfile
import zipfile
from pathlib import Path

import numpy as np

from . import art, config, gcode, generators, stl3d, svgedit
from .layout import PageLayout

EXT = ".AAD"
OPEN_EXTS = (".aad", ".eatyone")      # .eatyone : projets de l'ancienne version
VERSION = 1


# --------------------------------------------------------------------------
# outils
# --------------------------------------------------------------------------

def _dump(obj) -> dict:
    return dataclasses.asdict(obj)


def _restore(cls, data: dict | None, default=None):
    """Recrée un dataclass en ignorant les champs inconnus (projets plus récents)
    et en gardant la valeur par défaut des champs absents (plus anciens)."""
    base = default if default is not None else cls()
    if not isinstance(data, dict):
        return base
    kw = {}
    for f in dataclasses.fields(cls):
        if f.name not in data:
            continue
        cur, val = getattr(base, f.name), data[f.name]
        if dataclasses.is_dataclass(cur) and isinstance(val, dict):
            val = _restore(type(cur), val, cur)
        elif isinstance(cur, tuple) and isinstance(val, list):
            val = tuple(val)
        elif isinstance(cur, bool):
            val = bool(val)
        elif isinstance(cur, int) and isinstance(val, (int, float)):
            val = int(round(val))
        elif isinstance(cur, float) and isinstance(val, (int, float)):
            val = float(val)
        elif cur is not None and not isinstance(val, type(cur)):
            continue                               # type inattendu : on garde le défaut
        kw[f.name] = val
    return dataclasses.replace(base, **kw)


def _pack(drawings: dict[str, list[np.ndarray]]) -> bytes:
    arrays = {}
    for key, polys in drawings.items():
        polys = [np.asarray(p, np.float32).reshape(-1, 2) for p in polys]
        arrays[f"{key}__pts"] = np.vstack(polys) if polys else np.zeros((0, 2), np.float32)
        arrays[f"{key}__len"] = np.array([len(p) for p in polys], dtype=np.int64)
    buf = io.BytesIO()
    np.savez_compressed(buf, **arrays)
    return buf.getvalue()


def _unpack(data: bytes) -> dict[str, list[np.ndarray]]:
    out = {}
    with np.load(io.BytesIO(data), allow_pickle=False) as z:
        for name in z.files:
            if not name.endswith("__pts"):
                continue
            key = name[:-5]
            pts, lens = z[name], z[f"{key}__len"]
            idx = np.cumsum(lens)[:-1]
            pts = pts.astype(float)
            out[key] = [p.copy() for p in np.split(pts, idx)] if len(lens) else []
    return out


def _npy(arr: np.ndarray) -> bytes:
    buf = io.BytesIO()
    np.save(buf, arr, allow_pickle=False)
    return buf.getvalue()


def _rel(path: Path, root: Path) -> str:
    try:
        return str(Path(path).resolve().relative_to(Path(root).resolve()))
    except ValueError:
        return Path(path).name


# --------------------------------------------------------------------------
# enregistrement
# --------------------------------------------------------------------------

def save(session, path) -> Path:
    path = Path(path)
    if path.suffix != EXT:                   # .eatyone, .aad… → .AAD
        path = path.with_suffix(EXT)
    path.parent.mkdir(parents=True, exist_ok=True)
    s = session
    files: dict[str, bytes] = {}

    doc = {
        "format": "AAD2027", "version": VERSION,
        "output_dir": str(s.output_dir),
        "title": s.title,
        "image_frame": {"rotation": s.image_rotation,
                        "crop": list(s.image_crop) if s.image_crop else None,
                        "zoom": s.image_zoom, "offset": list(s.image_offset)},
        "image_name": s.image_name,
        "image_path": str(s.image_path) if s.image_path else None,
        "params": _dump(s.params),
        "art_kind": s.art_kind,
        "art": _dump(s.art),
        "gen": {k: _dump(v) for k, v in s.gen.items()},
        "art_place": _dump(s.art_place),
        "sketch_zones": [np.asarray(z, float).round(5).tolist() for z in s.sketch_zones],
        "gcode": _dump(s.gcode),
        "hatch": _dump(s.hatch),
        "flow_perpendicular": s.flow_perpendicular,
        "shadow": _dump(s.shadow),
        "drip": _dump(s.drip),
        "border": _dump(s.border),
        "svg": {"placement": s.svg_placement, "gap_mm": s.svg_gap_mm},
        "merge_selection": list(s.merge_selection) if s.merge_selection else None,
        "merge_hatch_count": len(s.merge_hatches),
        "merge_pens": {k: int(v) for k, v in s.merge_pens.items()},
        "merge_pen_counts": [[int(n), len(d)] for n, d in s.merge_pen_layers],
        "results": {},
        "hatcher": None,
    }

    if s.image is not None:
        from PIL import Image
        buf = io.BytesIO()
        Image.fromarray(s.image).save(buf, format="PNG")
        files["image.png"] = buf.getvalue()
    if s.image_original is not None:                 # pour refaire le cadrage
        from PIL import Image
        buf = io.BytesIO()
        Image.fromarray(s.image_original).save(buf, format="JPEG", quality=92)
        files["original.jpg"] = buf.getvalue()
    if s.filtered is not None:
        files["filtered.npy"] = _npy(s.filtered)
    if s.cutout_raw is not None:
        files["cutout.npy"] = _npy(np.asarray(s.cutout_raw, np.float32))

    drawings = {}
    for kind, (d, _desc) in s.vector_parts.items():
        drawings[f"__part_{kind}"] = d
    doc["vector_parts"] = {k: desc for k, (_d, desc) in s.vector_parts.items()}
    doc["mix_selection"] = s.mix_selection
    for kind, r in s.results.items():
        doc["results"][kind] = {"layout": dataclasses.asdict(r.layout), "desc": r.desc,
                                "svg": _rel(r.svg_path, s.output_dir)}
        drawings[kind] = r.drawing         # en mm : recalculé par la mise en page

    # forme personnalisée de la création
    cp = s.art.custom_path
    if cp and Path(cp).is_file():
        files[f"sources/forme/{Path(cp).name}"] = Path(cp).read_bytes()
        doc["art_custom_file"] = f"sources/forme/{Path(cp).name}"

    if s.stl_path is not None and Path(s.stl_path).is_file():
        files[f"sources/stl/{Path(s.stl_path).name}"] = Path(s.stl_path).read_bytes()
        doc["stl"] = {"file": f"sources/stl/{Path(s.stl_path).name}",
                      "view": _dump(s.stl_view), "fill": _dump(s.stl_fill),
                      "shadow": _dump(s.stl_shadow), "split": s.stl_split}
        if s.stl_svg is not None and Path(s.stl_svg).is_file():
            files[f"sources/stl_svg/{Path(s.stl_svg).name}"] = Path(s.stl_svg).read_bytes()
            doc["stl"]["extrude"] = {"svg": f"sources/stl_svg/{Path(s.stl_svg).name}",
                                     "params": _dump(s.stl_extrude)}

    h = s.hatcher
    if h is not None:
        objs = []
        for o in h.objects:
            name = f"sources/svg/{o.oid}/{o.path.name}"
            if o.path.is_file():
                files[name] = o.path.read_bytes()
            drawings[f"__svgobj{o.oid}"] = o.source       # formes éditées (union…)
            objs.append({"file": name, "oid": int(o.oid), "ids": [int(i) for i in o.ids],
                         "transform": o.state()})
        doc["hatcher"] = {
            "objects": objs,
            "active": int(h.active),
            "next_id": int(h._next_id),
            "next_oid": int(h._next_oid),
            "shadows": [{"owners": [int(o) for o in sh.owners], "params": _dump(sh.params),
                         "hatch": _dump(sh.hatch) if sh.hatch else None}
                        for sh in h.shadows],
            "poly_selection": [int(i) for i in h.poly_selection],
            "drips": [_dump(d) for d in h.drips],
            "border": _dump(h.border) if h.border else None,
            "selection": [list(p) for p in h.selection],
            "fills": [{"seeds": [list(p) for p in f.seeds],
                       "params": _dump(f.params),
                       **({"guides": [[o, np.asarray(g).tolist()] for o, g in f.guides],
                           "perpendicular": f.perpendicular} if f.guides else {})}
                      for f in h.fills],
            "guides": [[o, np.asarray(g).tolist()] for o, g in h.guides],
        }

    if drawings:
        files["drawings.npz"] = _pack(drawings)

    tmp = path.with_suffix(path.suffix + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("project.json", json.dumps(doc, ensure_ascii=False, indent=1))
        for name, data in files.items():
            z.writestr(name, data)
    tmp.replace(path)                     # écriture atomique : pas de projet à moitié écrit
    return path


# --------------------------------------------------------------------------
# ouverture
# --------------------------------------------------------------------------

def _apply_state(o, st: dict):
    if st.get("placement") in svgedit.PLACEMENTS:
        o.placement = st["placement"]
    for k in ("rotation", "sx", "sy", "tx", "ty"):
        if isinstance(st.get(k), (int, float)):
            setattr(o, k, float(st[k]))
    o.rotation %= 360.0


def _load_hatcher(s, hd: dict, drawings: dict, extract, legacy_tf: dict):
    """Recrée le document de l'Édition SVG (un ou plusieurs SVG)."""
    p = s.params
    entries = hd.get("objects")
    if entries is None:                    # projet d'avant le multi-SVG : un seul fichier
        entries = [{"file": hd.get("file"), "oid": 1, "ids": hd.get("ids"),
                    "transform": legacy_tf, "legacy": True}]
    h = None
    for e in entries:
        src = extract(e.get("file"))
        if src is None:
            continue
        if h is None:
            h = svgedit.SvgHatcher(src, s.page_mm, p.margin_mm, "fit", s.pen_width,
                                   s.svg_gap_mm, area=s.work_area())
            o = h.objects[0]
        else:
            o = h._load(src, "fit")
            h.objects.append(o)
        o.oid = int(e.get("oid", o.oid))
        polys = drawings.get("__svgsource") if e.get("legacy") else \
            drawings.get(f"__svgobj{o.oid}")
        ids = e.get("ids")
        if polys and ids and len(ids) == len(polys):
            o.source, o.ids = polys, [int(i) for i in ids]
        _apply_state(o, e.get("transform") or {})
    if h is None:
        return None
    first = h.objects[0].oid
    h._next_oid = int(hd.get("next_oid", max(o.oid for o in h.objects) + 1))
    h._next_id = int(hd.get("next_id", max(h.ids) + 1))
    h.active = int(hd.get("active", first))
    if h.obj_by_oid(h.active) is None:
        h.active = first
    h._poly_cache.clear()

    def seed(pt):
        pt = list(pt)
        return (first, float(pt[0]), float(pt[1])) if len(pt) == 2 else \
            (int(pt[0]), float(pt[1]), float(pt[2]))
    h.shadows = [svgedit.Shadow([int(o) for o in sh.get("owners", [])],
                                _restore(svgedit.ShadowParams, sh.get("params")),
                                _restore(svgedit.HatchParams, sh["hatch"])
                                if sh.get("hatch") else None)
                 for sh in hd.get("shadows", [])]
    h.poly_selection = [int(i) for i in hd.get("poly_selection", [])]
    h.drips = []
    for d in hd.get("drips", []) or []:
        try:
            h.drips.append(svgedit.Drip(int(d["owner"]), float(d["t"]), float(d["length"]),
                                        float(d["width"]), bool(d.get("inside", False))))
        except (KeyError, TypeError, ValueError):
            continue
    if hd.get("border"):
        h.border = _restore(svgedit.BorderParams, hd["border"])
        if h.border.shape not in svgedit.BORDER_SHAPES:
            h.border.shape = "rect"
    h.selection = [seed(pt) for pt in hd.get("selection", [])]
    def guides(lst):
        out = []
        for g in lst or []:
            try:
                out.append((int(g[0]), np.asarray(g[1], float).reshape(-1, 2)))
            except (TypeError, ValueError, IndexError):
                continue
        return out
    h.fills = [svgedit.Fill([seed(pt) for pt in f.get("seeds", [])],
                            _restore(svgedit.HatchParams, f.get("params")),
                            guides=guides(f.get("guides")) or None,
                            perpendicular=bool(f.get("perpendicular", True)))
               for f in hd.get("fills", [])]
    h.guides = guides(hd.get("guides"))
    h.refresh()
    return h

def load(path, output_dir=None):
    """Recrée une Session à partir d'un fichier projet.

    `output_dir` : dossier de sortie à utiliser si celui du projet n'existe pas
    sur cet ordinateur (projet reçu d'un ami, par exemple)."""
    from .pipeline import Result, Session
    path = Path(path)
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as e:
        raise RuntimeError(f"{path.name} n'est pas un projet AAD2027 lisible.") from e
    with z:
        names = set(z.namelist())
        if "project.json" not in names:
            raise RuntimeError(f"{path.name} n'est pas un projet AAD2027.")
        doc = json.loads(z.read("project.json").decode("utf-8"))
        if doc.get("format") not in ("AAD2027", "EATYone"):    # EATYone : ancien nom
            raise RuntimeError(f"{path.name} n'est pas un projet AAD2027.")

        s = Session()
        s.title = str(doc.get("title") or "")
        if s.title:
            # projet : tous ses fichiers sont dans le dossier du fichier projet,
            # même s'il a été déplacé ou copié sur un autre ordinateur
            s.output_dir = path.parent
        else:
            out = Path(doc.get("output_dir") or "")
            if output_dir is not None and (not str(out) or not out.is_dir()):
                out = Path(output_dir)
            s.output_dir = out if str(out) else s.output_dir
        s.params = _restore(config.Params, doc.get("params"))
        s.art = _restore(art.ArtParams, doc.get("art"))
        from .pipeline import ArtPlace
        s.art_place = _restore(ArtPlace, doc.get("art_place"))
        s.art_place.offset = tuple(float(v) for v in (list(s.art_place.offset) + [0, 0])[:2])
        s.art_kind = doc.get("art_kind", "radial")
        s.sketch_zones = [np.asarray(z, float) for z in doc.get("sketch_zones") or []
                          if len(z) >= 3]
        if s.art_kind not in generators.GENERATORS:
            s.art_kind = "radial"
        for k, v in (doc.get("gen") or {}).items():
            if k in s.gen:
                s.gen[k] = _restore(type(s.gen[k]), v)
        s.gcode = _restore(gcode.GcodeParams, doc.get("gcode"))
        s.hatch = _restore(svgedit.HatchParams, doc.get("hatch"))
        s.flow_perpendicular = bool(doc.get("flow_perpendicular", True))
        s.shadow = _restore(svgedit.ShadowParams, doc.get("shadow"))
        s.drip = _restore(svgedit.DripParams, doc.get("drip"))
        s.border = _restore(svgedit.BorderParams, doc.get("border"))
        if s.border.shape not in svgedit.BORDER_SHAPES:
            s.border.shape = "rect"
        svg = doc.get("svg") or {}
        s.svg_placement = svg.get("placement", "fit") if svg.get("placement") in \
            svgedit.PLACEMENTS else "fit"
        s.svg_gap_mm = float(svg.get("gap_mm", 0.0))
        legacy_tf = {"placement": svg.get("placement", "fit"),
                     "rotation": float(svg.get("rotation", 0.0)),
                     "sx": float((svg.get("scale") or [1, 1])[0]),
                     "sy": float((svg.get("scale") or [1, 1])[1])}
        if s.svg_placement == "custom":
            s.svg_placement = "fit"
        ms = doc.get("merge_selection")
        s.merge_selection = (ms[0], dict(ms[1])) if ms else None
        s.image_name = doc.get("image_name") or ""
        s.image_path = Path(doc["image_path"]) if doc.get("image_path") else None
        if s.title and s.image_path is not None and (path.parent / s.image_path.name).exists():
            s.image_path = path.parent / s.image_path.name      # la copie du projet

        if "image.png" in names:
            from PIL import Image
            s.image = np.array(Image.open(io.BytesIO(z.read("image.png"))).convert("RGB"))
            if "original.jpg" in names:
                s.image_original = np.array(Image.open(io.BytesIO(z.read("original.jpg")))
                                            .convert("RGB"))
            else:                                  # projet d'avant le cadrage
                s.image_original = s.image.copy()
            fr = doc.get("image_frame") or {}
            s.image_rotation = float(fr.get("rotation") or 0.0)
            crop = fr.get("crop")
            s.image_crop = tuple(float(v) for v in crop) if crop and len(crop) == 4 else None
            s.image_zoom = float(fr.get("zoom") or 1.0)
            off = fr.get("offset") or [0.0, 0.0]
            s.image_offset = (float(off[0]), float(off[1]))
        if "filtered.npy" in names:
            s.filtered = np.load(io.BytesIO(z.read("filtered.npy")), allow_pickle=False)
        if "cutout.npy" in names:
            s.cutout_raw = np.load(io.BytesIO(z.read("cutout.npy")), allow_pickle=False)

        # sources (SVG ouvert, forme personnalisée) : extraites dans un dossier
        # temporaire, avec leur nom d'origine
        src_dir = Path(tempfile.mkdtemp(prefix="eatyone_"))

        def extract(name) -> Path | None:
            if not name or name not in names or ".." in Path(name).parts:
                return None
            target = src_dir / Path(name).relative_to("sources")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(name))
            return target

        custom = extract(doc.get("art_custom_file"))
        if custom is not None:
            s.art = dataclasses.replace(s.art, custom_path=str(custom))

        drawings = _unpack(z.read("drawings.npz")) if "drawings.npz" in names else {}
        for kind, meta in (doc.get("results") or {}).items():
            if kind not in drawings or kind.startswith("__"):
                continue
            lay = PageLayout(**{f.name: meta["layout"][f.name]
                                for f in dataclasses.fields(PageLayout)
                                if f.name in meta["layout"]})
            s.results[kind] = Result(kind, drawings[kind], lay, lay.to_mm(drawings[kind]),
                                     Path(s.output_dir) / meta.get("svg", f"{kind}.svg"),
                                     meta.get("desc"))

        for kind, desc in (doc.get("vector_parts") or {}).items():
            d = drawings.get(f"__part_{kind}")
            if d is not None:
                s.vector_parts[kind] = (list(d), desc)
        if not s.vector_parts:                  # anciens projets : la vectorisation gardée
            for kind in ("outline", "spiral", "lines", "stipple", "sketch", "streamlines"):
                if kind in s.results:
                    s.vector_parts[kind] = (list(s.results[kind].drawing), s.results[kind].desc)
        s.mix_selection = doc.get("mix_selection") or None
        for k, v in (doc.get("merge_pens") or {}).items():
            if k in s.merge_pens:
                s.merge_pens[k] = min(max(int(v), 1), 8)
        counts = doc.get("merge_pen_counts") or []
        if counts and "merge" in s.results:
            d, i = s.results["merge"].drawing_mm, 0
            for n, c in counts:
                s.merge_pen_layers.append((int(n), list(d[i:i + int(c)])))
                i += int(c)
        nh = int(doc.get("merge_hatch_count") or 0)
        if nh and "merge" in s.results:
            s.merge_hatches = list(s.results["merge"].drawing_mm[:nh])
        sd = doc.get("stl")
        if sd:
            s.stl_view = _restore(stl3d.StlView, sd.get("view"))
            s.stl_fill = _restore(stl3d.StlFill, sd.get("fill"))
            s.stl_shadow = _restore(stl3d.StlShadow, sd.get("shadow"))
            sp = sd.get("split")
            s.stl_split = int(sp) if sp is not None else None
            s.stl_view.offset = tuple(float(v) for v in (list(s.stl_view.offset) + [0, 0])[:2])
            name = Path(sd.get("file") or "").name
            local = path.parent / name if s.title else None
            if local is not None and local.is_file():
                s.stl_path = local                 # la copie dans le dossier du projet
            else:
                s.stl_path = extract(sd.get("file"))
            ed = sd.get("extrude")
            if ed:
                s.stl_extrude = _restore(stl3d.ExtrudeParams, ed.get("params"))
                local = path.parent / Path(ed.get("svg") or "").name if s.title else None
                s.stl_svg = local if local is not None and local.is_file() \
                    else extract(ed.get("svg"))
        hd = doc.get("hatcher")
        if hd:
            s.hatcher = _load_hatcher(s, hd, drawings, extract, legacy_tf)
    s.project_file = path
    return s

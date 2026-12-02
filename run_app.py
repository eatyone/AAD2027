"""Lanceur de l'interface graphique, utilisé par PyInstaller pour fabriquer l'application.

`AAD2027 --selftest` vérifie, sans ouvrir de fenêtre, que l'application
empaquetée sait calculer une spirale, des lignes, un pointillisme, un contour, un
détourage et une création.
"""

import os
import sys

# Application sans console (Windows, macOS) : il n'y a pas de sortie standard,
# un print() ferait planter le programme. On écrit alors dans le vide, ou dans
# le fichier donné par AAD2027_LOG.
for _name in ("stdout", "stderr"):
    if getattr(sys, _name) is None:
        _log = os.environ.get("AAD2027_LOG")
        setattr(sys, _name, open(_log if _log else os.devnull, "a", encoding="utf-8"))


def selftest() -> int:
    import tempfile
    from pathlib import Path

    import numpy as np
    from PIL import Image

    from assistant_artistique.pipeline import Session

    with tempfile.TemporaryDirectory() as tmp:
        y, x = np.mgrid[0:400, 0:300]
        img = (127 + 120 * np.sin(x / 30) * np.cos(y / 40)).astype(np.uint8)
        src = Path(tmp) / "selftest.png"
        Image.fromarray(img).convert("RGB").save(src)
        s = Session(output_dir=Path(tmp) / "out")
        s.open_image(src)
        from assistant_artistique import cutout
        methods = ["grabcut"] + (["ai"] if cutout.ai_available() and cutout.find_model() else [])
        # image avec un sujet net : disque sombre sur fond clair texturé
        disk = (x - 150) ** 2 + (y - 200) ** 2 < 90 ** 2
        subj = np.where(disk, 60, 200 + (img % 40)).astype(np.uint8)
        Image.fromarray(subj).convert("RGB").save(Path(tmp) / "sujet.png")
        c = Session(output_dir=Path(tmp) / "out2")
        c.open_image(Path(tmp) / "sujet.png")
        for m in methods:
            c.params.cutout_method = m
            c.compute_cutout()
            share = c.cutout_alpha().mean() * 100
            assert 10 < share < 40, f"détourage {m} : sujet {share:.0f} %"
            print(f"ok  détourage {m:<8} sujet {share:.0f} % (attendu ≈ 21 %)")
        c.make_outline()
        c.make_art()
        r = c.merge_layers("background")
        assert r.svg_path.name == "sujet_fusion.svg"
        assert c.results["art_cut"].svg_path.name == "sujet_creation_apres_booleen.svg"
        for kind, path, st in c.make_gcode():
            text = path.read_text(encoding="utf-8")
            assert "G21" in text and "M3 S500" in text and "M5" in text
            print(f"ok  GCODE {path.name:<36} {st.summary()}")
        assert r.drawing
        print(f"ok  assemblage création + contour (autour du sujet) {len(r.drawing)} tracés")
        s.params.stipple_points = 300
        for fn in (s.make_spiral, s.make_lines, s.make_stipple, s.make_outline):
            r = fn()
            assert r.svg_path.exists() and r.drawing
            assert r.svg_path.name == "selftest_vectorisation.svg"
            print(f"ok  {fn.__name__:<14} -> {r.svg_path.parent.name}/{r.svg_path.name}")
        from assistant_artistique import generators as G
        a = Session(output_dir=Path(tmp) / "art")
        for kind, name in (("radial", "Organique"), ("radial", "Squircles"),
                           ("spiro", "Dentelle"), ("lissajous", "Tissage"),
                           ("harmono", "Classique"), ("flow", "Vent")):
            a.set_art(kind, G.preset(kind, name))
            r = a.make_art()
            assert G.params_from_svg(r.svg_path) == (kind, a.art_params)
            print(f"ok  création {G.GENERATORS[kind].label:<20} {name:<12} {len(r.drawing)} tracés")
        svg = Path(tmp) / "formes.svg"
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="80mm" '
                       'viewBox="0 0 100 80"><rect x="10" y="10" width="50" height="40" '
                       'fill="none" stroke="black"/><circle cx="60" cy="45" r="25" '
                       'fill="none" stroke="black"/></svg>', encoding="utf-8")
        hs = Session(output_dir=Path(tmp) / "hach")
        hs.open_svg(svg)
        hs.hatcher.toggle(*hs.hatcher.to_page((20, 20)))
        r = hs.hatch_selection()
        assert hs.hatcher.hatches() and r.svg_path.exists()
        print(f"ok  hachures SVG {len(hs.hatcher.hatches())} traits -> {r.svg_path.name}")
        r = hs.transform_svg(rotation=30, width_mm=80)
        assert abs(hs.hatcher.dims_mm[0] - 80) < 1e-6 and hs.hatcher.hatches()
        print(f"ok  édition SVG : rotation 30°, {hs.hatcher.dims_mm[0]:.0f} × "
              f"{hs.hatcher.dims_mm[1]:.0f} mm")
        hh = hs.hatcher
        for pid in hh.polygon_ids()[:2]:
            hh.poly_selection.append(pid)
        hs.union_selection()
        hs.shadow_selection()
        assert hh.shadows and hh.shadow_lines
        hs.add_svg(hh.path)
        hs.transform_svg(translate=(20, 30))
        assert len(hh.objects) == 2
        print(f"ok  2 SVG dans un document, déplacement -> {hh.stem}")
        hs.border_svg()
        hs.set_orientation("landscape")
        assert hh.border_lines and hh.page_mm == (420, 297)
        print("ok  bordure + feuille en paysage")
        print(f"ok  union + ombre : {len(hh.source)} contours, {len(hh.shadow_lines)} trait(s) "
              f"d'ombre")
        pf = hs.save_project(Path(tmp) / "projet.AAD")
        back = Session.load_project(pf)
        assert back.hatcher is not None and len(back.hatcher.objects) == 2
        assert abs(back.hatcher.dims_mm[0] - hh.dims_mm[0]) < 1e-3
        assert len(back.hatcher.hatches()) == len(hs.hatcher.hatches())
        out = hs.export_svgs(Path(tmp) / "export")
        gc = hs.export_gcodes(Path(tmp) / "export")
        assert all(p.exists() for p in out) and gc
        print(f"ok  projet {pf.name} rouvert, export {len(out)} SVG + {len(gc)} GCODE")

        from assistant_artistique import stl3d
        ps = Session.create_project(Path(tmp) / "projets", "Essai")
        ps.open_image(src)
        ps.frame_image(rotation=15.0, zoom=0.8, offset=(5.0, 0.0))
        assert (ps.output_dir / src.name).exists()
        stl = Path(tmp) / "cube.stl"
        stl3d.write_stl(stl, stl3d.box_tris(0, 0, 0, 30, 30, 30))
        ps.open_stl(stl)
        r = ps.export_stl()
        assert r.svg_path.parent == ps.output_dir and len(r.drawing) >= 1
        print(f"ok  projet « Essai » : image copiée et cadrée, STL -> {r.svg_path.name}")
    print("selftest réussi")
    return 0


def selftest_safe() -> int:
    """selftest(), avec l'erreur complète écrite dans le journal si ça casse."""
    try:
        return selftest()
    except BaseException:                      # noqa: BLE001 — on veut tout voir
        import traceback
        print("selftest ÉCHOUÉ :")
        traceback.print_exc(file=sys.stdout)
        sys.stdout.flush()
        return 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest_safe())
    from assistant_artistique.gui import main
    sys.exit(main())

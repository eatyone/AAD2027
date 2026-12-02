import math
import numpy as np
import pytest
from PIL import Image, ImageDraw

from assistant_artistique import imaging, plotter, spiral, svg_io, tracing
from assistant_artistique.config import FRAME, PAPER_FORMATS, Params, PlotterConfig
from assistant_artistique.layout import compute_layout, image_rect
from assistant_artistique.geometry import resample_uniform
from assistant_artistique.pipeline import Session


def make_test_image(path, size=(1200, 800)):
    img = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(img)
    w, h = size
    for x in range(w // 2):
        v = int(255 * x / (w // 2))
        d.line([(x, 0), (x, h // 2)], fill=(v, v, v))
    d.ellipse([w * 0.55, h * 0.1, w * 0.9, h * 0.6], fill=(40, 40, 40))
    d.rectangle([w * 0.1, h * 0.6, w * 0.4, h * 0.9], fill=(120, 0, 0))
    d.rectangle([w * 0.2, h * 0.7, w * 0.3, h * 0.8], fill="white")  # un trou
    img.save(path)
    return path


def test_posterize_matches_processing():
    v = np.arange(256, dtype=np.uint8).reshape(1, -1, 1).repeat(3, axis=2)
    out = imaging.posterize(v, 2)[0, :, 0]
    assert set(out[:128]) == {0} and set(out[128:]) == {255}
    out4 = imaging.posterize(v, 4)[0, :, 0]
    assert sorted(set(out4)) == [0, 85, 170, 255]


def test_gray_formula():
    px = np.array([[[255, 0, 0], [0, 255, 0], [0, 0, 255], [255, 255, 255]]], np.uint8)
    g = imaging.gray(px)[0, :, 0]
    assert list(g) == [(77 * 255) >> 8, (151 * 255) >> 8, (28 * 255) >> 8, 255]


def test_blur_zero_is_identity_and_blur_smooths():
    img = np.zeros((20, 20, 3), np.uint8)
    img[10, 10] = 255
    assert np.array_equal(imaging.blur(img, 0), img)
    b = imaging.blur(img, 1)
    assert b[10, 10, 0] < 255 and b[10, 11, 0] > 0


def test_load_rotates_landscape_and_resizes(tmp_path):
    p = make_test_image(tmp_path / "t.png", (1200, 800))
    img = imaging.load_image(p)
    assert img.shape == (900, 600, 3)
    # rotation horaire : le haut de l'image (dégradé) se retrouve à droite
    # (le coin haut-gauche, noir, passe en haut à droite)
    assert img[:20, -20:].mean() < 60
    assert img[:20, :20].mean() > 200


def test_square_resize():
    assert imaging.redim(Image.new("RGB", (1000, 1000))).size == (800, 800)
    assert imaging.redim(Image.new("RGB", (500, 500))).size == (900, 900)


def test_spiral_white_image_is_empty():
    img = np.full((900, 600, 3), 255, np.uint8)
    assert spiral.norvegian(img) == []


def test_spiral_dark_image_in_frame():
    img = np.full((900, 600, 3), 30, np.uint8)
    d = spiral.norvegian(img, distance=5, amplitude=5)
    pts = np.vstack(d)
    assert len(pts) > 10000
    assert pts[:, 0].min() > 100 and pts[:, 0].max() < 800   # centré, w = 600
    assert pts[:, 1].min() > -10 and pts[:, 1].max() < FRAME + 10


def test_tracing_square_with_hole():
    img = np.full((200, 200, 3), 255, np.uint8)
    img[50:150, 50:150] = 0
    img[90:110, 90:110] = 255
    d = tracing.trace_image(img, frame=200)
    # noir : extérieur + trou ; blanc : bord extérieur + trou du carré + petit carré
    assert len(d) >= 4
    for poly in d:
        assert np.allclose(poly[0], poly[-1])     # contours fermés


def test_resample_uniform_spacing():
    line = np.array([[0.0, 0.0], [100.0, 0.0]])
    r = resample_uniform(line, 10)
    assert len(r) == 11
    assert np.allclose(np.diff(r[:, 0]), 10)


def test_svg_roundtrip(tmp_path):
    poly = np.column_stack([np.linspace(0, 500, 2500), np.linspace(0, 100, 2500)])
    path = svg_io.write_svg(tmp_path / "a.svg", [poly])
    back = svg_io.read_svg(path)
    assert len(back) == 3                    # découpé par blocs de 1000 sommets
    joined = np.vstack([back[0], *[b[1:] for b in back[1:]]])
    assert np.allclose(joined, poly, atol=1e-2)


def test_plotter_commands():
    cfg = PlotterConfig()
    # feuille A4 (210 mm) centrée sur 500 mm : coin haut-gauche en (145, 225)
    cmds = plotter.drawing_to_commands([np.array([[0.0, 0.0], [210.0, 297.0]])], 210, cfg)
    assert cmds[:3] == ["C14,END", "C14,END", "C09,581,580,END"]
    assert cmds[3] == "C14,END" and cmds[5] == "C13,END" and cmds[-1] == "C14,END"
    l1 = int(np.hypot(145, 225) * 2)
    l2 = int(np.hypot(500 - 145, 225) * 2)
    assert cmds[4] == f"C17,{l1},{l2},2,END"


def test_paper_too_wide_for_machine():
    with pytest.raises(ValueError):
        plotter.paper_origin(600, PlotterConfig())


@pytest.mark.parametrize("paper", list(PAPER_FORMATS))
def test_layout_fits_paper(paper):
    lay = compute_layout(image_rect((900, 600)), paper, 10)
    pw, ph = PAPER_FORMATS[paper]
    x, y, w, h = lay.image_rect_mm
    assert x >= 10 - 1e-9 and y >= 10 - 1e-9
    assert x + w <= pw - 10 + 1e-9 and y + h <= ph - 10 + 1e-9
    assert np.isclose(x, pw - x - w) and np.isclose(y, ph - y - h)   # centré
    # un point du coin de l'image tombe sur le coin du rectangle
    corner = lay.to_mm([np.array([[150.0, 0.0]])])[0][0]
    assert np.allclose(corner, [x, y])


def test_wave_defaults_match_original_zigzag():
    """Avec les réglages neutres, chaque sommet suit la formule d'origine."""
    img = np.full((300, 300, 3), 0, np.uint8)
    d = spiral.norvegian(img, 5, 5, frame=300)
    runs = spiral.spiral_runs(img, 5, 5)
    r0 = runs[0]
    assert len(d[0]) == 2 * len(r0.b)
    # noir -> b = distance * amplitude = 25 ; sommet ext. à r + 25/5
    x = (r0.r_a[0] + 5) * np.cos(r0.theta_a[0]) + 150
    assert np.isclose(d[0][0, 0], x)


def wave_height(poly, cx=150, cy=150):
    r = np.hypot(poly[:, 0] - cx, poly[:, 1] - cy)
    return np.abs(np.diff(r)).mean()


def test_rounding_keeps_peaks():
    img = np.zeros((300, 300, 3), np.uint8)
    sharp = spiral.norvegian(img, 5, 5, wave_width=6, frame=300)[0]
    soft = spiral.norvegian(img, 5, 5, wave_width=6, rounding=1, frame=300)[0]
    assert len(soft) > len(sharp)
    for pt in sharp[::40]:
        assert np.min(np.hypot(*(soft - pt).T)) < 1e-6


def test_wave_width_reduces_wave_count():
    img = np.zeros((300, 300, 3), np.uint8)
    n1 = sum(len(p) for p in spiral.norvegian(img, 5, 5, frame=300))
    n4 = sum(len(p) for p in spiral.norvegian(img, 5, 5, wave_width=4, frame=300))
    assert 3 < n1 / n4 < 5


def test_flatten_attenuates():
    img = np.zeros((300, 300, 3), np.uint8)
    full = spiral.norvegian(img, 5, 5, frame=300)[0]
    half = spiral.norvegian(img, 5, 5, flatten=0.5, frame=300)[0]
    flat = spiral.norvegian(img, 5, 5, flatten=1, frame=300)[0]
    # hauteur crête-à-crête : 2 * 25/5 + pas radial ; aplatie = pas radial seul
    assert wave_height(flat) < 0.1
    assert np.isclose(wave_height(half) - wave_height(flat),
                      (wave_height(full) - wave_height(flat)) / 2, rtol=0.05)


def test_smoothing_softens_amplitude_steps():
    b = np.r_[np.zeros(200), np.full(200, 25.0)]
    s = spiral.shape_amplitude(b, sigma_samples=10, flatten=0)
    assert np.abs(np.diff(s)).max() < 2          # plus de saut brutal
    assert np.isclose(s[0], 0, atol=1e-6) and np.isclose(s[-1], 25)
    assert len(spiral.shape_amplitude(np.ones(3), 10, 0)) == 3   # trait très court


def test_svg_in_mm(tmp_path):
    path = svg_io.write_svg(tmp_path / "a.svg", [np.array([[0, 0], [10, 10]])],
                            width=210, height=297, unit="mm")
    txt = path.read_text()
    assert 'width="210mm" height="297mm" viewBox="0 0 210 297"' in txt


def test_session_full_flow(tmp_path):
    p = make_test_image(tmp_path / "photo.png")
    s = Session(output_dir=tmp_path / "out")
    s.open_image(p)
    s.params.posterize = 4
    s.params.rounding = 50
    s.params.smoothing = 5
    s.params.paper = "A4"
    spi = s.make_spiral()
    cre = s.make_art()
    mer = s.merge_layers(boolean_op="none")
    for r in (spi, cre, mer):
        assert r.svg_path.exists() and r.drawing
    assert len(mer.drawing) == len(spi.drawing_mm) + len(cre.drawing_mm)
    # un dossier au nom de l'image, uniquement des SVG
    folder = tmp_path / "out" / "photo"
    assert [f.name for f in (tmp_path / "out").iterdir()] == ["photo"]
    assert {f.name for f in folder.iterdir()} == {
        "photo_vectorisation.svg", "photo_creation.svg", "photo_fusion.svg",
        "photo_creation_apres_booleen.svg"}
    assert 'width="210mm"' in mer.svg_path.read_text()[:400]
    # changement de format : les fichiers sont réécrits sans recalcul de la vectorisation
    s.params.paper = "A2"
    s.reexport()
    assert 'width="420mm"' in mer.svg_path.read_text()[:400]
    assert s.results["spiral"].drawing is spi.drawing


def test_merge_requires_both(tmp_path):
    s = Session(output_dir=tmp_path)
    s.image = np.zeros((10, 10, 3), np.uint8)
    with pytest.raises(RuntimeError):
        s.merge_layers()


# ------------------------------------------------------------------ lignes
from assistant_artistique import lines  # noqa: E402


@pytest.mark.parametrize("angle", [0, 30, 90, 135])
def test_lines_follow_angle(angle):
    img = np.zeros((300, 300, 3), np.uint8)
    d = lines.wave_lines(img, 10, 0, angle=angle, frame=300)    # amplitude 0 : droites
    poly = max(d, key=len)
    v = poly[-1] - poly[0]
    direction = np.degrees(np.arctan2(-v[1], v[0])) % 180
    assert np.isclose(direction, angle % 180, atol=0.5)


def test_lines_spacing_and_coverage():
    img = np.zeros((300, 300, 3), np.uint8)
    d = lines.wave_lines(img, 10, 0, angle=0, frame=300)
    ys = sorted(round(p[:, 1].mean(), 3) for p in d)
    assert np.allclose(np.diff(ys), 10)
    assert ys[0] <= 10 and ys[-1] >= 290
    # aller-retour : deux lignes voisines vont en sens inverse
    by_y = sorted(d, key=lambda p: p[:, 1].mean())
    assert (by_y[0][-1, 0] - by_y[0][0, 0]) * (by_y[1][-1, 0] - by_y[1][0, 0]) < 0


def test_lines_amplitude_follows_darkness():
    img = np.full((300, 300, 3), 255, np.uint8)
    img[:, :150] = 0                         # moitié gauche noire, droite blanche = masque
    d = lines.wave_lines(img, 10, 5, angle=0, frame=300)
    pts = np.vstack(d)
    assert pts[:, 0].max() < 152             # rien dans le blanc
    p = max(d, key=len)
    assert np.ptp(p[:, 1]) > 9               # vagues hautes (2 × 50/10)


def test_lines_wave_controls():
    img = np.zeros((300, 300, 3), np.uint8)
    base = lines.wave_lines(img, 10, 5, frame=300)
    flat = lines.wave_lines(img, 10, 5, flatten=1, frame=300)
    assert all(np.ptp(p[:, 1]) < 1e-6 for p in flat)
    wide = lines.wave_lines(img, 10, 5, wave_width=4, frame=300)
    assert 3 < sum(map(len, base)) / sum(map(len, wide)) < 5
    rnd = lines.wave_lines(img, 10, 5, wave_width=4, rounding=1, frame=300)
    assert sum(map(len, rnd)) > sum(map(len, wide))


def test_merge_uses_last_vectorisation_only(tmp_path):
    p = make_test_image(tmp_path / "photo.png")
    s = Session(output_dir=tmp_path / "out")
    s.open_image(p)
    s.make_spiral()
    s.make_outline()
    lin = s.make_lines()                       # la dernière : elle remplace les autres
    assert s.last_vector == "lines"
    assert not {"spiral", "outline"} & set(s.results)
    assert lin.svg_path.name == "photo_vectorisation.svg"
    cre = s.make_art()
    mer = s.merge_layers(boolean_op="none")
    assert len(mer.drawing) == len(lin.drawing_mm) + len(cre.drawing_mm)


# ------------------------------------------------------- réglages d'image
def test_adjust_neutral_is_identity():
    img = np.random.default_rng(0).integers(0, 256, (20, 20, 3), dtype=np.uint8)
    assert imaging.adjust(img) is img
    assert np.array_equal(imaging.adjustment_lut(), np.arange(256))


def test_adjust_effects():
    lut = imaging.adjustment_lut
    assert lut(brightness=50)[100] == 164 and lut(brightness=-100)[100] == 0
    assert set(lut(contrast=-100)) == {128}                  # gris uniforme
    assert lut(contrast=50)[200] > 200 and lut(contrast=50)[50] < 50
    # +1 IL = deux fois plus de lumière (en linéaire) ; 0 et 255 restent fixes aux bornes
    v = 100 / 255
    lin = ((v + 0.055) / 1.055) ** 2.4
    out = lut(exposure=1)[100] / 255
    out_lin = ((out + 0.055) / 1.055) ** 2.4
    assert np.isclose(out_lin, 2 * lin, rtol=0.02)
    assert lut(exposure=-3)[0] == 0 and lut(exposure=3)[255] == 255
    assert all(np.diff(lut(exposure=1.5, contrast=30, brightness=10).astype(int)) >= 0)


def test_adjustments_feed_processing(tmp_path):
    p = make_test_image(tmp_path / "photo.png")
    s = Session(output_dir=tmp_path / "out")
    s.open_image(p)
    n_normal = sum(map(len, s.make_spiral().drawing))
    s.params.exposure = 2.0                     # image plus claire : plus de blanc masqué
    n_bright = sum(map(len, s.make_spiral().drawing))
    assert n_bright < n_normal
    s.reset()
    assert s.params.exposure == 0 and s.params.brightness == 0


# ------------------------------------------------------- épaisseur du trait
def test_pen_width_in_svg_and_rewrite(tmp_path):
    p = make_test_image(tmp_path / "photo.png")
    s = Session(output_dir=tmp_path / "out")
    s.open_image(p)
    s.params.pen_width_mm = 2.5
    r = s.make_lines()
    assert 'stroke-width="2.5"' in r.svg_path.read_text()
    s.params.pen_width_mm = 12
    s.rewrite_svgs()
    assert 'stroke-width="12"' in r.svg_path.read_text()
    assert not list((tmp_path / "out").rglob("*.txt"))   # plus aucun fichier TXT
    s.params.pen_width_mm = 40                            # hors limites : ramené à 15
    assert s.pen_width == 15


def test_save_as(tmp_path):
    p = make_test_image(tmp_path / "photo.png")
    s = Session(output_dir=tmp_path / "out")
    s.open_image(p)
    s.make_outline()
    svg = s.save_as("outline", tmp_path / "ailleurs" / "mon dessin")
    assert svg.name == "mon dessin.svg"
    assert svg.read_text() == (tmp_path / "out" / "photo" / "photo_vectorisation.svg").read_text()
    assert not list(tmp_path.rglob("*.txt"))
    png = s.save_image_as(tmp_path / "img")
    assert png.suffix == ".png" and png.exists()


# ------------------------------------------------------- pointillisme
from assistant_artistique import stipple  # noqa: E402


def gradient(h=300, w=200):
    g = np.tile(np.linspace(255, 0, w, dtype=np.float64), (h, 1)).astype(np.uint8)
    return np.stack([g, g, g], axis=-1)


def test_stipple_density_and_size_follow_darkness():
    st = stipple.stipple(gradient(), n_points=800, iterations=15, r_min=1, r_max=4)
    x = st.centers[:, 0]
    left, right = x < 100, x >= 100          # gauche clair, droite sombre
    assert right.sum() > 2 * left.sum()
    assert st.radii[right].mean() > st.radii[left].mean()


def test_stipple_white_is_empty_and_no_overlap():
    img = gradient()
    img[:, :60] = 255                        # bande blanche
    st = stipple.stipple(img, n_points=600, iterations=15, r_min=1, r_max=6,
                         no_overlap=True, gap=0.5)
    assert (st.centers[:, 0] < 58).sum() == 0
    from scipy.spatial import cKDTree
    d, j = cKDTree(st.centers).query(st.centers, k=2)
    assert np.all(st.radii + st.radii[j[:, 1]] + 0.5 <= d[:, 1] + 1e-6)


def test_hatched_circles_stay_inside_and_single_stroke():
    st = stipple.Stipples(np.array([[50.0, 50.0], [80.0, 50.0]]), np.array([6.0, 10.0]),
                          np.array([0.5, 1.0]))
    d = stipple.stipple_drawing(st, fill="hatched", hatch_spacing=1.5, hatch_angle=30)
    assert len(d) == 2                       # un trait par cercle
    for poly in d:
        c, r = min([((50, 50), 6), ((80, 50), 10)],
                   key=lambda cr: np.hypot(*(poly.mean(axis=0) - cr[0])))
        assert np.hypot(*(poly - c).T).max() <= r + 1e-6
        assert len(poly) > 2 * np.pi * r     # contour + hachures
    empty = stipple.stipple_drawing(st, fill="empty")
    for poly in empty:
        assert np.allclose(poly[0], poly[-1])


def test_session_stipple_in_mm(tmp_path):
    p = make_test_image(tmp_path / "photo.png")
    s = Session(output_dir=tmp_path / "out")
    s.open_image(p)
    s.params.stipple_points = 500
    s.params.stipple_rmax = 2.0
    s.params.stipple_fill = "hatched"
    r = s.make_stipple()
    assert (tmp_path / "out" / "photo" / "photo_vectorisation.svg").exists()
    # aucun cercle ne dépasse 2 mm de rayon sur la feuille
    radii = [np.ptp(poly[:, 0]) / 2 for poly in r.drawing_mm]
    assert max(radii) <= 2.0 + 1e-6
    cre = s.make_art()
    assert len(s.merge_layers(boolean_op="none").drawing) == len(r.drawing) + len(cre.drawing_mm)


@pytest.mark.parametrize("shape,sides", [("square", 4), ("triangle", 3)])
def test_polygon_shapes(shape, sides):
    st = stipple.Stipples(np.array([[50.0, 50.0]]), np.array([10.0]), np.array([1.0]))
    empty = stipple.stipple_drawing(st, fill="empty", shape=shape, rotation=0)[0]
    assert len(empty) == sides + 1 and np.allclose(empty[0], empty[-1])
    assert np.allclose(np.hypot(*(empty - 50).T), 10)          # sommets sur le cercle
    if shape == "triangle":                                     # pointe en haut
        assert np.isclose(empty[:, 1].min(), 40)
    else:                                                       # carré posé à plat
        assert np.allclose(sorted(set(np.round(empty[:, 1], 6))), [50 - 10 / 2 ** .5, 50 + 10 / 2 ** .5])
    hat = stipple.stipple_drawing(st, fill="hatched", hatch_spacing=1.0, hatch_angle=30,
                                  pen=1.0, shape=shape)[0]
    assert len(hat) > sides + 5                                 # contour + hachures, un trait
    # les hachures restent dans le polygone (à une demi-épaisseur près du bord)
    verts = empty[:-1]
    for q in hat[sides + 1:]:
        # point à l'intérieur du polygone convexe : du même côté de chaque bord
        cross = []
        for k in range(sides):
            e, v = verts[(k + 1) % sides] - verts[k], q - verts[k]
            cross.append(e[0] * v[1] - e[1] * v[0])
        assert all(c <= 1e-6 for c in cross) or all(c >= -1e-6 for c in cross)


def test_random_rotation_is_reproducible():
    st = stipple.stipple(gradient(), n_points=200, iterations=5, r_min=1, r_max=3)
    a = stipple.stipple_drawing(st, shape="triangle", random_rotation=True)
    b = stipple.stipple_drawing(st, shape="triangle", random_rotation=True)
    c = stipple.stipple_drawing(st, shape="triangle", rotation=0)
    assert all(np.allclose(x, y) for x, y in zip(a, b))
    assert not all(np.allclose(x, y) for x, y in zip(a, c))


# ------------------------------------------------------------ détourage
from assistant_artistique import cutout  # noqa: E402


def subject_on_background(h=300, w=240):
    """Disque rouge sur un fond vert texturé."""
    rng = np.random.default_rng(1)
    img = np.zeros((h, w, 3), np.uint8)
    img[..., 1] = 140 + rng.integers(0, 30, (h, w))
    yy, xx = np.mgrid[0:h, 0:w]
    disk = (xx - w / 2) ** 2 + (yy - h / 2) ** 2 < 70 ** 2
    img[disk] = (200, 40, 40)
    return img, disk


def test_grabcut_finds_subject():
    img, disk = subject_on_background()
    alpha = cutout.finish_mask(cutout.mask_grabcut(img), cutout.Finish(feather=0))
    inter = ((alpha > 0.5) & disk).sum() / disk.sum()
    outside = ((alpha > 0.5) & ~disk).sum() / (~disk).sum()
    assert inter > 0.95 and outside < 0.03


def test_finish_options():
    raw = np.zeros((100, 100), np.float32)
    raw[20:60, 20:60] = 1.0
    raw[30:40, 30:40] = 0.0                 # trou
    raw[80:84, 80:84] = 1.0                 # petit objet
    raw[70:95, 5:30] = 0.9                  # second objet
    f = cutout.finish_mask
    assert f(raw, cutout.Finish(feather=0, fill_holes=True))[35, 35] == 1
    assert f(raw, cutout.Finish(feather=0, fill_holes=False))[35, 35] == 0
    assert f(raw, cutout.Finish(feather=0, min_area=0.005))[82, 82] == 0   # 16 px < 50
    only = f(raw, cutout.Finish(feather=0, keep_largest=True))
    assert only[80, 15] == 0 and only[25, 25] == 1
    assert f(raw, cutout.Finish(feather=0, threshold=0.95))[80, 15] == 0
    grown = f(raw, cutout.Finish(feather=0, grow=3)).sum()
    assert grown > f(raw, cutout.Finish(feather=0)).sum() > f(raw, cutout.Finish(feather=0, grow=-3)).sum()


def test_on_white_background_is_pure_white():
    img = np.full((10, 10, 3), 40, np.uint8)
    alpha = np.zeros((10, 10), np.float32)
    alpha[3:7, 3:7] = 1
    out = cutout.on_white(img, alpha)
    assert (out[0, 0] == 255).all() and (out[5, 5] == 40).all()


def test_session_cutout_whitens_and_feeds_processing(tmp_path):
    img, disk = subject_on_background()
    from PIL import Image as PILImage
    PILImage.fromarray(img).save(tmp_path / "sujet.png")
    s = Session(output_dir=tmp_path / "out")
    s.open_image(tmp_path / "sujet.png")
    n_before = sum(map(len, s.make_spiral().drawing))
    s.params.cutout_method = "grabcut"
    s.compute_cutout()
    adj = s.adjusted_image()
    assert (adj[5, 5] == 255).all()                      # coin : fond blanc
    n_after = sum(map(len, s.make_spiral().drawing))
    assert n_after < n_before * 0.6                      # le fond n'est plus tracé
    s.reset()
    assert not s.params.cutout_enabled and s.cutout_raw is not None


@pytest.mark.skipif(cutout.find_model() is None or not cutout.ai_available(),
                    reason="modèle IA absent")
def test_ai_cutout_runs():
    img, disk = subject_on_background()
    raw = cutout.mask_ai(img)
    assert raw.shape == disk.shape and 0 <= raw.min() and raw.max() <= 1


# ------------------------------------------------------------- création
from assistant_artistique import art  # noqa: E402


def test_formulas_syntax_and_safety():
    f = art.compile_formula
    fn = art._functions(np.random.default_rng(0))
    v = dict(i=2.0, n=10.0, t=0.2, w=800.0, h=1000.0, pi=np.pi, e=np.e, tau=0.0, phi=0.0)
    assert f("i+i*7")(v, fn) == 16
    assert f("2^3")(v, fn) == 8
    assert np.isclose(f("30log(7i)")(v, fn), 30 * np.log(14))
    assert f("(i+1)(i+2)")(v, fn) == 12 and f("log10(100)")(v, fn) == 2
    assert f("1e3")(v, fn) == 1000
    assert np.isnan(f("log(0)")(v, fn)) and np.isnan(f("9^9^9")(v, fn))
    for bad in ("__import__('os')", "().__class__", "open('x')", "i.real", "[1]", "foo(1)", ""):
        with pytest.raises(art.FormulaError):
            f(bad)


def test_art_generate_presets_and_reproducible():
    for name in art.PRESETS:
        d, (w, h) = art.generate(art.preset(name), (297, 420))
        assert d, name
        pts = np.vstack(d)
        assert pts[:, 0].min() >= -1e-6 and pts[:, 0].max() <= w + 1e-6     # rogné
        assert pts[:, 1].min() >= -1e-6 and pts[:, 1].max() <= h + 1e-6
    p = art.preset("Organique")
    a, _ = art.generate(p, (297, 420))
    b, _ = art.generate(p, (297, 420))
    assert all(np.allclose(x, y) for x, y in zip(a, b))
    p.seed = 8
    c, _ = art.generate(p, (297, 420))
    same = len(a) == len(c) and all(x.shape == y.shape and np.allclose(x, y) for x, y in zip(a, c))
    assert not same


def test_art_shapes_geometry():
    p = art.ArtParams(quantity=1, sides=4, curve="linear", scale="100", rotation="0",
                      min_radius=0, clip=False)
    d, (w, h) = art.generate(p, (200, 200))
    poly = d[0]
    assert len(poly) == 5 and np.allclose(poly[0], poly[-1])          # carré fermé
    assert np.allclose(np.hypot(poly[:, 0] - w / 2, poly[:, 1] - h / 2), 100)
    p.arc_extent = 180
    d, _ = art.generate(p, (200, 200))
    assert not np.allclose(d[0][0], d[0][-1])                          # arc ouvert
    for curve in art.CURVES:
        p.curve, p.arc_extent = curve, 360
        d, _ = art.generate(p, (200, 200))
        assert len(d[0]) >= 5


def test_clip_to_rect_exact_border():
    line = np.array([[-50.0, 50.0], [150.0, 50.0]])
    out = art.clip_to_rect([line], 100, 100)
    assert len(out) == 1 and np.allclose(out[0], [[0, 50], [100, 50]])


def test_session_art_svg_desc_roundtrip(tmp_path):
    s = Session(output_dir=tmp_path)
    s.art = art.preset("Coquillage")
    r = s.make_art()
    assert r.svg_path.name == "creation_creation.svg" and r.svg_path.parent.name == "creation"
    assert art.params_from_svg(r.svg_path) == s.art
    s.params.paper = "A5"
    rr = s.reexport()
    assert rr[0].layout.paper == "A5" and 'width="148mm"' in r.svg_path.read_text()[:400]


# ------------------------------------------------- squircle, SVG perso, générateurs
from assistant_artistique import generators as G  # noqa: E402


def test_squircle_rounds_corners_inside_polygon():
    sq = art.ArtParams(quantity=1, sides=4, curve="squircle", corner_radius=1.0,
                       corner_smoothing=0.5, scale="100", rotation="0", min_radius=0, clip=False)
    d, (w, h) = art.generate(sq, (200, 200))
    poly = d[0] - (w / 2, h / 2)
    r = np.hypot(*poly.T)
    assert np.allclose(poly[0], poly[-1], atol=1e-6)            # fermé
    assert r.max() < 100 - 5                                     # les sommets sont arrondis
    sq.corner_radius = 0
    d0, _ = art.generate(sq, (200, 200))
    assert len(d0[0]) == 5                                       # rayon 0 = carré


def test_custom_svg_shape(tmp_path):
    svg = tmp_path / "f.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0 L10 0 L10 20 Z"/>'
                   '<path d="M40 40 L50 50"/></svg>')
    d, n = art.load_custom_svg(svg)
    shape = art.custom_shape(d)
    assert len(shape) == 2 and np.isclose(max(np.hypot(*p.T).max() for p in shape), 1, atol=1e-3)
    p = art.ArtParams(shape_source="custom", custom_path=d, quantity=3, scale="50*(i+1)",
                      rotation="0", min_radius=0, clip=False)
    out, (w, h) = art.generate(p, (200, 200))
    assert len(out) == 6                                         # 3 formes × 2 sous-tracés
    assert np.isclose(max(np.hypot(*(q - (w / 2, h / 2)).T).max() for q in out[-2:]), 150, rtol=1e-3)
    p.custom_path = ""
    with pytest.raises(ValueError):
        art.generate(p, (200, 200))


@pytest.mark.parametrize("kind", [k for k in G.GENERATORS if k != "radial"])
def test_generators_presets_fit_page_and_roundtrip(kind, tmp_path):
    for name in G.GENERATORS[kind].presets:
        d, (w, h) = G.generate(kind, G.preset(kind, name), (297, 420))
        assert d, (kind, name)
        pts = np.vstack(d)
        assert pts.min() >= -1e-6 and pts[:, 0].max() <= w + 1e-6 and pts[:, 1].max() <= h + 1e-6
    prm = G.surprise(kind, 5)
    assert G.surprise(kind, 5) == prm                            # reproductible
    k2, p2 = G.params_from_desc(G.describe(kind, prm))
    assert k2 == kind and p2 == prm


def test_spiro_closes_and_counts_lobes():
    p = G.SpiroParams(ring=100, wheel=30, pen=60, size=1)
    d = G.spiro(p, 800, 800)
    assert np.allclose(d[0][0], d[0][-1], atol=1e-6)            # courbe refermée
    r = np.hypot(*(d[0][:-1] - 400).T)                          # courbe fermée : on boucle
    peaks = ((r > np.roll(r, 1)) & (r >= np.roll(r, -1))).sum()
    assert peaks == 10                                           # R / pgcd(R, r) boucles


def test_flow_field_respects_separation():
    p = G.FlowParams(lines=400, steps=80, separation=6.0, seed=3)
    d = G.flow_field(p, 400, 400)
    assert len(d) > 20
    from scipy.spatial import cKDTree
    owner = np.concatenate([np.full(len(q), k) for k, q in enumerate(d)])
    pts = np.vstack(d)
    tree = cKDTree(pts)
    close = tree.query_pairs(1.0, output_type="ndarray")
    other = close[owner[close[:, 0]] != owner[close[:, 1]]]
    assert len(other) / len(pts) < 0.01                          # quasi aucune ligne collée


def test_session_switches_generator_and_reloads(tmp_path):
    s = Session(output_dir=tmp_path)
    s.set_art("lissajous", G.preset("lissajous", "Tissage"))
    r = s.make_art()
    kind, prm = G.params_from_svg(r.svg_path)
    assert kind == "lissajous" and prm == s.gen["lissajous"]
    s.art_kind = "radial"
    assert G.params_from_svg(s.make_art().svg_path)[0] == "radial"


# ------------------------------------------------------------- assemblage
def test_merge_creation_with_vectorisation_and_masks(tmp_path):
    img, disk = subject_on_background()
    from PIL import Image as PILImage
    PILImage.fromarray(img).save(tmp_path / "sujet.png")
    s = Session(output_dir=tmp_path / "out")
    s.open_image(tmp_path / "sujet.png")
    s.params.cutout_method = "grabcut"
    s.compute_cutout()
    vec = s.make_outline()
    s.set_art("flow", G.preset("flow", "Vent"))
    cre = s.make_art()
    n_art = sum(map(len, cre.drawing_mm))

    full = s.merge_layers(boolean_op="none")
    assert len(full.drawing) == len(cre.drawing_mm) + len(vec.drawing_mm)
    assert full.svg_path.name == "sujet_fusion.svg"
    cut = s.results["art_cut"]
    assert cut.svg_path.name == "sujet_creation_apres_booleen.svg" and cut.svg_path.exists()
    # la création est tracée en premier, le contour en dernier
    assert np.allclose(full.drawing_mm[-1], vec.drawing_mm[-1])

    lay = s.layout()
    left, top, iw, ih = lay.image_rect_mm
    alpha = s.cutout_alpha()

    def in_subject(p):
        ix = np.clip(((p[:, 0] - left) / lay.scale).astype(int), 0, alpha.shape[1] - 1)
        iy = np.clip(((p[:, 1] - top) / lay.scale).astype(int), 0, alpha.shape[0] - 1)
        inside = (p[:, 0] >= left) & (p[:, 0] <= left + iw) & (p[:, 1] >= top) & (p[:, 1] <= top + ih)
        return inside & (alpha[iy, ix] > 0.5)

    bg = s.merge_layers("background", boolean_op="none")
    art_part = bg.drawing_mm[:len(bg.drawing_mm) - len(vec.drawing_mm)]
    assert art_part and not any(in_subject(p).any() for p in art_part)
    inner = s.merge_layers("subject", boolean_op="none")
    art_in = inner.drawing_mm[:len(inner.drawing_mm) - len(vec.drawing_mm)]
    assert art_in and all(in_subject(p).all() for p in art_in)
    img_only = s.merge_layers("image", boolean_op="none")
    pts = np.vstack(img_only.drawing_mm[:len(img_only.drawing_mm) - len(vec.drawing_mm)])
    assert pts[:, 0].min() >= left - 1e-6 and pts[:, 0].max() <= left + iw + 1e-6

    # changement de format : l'assemblage est refait avec les mêmes calques et le même masque
    s.params.paper = "A4"
    s.reexport()
    assert s.results["merge"].layout.paper == "A4"
    assert s.merge_selection[0] == "image"


def test_merge_needs_two_layers_and_cutout(tmp_path):
    s = Session(output_dir=tmp_path)
    s.make_art()
    with pytest.raises(RuntimeError):            # pas de vectorisation
        s.merge_layers()
    p = make_test_image(tmp_path / "photo.png")
    s.open_image(p)
    assert "art" in s.results                    # la création survit à l'ouverture d'une image
    assert s.results["art"].svg_path == tmp_path / "photo" / "photo_creation.svg"
    s.make_outline()
    with pytest.raises(RuntimeError):            # pas de détourage
        s.merge_layers("subject")


def test_outline_with_cutout_has_no_frame(tmp_path):
    img, disk = subject_on_background()
    from PIL import Image as PILImage
    PILImage.fromarray(img).save(tmp_path / "sujet.png")
    s = Session(output_dir=tmp_path)
    s.open_image(tmp_path / "sujet.png")
    s.params.cutout_method = "grabcut"
    s.compute_cutout()
    s.params.posterize = 4
    d = s.make_outline().drawing
    h, w = s.image.shape[:2]
    x0, y0 = (900 - w) // 2, (900 - h) // 2
    pts = np.vstack(d)
    on_border = (np.isclose(pts[:, 0], x0) | np.isclose(pts[:, 0], x0 + w - 1)
                 | np.isclose(pts[:, 1], y0) | np.isclose(pts[:, 1], y0 + h - 1))
    assert on_border.mean() < 0.01             # plus de cadre autour de l'image
    assert len(d) >= 1                          # le sujet est toujours contouré


# ---------------------------------------------------------- booléen d'assemblage
from assistant_artistique import boolean  # noqa: E402


def _min_dist(a: list, b: list) -> float:
    from scipy.spatial import cKDTree
    A = np.vstack([boolean.densify(p, 0.05) for p in a])
    B = np.vstack([boolean.densify(p, 0.05) for p in b])
    return float(cKDTree(B).query(A)[0].min())


@pytest.fixture
def art_and_outline(tmp_path):
    img, disk = subject_on_background()
    from PIL import Image as PILImage
    PILImage.fromarray(img).save(tmp_path / "sujet.png")
    s = Session(output_dir=tmp_path / "out")
    s.open_image(tmp_path / "sujet.png")
    s.params.cutout_method = "grabcut"
    s.compute_cutout()
    s.params.posterize = 4
    s.make_outline()
    s.set_art("flow", G.preset("flow", "Vent"))
    s.make_art()
    return s


@pytest.mark.parametrize("mode", ["strokes", "zone"])
def test_boolean_no_overlap_between_creation_and_vectorisation(art_and_outline, mode):
    s = art_and_outline
    pen, gap = s.pen_width, 1.0
    r = s.merge_layers(boolean_op=mode, clearance_mm=gap)
    vec = s.results["outline"].drawing_mm
    art_part = r.drawing_mm[:len(r.drawing_mm) - len(vec)]
    assert art_part
    # les deux encres sont séparées d'au moins « marge » (à la précision de la carte près)
    res = boolean.resolution((297, 420))
    assert _min_dist(art_part, vec) >= pen + gap - 3 * res
    # le contour n'a pas été touché
    assert all(np.allclose(a, b) for a, b in zip(r.drawing_mm[-len(vec):], vec))


def test_boolean_zone_empties_the_subject(art_and_outline):
    s = art_and_outline
    strokes = s.merge_layers(boolean_op="strokes")
    zone = s.merge_layers(boolean_op="zone")
    n_vec = len(s.results["outline"].drawing_mm)
    pts_strokes = sum(len(p) for p in strokes.drawing_mm[:-n_vec])
    pts_zone = sum(len(p) for p in zone.drawing_mm[:-n_vec])
    assert pts_zone < pts_strokes                  # la zone retire aussi l'intérieur du sujet
    # au centre du sujet (disque), plus aucune ligne de création
    lay = s.layout()
    left, top, iw, ih = lay.image_rect_mm
    c = np.array([left + iw / 2, top + ih / 2])
    art_pts = np.vstack(zone.drawing_mm[:-n_vec])
    assert np.hypot(*(art_pts - c).T).min() > 50 * lay.scale


def test_boolean_cut_vector_instead(art_and_outline):
    s = art_and_outline
    r = s.merge_layers(boolean_op="strokes", cut_layer="vector")
    art_full = s.results["art"].drawing_mm
    vec_part = r.drawing_mm[len(art_full):]
    assert all(np.allclose(a, b) for a, b in zip(r.drawing_mm[:len(art_full)], art_full))
    assert _min_dist(vec_part, art_full) >= s.pen_width + 1.0 - 3 * boolean.resolution((297, 420))


def test_fill_holes_and_footprint_zone():
    ring = [np.column_stack([50 + 20 * np.cos(t), 50 + 20 * np.sin(t)])
            for t in [np.linspace(0, 2 * np.pi, 200)]]
    m, res = boolean.footprint(ring, (100, 100), 0.3, "zone", 3, 0)
    assert m[int(50 / res), int(50 / res)] == 255          # l'intérieur du cercle est rempli
    m2, _ = boolean.footprint(ring, (100, 100), 0.3, "strokes", 3, 0)
    assert m2[int(50 / res), int(50 / res)] == 0


def test_boolean_zone_includes_cut_out_subject(art_and_outline):
    s = art_and_outline
    n_vec = len(s.results["outline"].drawing_mm)
    lay = s.layout()
    left, top, iw, ih = lay.image_rect_mm
    alpha = s.cutout_alpha()

    def subject_pts(r):
        pts = np.vstack(r.drawing_mm[:-n_vec])
        ix = ((pts[:, 0] - left) / lay.scale).astype(int)
        iy = ((pts[:, 1] - top) / lay.scale).astype(int)
        ok = (ix >= 0) & (iy >= 0) & (ix < alpha.shape[1]) & (iy < alpha.shape[0])
        return (alpha[iy[ok], ix[ok]] > 0.5).sum()

    with_subject = s.merge_layers(boolean_op="zone", fill_mm=0)
    without = s.merge_layers(boolean_op="zone", fill_mm=0,
                             include_subject=False)
    assert subject_pts(with_subject) == 0
    assert subject_pts(without) >= subject_pts(with_subject)


# ------------------------------------------------------------- cadre de la feuille
@pytest.mark.parametrize("paper", ["A5", "A4", "A3", "A2"])
def test_frame_in_every_svg(tmp_path, paper):
    import xml.etree.ElementTree as ET
    p = make_test_image(tmp_path / "photo.png")
    s = Session(output_dir=tmp_path / "out")
    s.params.paper = paper
    s.params.pen_width_mm = 0.5
    s.open_image(p)
    s.make_lines()
    s.make_art()
    s.merge_layers()
    files = list((tmp_path / "out" / "photo").glob("*.svg"))
    files.append(s.save_as("merge", tmp_path / "copie.svg"))
    pw, ph = PAPER_FORMATS[paper]
    assert len(files) == 5                     # 4 fichiers du dossier + « Enregistrer sous »
    for f in files:
        rect = [e for e in ET.parse(f).getroot().iter() if e.tag.endswith("rect")]
        assert len(rect) == 1 and rect[0].get("id") == "cadre", f.name
        x, y, w, h = (float(rect[0].get(k)) for k in ("x", "y", "width", "height"))
        # exactement aux dimensions du format, sans décalage
        assert (x, y, w, h) == (0, 0, pw, ph), f.name
        assert float(rect[0].get("stroke-width")) <= 0.01
        root = ET.parse(f).getroot()
        assert root.get("viewBox") == f"0 0 {pw:g} {ph:g}"
    # le cadre est ignoré quand on relit un SVG (forme personnalisée)
    vec = s.results["lines"]
    assert len(svg_io.read_svg(vec.svg_path)) == len(
        [q for q in vec.drawing_mm if len(q) > 1])


def test_frame_can_be_disabled(tmp_path):
    s = Session(output_dir=tmp_path)
    s.params.draw_frame = False
    r = s.make_art()
    assert "<rect" not in r.svg_path.read_text()
    s.params.draw_frame = True
    s.rewrite_svgs()
    assert 'id="cadre"' in r.svg_path.read_text()


# ------------------------------------------------------------------- GCODE
from assistant_artistique import gcode as GC  # noqa: E402


def parse_gcode(text, pen_down="M3 S500", pen_up="M5"):
    """Rejoue le GCODE : renvoie les traits tracés (coordonnées machine) et les vitesses."""
    down, pos, strokes, feeds = False, None, [], []
    for line in text.splitlines():
        code = line.split(";")[0].strip()
        if not code:
            continue
        if code == pen_down:
            down = True
            strokes.append([pos])
        elif code == pen_up:
            down = False
        elif code.startswith("G1"):
            words = {w[0]: float(w[1:]) for w in code.split()[1:]}
            if "F" in words:
                feeds.append(words["F"])
            pos = (words.get("X", pos[0] if pos else 0), words.get("Y", pos[1] if pos else 0))
            if down:
                strokes[-1].append(pos)
        else:
            assert code.split()[0] in ("G21", "G90", "G4"), code
    return [np.array(s) for s in strokes], feeds


def random_segments(n=150, seed=0):
    rng = np.random.default_rng(seed)
    a = rng.uniform(10, 280, (n, 2))
    return [np.vstack([p, p + rng.normal(0, 8, 2)]) for p in a]


def test_gcode_draws_everything_once_and_is_valid():
    drawing = random_segments() + [np.array([[50, 50], [80, 50], [80, 90], [50, 90], [50, 50.0]])]
    prm = GC.GcodeParams(simplify=0, draw_speed=1800, travel_speed=4200, origin="top_left")
    text, st = GC.build(drawing, (297, 420), prm)
    strokes, feeds = parse_gcode(text)
    assert text.splitlines()[3:6] == ["G21 ; millimètres", "G90 ; coordonnées absolues",
                                      "M5 ; stylo levé"]
    assert set(feeds) == {1800, 4200}
    assert text.splitlines().count("M3 S500") == st.pen_lifts == len(strokes)
    drawn = sum(float(np.hypot(*np.diff(s, axis=0).T).sum()) for s in strokes)
    expected = sum(float(np.hypot(*np.diff(p, axis=0).T).sum()) for p in drawing)
    assert np.isclose(drawn, expected, rtol=1e-3)          # tout est tracé, une seule fois
    assert np.isclose(st.draw_mm, expected, rtol=1e-3)
    # chaque segment d'origine se retrouve (dans un sens ou dans l'autre)
    from scipy.spatial import cKDTree
    segs = np.array([np.r_[s[k], s[k + 1]] for s in strokes for k in range(len(s) - 1)])
    tree = cKDTree(segs)
    for p in drawing[:-1]:
        fwd, rev = np.r_[p[0], p[1]], np.r_[p[1], p[0]]
        assert min(tree.query(fwd)[0], tree.query(rev)[0]) < 0.01      # arrondi à 0,001 mm


def test_gcode_optimisation_reduces_travel():
    drawing = random_segments(300, 3)
    lens = {}
    for mode in ("none", "nearest", "full"):
        _, st = GC.build(drawing, (297, 420), GC.GcodeParams(optimize=mode, simplify=0))
        lens[mode] = st.travel_mm
    assert lens["nearest"] < 0.4 * lens["none"]
    assert lens["full"] <= lens["nearest"] + 1e-6


def test_gcode_closed_loop_starts_near_pen_and_joins_contiguous():
    sq = np.array([[100, 100], [200, 100], [200, 200], [100, 200], [100, 100.0]])
    out = GC.order_nearest([sq], start=(190, 210))
    assert np.allclose(out[0][0], [200, 200]) and np.allclose(out[0][0], out[0][-1])
    a = np.array([[0, 0], [10, 0.0]])
    b = np.array([[10, 0], [10, 10.0]])
    text, st = GC.build([a, b], (100, 100), GC.GcodeParams(simplify=0, origin="top_left"))
    assert st.pen_lifts == 1 and text.splitlines().count("M3 S500") == 1
    _, st2 = GC.build([a, b], (100, 100), GC.GcodeParams(simplify=0, join_tolerance=0))
    assert st2.pen_lifts == 2


@pytest.mark.parametrize("origin,expect", [("bottom_left", (10, 380)), ("top_left", (10, 20)),
                                           ("center", (10 - 148.5, 200 - 20))])
def test_gcode_origin_transform(origin, expect):
    text, _ = GC.build([np.array([[10, 20], [30, 20.0]])], (297, 400),
                       GC.GcodeParams(origin=origin, simplify=0, return_home=False,
                                      optimize="none"))
    first = next(l for l in text.splitlines() if l.startswith("G1"))
    words = {w[0]: float(w[1:]) for w in first.split()[1:]}
    assert np.isclose(words["X"], expect[0]) and np.isclose(words["Y"], expect[1])


def test_gcode_speeds_clamped_and_custom_pen_commands():
    text, _ = GC.build(random_segments(5), (297, 420),
                       GC.GcodeParams(draw_speed=100, travel_speed=99999, pen_down="M3 S90",
                                      pen_up="M3 S30", pen_delay_ms=0))
    strokes, feeds = parse_gcode(text, "M3 S90", "M3 S30")
    assert set(feeds) == {500, 5000} and len(strokes) == 5 and "G4" not in text


def test_session_gcode_for_all_svgs_without_frame(tmp_path):
    p = make_test_image(tmp_path / "photo.png")
    s = Session(output_dir=tmp_path / "out")
    s.open_image(p)
    s.make_outline()
    s.set_art("flow", G.preset("flow", "Vent"))
    s.make_art()
    s.merge_layers(boolean_op="strokes")
    res = s.make_gcode()
    names = sorted(path.name for _, path, _ in res)
    assert names == ["photo_creation.gcode", "photo_creation_apres_booleen.gcode",
                     "photo_fusion.gcode", "photo_vectorisation.gcode"]
    # le cadre de repère n'est jamais tracé : aucun point sur les coins de la feuille
    for _, path, _ in res:
        strokes, _ = parse_gcode(path.read_text())
        pts = np.vstack(strokes)
        assert not ((np.isclose(pts[:, 0], 0) | np.isclose(pts[:, 0], 297))
                    & (np.isclose(pts[:, 1], 0) | np.isclose(pts[:, 1], 420))).any()
        assert pts.min() >= -1e-6 and pts[:, 0].max() <= 297 and pts[:, 1].max() <= 420
    # depuis un fichier SVG : même dessin que depuis la mémoire
    out, st = s.gcode_from_svg(s.results["merge"].svg_path, tmp_path / "x.gcode")
    assert np.isclose(st.draw_mm, s.gcode_stats["merge"].draw_mm, rtol=0.01)


# ------------------------------------------------------- prévisualisation GCODE
@pytest.mark.parametrize("origin", ["bottom_left", "top_left", "center"])
def test_gcode_preview_matches_generated_drawing(origin):
    drawing = random_segments(80, 4) + [np.array([[40, 40], [90, 40], [90, 80], [40, 40.0]])]
    prm = GC.GcodeParams(origin=origin, offset_x=7, offset_y=-3, simplify=0)
    text, st = GC.build(drawing, (297, 420), prm)
    pv = GC.parse(text)                       # format / origine / décalage lus dans l'en-tête
    assert pv.page_mm == (297, 420) and pv.origin == origin and pv.unknown == 0
    assert np.isclose(pv.draw_mm, st.draw_mm) and np.isclose(pv.travel_mm, st.travel_mm)
    assert pv.pen_lifts == st.pen_lifts and np.isclose(pv.seconds, st.seconds, rtol=0.01)
    # les tracés relus sont replacés sur la feuille, aux coordonnées du dessin
    from scipy.spatial import cKDTree
    drawn = np.vstack([pv.start[pv.draw], pv.end[pv.draw]])
    src = np.vstack(drawing)
    assert cKDTree(src).query(drawn)[0].max() < 0.01
    # le temps avance avec les mouvements
    assert np.all(np.diff(pv.t_end) >= 0)


def test_gcode_preview_without_header_uses_given_settings():
    text, st = GC.build(random_segments(20, 5), (210, 297), GC.GcodeParams(origin="top_left"))
    bare = "\n".join(l for l in text.splitlines() if not l.startswith(";")) + "\nG28\n"
    pv = GC.parse(bare, GC.GcodeParams(origin="top_left"), (210, 297))
    assert pv.page_mm == (210, 297) and np.isclose(pv.draw_mm, st.draw_mm)
    assert pv.unknown == 1                    # G28 : ligne non reconnue, ignorée


# ------------------------------------------------------------- hachures SVG
from assistant_artistique import svgedit as SE  # noqa: E402

FORMES = """<svg xmlns="http://www.w3.org/2000/svg" width="200mm" height="150mm" viewBox="0 0 200 150">
  <rect x="10" y="10" width="80" height="60" fill="none" stroke="black"/>
  <circle cx="80" cy="60" r="35" fill="none" stroke="black"/>
  <circle cx="150" cy="45" r="30" fill="none" stroke="black"/>
  <circle cx="150" cy="45" r="15" fill="none" stroke="black"/>
  <path d="M20 130 L60 90 L100 130 Z" fill="none" stroke="black"/>
  <path d="M120 100 C140 80 170 140 190 110" fill="none" stroke="black"/>
</svg>"""


@pytest.fixture
def formes(tmp_path):
    f = tmp_path / "formes.svg"
    f.write_text(FORMES)
    return f


def test_svg_placement_fit_and_original(formes):
    h = SE.SvgHatcher(formes, (297, 420), 10, "fit")
    w, hh = h.size_mm
    assert np.isclose(w, 277, atol=0.6)                       # largeur ajustée (marges 10 mm)
    pts = np.vstack(h.drawing)
    centre = (pts.min(axis=0) + pts.max(axis=0)) / 2
    assert np.allclose(centre, (148.5, 210), atol=0.5)         # recentré sur la feuille
    h.configure((297, 420), 10, "original")
    assert np.allclose(h.size_mm, (180, 120), atol=0.6)        # taille réelle du dessin


def test_svg_regions_and_selection(formes):
    h = SE.SvgHatcher(formes, (297, 420))
    labs = {name: h.region_at(*h.to_page(xy)) for name, xy in {
        "carré": (20, 20), "intersection": (80, 55), "cercle": (100, 85),
        "anneau": (150, 20), "disque": (150, 45), "triangle": (60, 120), "dehors": (5, 140)}.items()}
    inner = [v for k, v in labs.items() if k != "dehors"]
    assert len(set(inner)) == 6 and 0 not in inner             # 6 surfaces distinctes
    assert labs["dehors"] in h.outside
    h.toggle(*h.to_page((20, 20)))
    h.toggle(*h.to_page((60, 120)))
    assert h.selected_labels() == {labs["carré"], labs["triangle"]}
    h.toggle(*h.to_page((22, 25)))                              # même surface : retirée
    assert h.selected_labels() == {labs["triangle"]}


@pytest.mark.parametrize("connect", [True, False])
def test_hatches_stay_inside_selected_surface(formes, connect):
    h = SE.SvgHatcher(formes, (297, 420), pen_mm=0.3)
    h.toggle(*h.to_page((150, 20)))                             # l'anneau
    h.hatch_selection(SE.HatchParams(spacing=1.0, angle=30, inset=0.3, connect=connect))
    lines = h.hatches()
    assert lines
    lab = h.region_at(*h.to_page((150, 20)))
    for ln in lines:
        p = boolean.densify(ln, 0.05)
        ix = np.round(p[:, 0] / h.res).astype(int)
        iy = np.round(p[:, 1] / h.res).astype(int)
        inside = h.labels[iy, ix] == lab
        assert inside.mean() > 0.97                              # dans l'anneau (pas dans le trou)
    # hachures parallèles, à l'écart demandé
    if not connect:
        d = np.array([ln[-1] - ln[0] for ln in lines])
        ang = np.degrees(np.arctan2(-d[:, 1], d[:, 0])) % 180
        assert np.allclose(ang, 30, atol=1)


def test_hatch_connect_reduces_pen_lifts(formes):
    a = SE.SvgHatcher(formes, (297, 420))
    a.toggle(*a.to_page((60, 120)))
    a.hatch_selection(SE.HatchParams(spacing=1.0, connect=False))
    b = SE.SvgHatcher(formes, (297, 420))
    b.toggle(*b.to_page((60, 120)))
    b.hatch_selection(SE.HatchParams(spacing=1.0, connect=True))
    assert len(b.hatches()) < len(a.hatches()) / 5


def test_session_svg_hatch_files_persist_across_formats(formes, tmp_path):
    s = Session(output_dir=tmp_path / "out")
    s.open_svg(formes)
    h = s.hatcher
    for xy in [(20, 20), (150, 20), (60, 120)]:
        h.toggle(*h.to_page(xy))
    s.hatch.cross = True
    r = s.hatch_selection()
    assert r.svg_path == tmp_path / "out" / "formes" / "formes_hachures.svg"
    n = len(h.hatches())
    for paper in ("A4", "A5", "A2"):
        s.params.paper = paper
        s.reexport()
        assert len(h.filled_labels()) == 3 and len(h.hatches()) > 0
        assert f'width="{PAPER_FORMATS[paper][0]:g}mm"' in s.results["svgfill"].svg_path.read_text()[:400]
    s.unhatch_selection()
    assert not h.hatches()
    s.params.paper = "A3"
    s.reexport()
    h.toggle(*h.to_page((60, 120)))
    s.hatch_selection()
    (_k, path, st), = s.make_gcode(["svgfill"])
    assert path.name == "formes_hachures.gcode" and st.draw_mm > 0


# ------------------------------------------------- changement de stylo (SVG hachuré)
def _passes(text):
    """Découpe le GCODE à la pause M0 : (lignes avant, lignes après)."""
    lines = text.splitlines()
    i = next(k for k, l in enumerate(lines) if l.split(";")[0].strip() == "M0")
    return lines[:i], lines[i + 1:]


def test_gcode_two_passes_with_pen_change():
    hatches = random_segments(30, 7)
    contours = [np.array([[30, 30], [120, 30], [120, 90], [30, 90], [30, 30.0]])]
    prm = GC.GcodeParams(simplify=0, origin="top_left")
    text, st = GC.build([], (297, 420), prm, layers=[hatches, contours],
                        layer_names=["hachures", "contours"])
    codes = [l.split(";")[0].strip() for l in text.splitlines()]
    assert codes.count("M0") == 1 and st.pen_changes == 1
    before, after = _passes(text)
    s1, _ = parse_gcode("\n".join(before))
    s2, _ = parse_gcode("\n".join(after))
    assert len(s1) == 30 and len(s2) == 1                    # hachures, puis contours
    # stylo levé et tête à l'origine avant la pause
    last = [c for c in (l.split(";")[0].strip() for l in before) if c][-2:]
    assert last == ["M5", "G1 X0 Y0 F4000"] or last[-1] == "G1 X0 Y0 F4000"
    pv = GC.parse(text)
    assert len(pv.pauses) == 1 and set(pv.layer.tolist()) == {0, 1}
    assert pv.layer[pv.draw][0] == 0 and pv.layer[pv.draw][-1] == 1


def test_gcode_pen_change_options():
    hatches = random_segments(10, 8)
    contours = [np.array([[30, 30], [120, 30.0]])]
    off = GC.GcodeParams(pen_change=False)
    text, st = GC.build([], (297, 420), off, layers=[hatches, contours])
    assert "M0" not in [l.split(";")[0].strip() for l in text.splitlines()] and st.pen_changes == 0
    here = GC.GcodeParams(pen_change_park="here", pen_change_cmd="M1")
    text, _ = GC.build([], (297, 420), here, layers=[hatches, contours])
    before, _ = _passes(text.replace("M1 ;", "M0 ;"))
    assert "position de changement" not in "\n".join(before)


def test_session_svg_hatch_gcode_hatches_first(formes, tmp_path):
    s = Session(output_dir=tmp_path / "out")
    s.open_svg(formes)
    h = s.hatcher
    for xy in [(20, 20), (60, 120)]:
        h.toggle(*h.to_page(xy))
    s.hatch_selection()
    (_k, path, st), = s.make_gcode(["svgfill"])
    assert st.pen_changes == 1
    before, after = _passes(path.read_text())
    s1, _ = parse_gcode("\n".join(before))
    s2, _ = parse_gcode("\n".join(after))
    assert len(s1) == len(h.hatches()) or len(s1) <= len(h.hatches())
    # passe 2 = les contours du SVG (6 traits : 5 formes fermées + 1 courbe)
    assert len(s2) == len(h.drawing)


# --------------------------------------------------------------------------
# Édition SVG : rotation et dimensions
# --------------------------------------------------------------------------

def test_svg_rotation_keeps_centre_and_fits(formes):
    h = SE.SvgHatcher(formes, (297, 420), 10, "fit")
    h.configure((297, 420), 10, "fit", rotation=90)
    pts = np.vstack(h.drawing)
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    assert np.allclose((lo + hi) / 2, (148.5, 210), atol=0.5)       # toujours centré
    assert lo.min() >= 10 - 0.5 and hi[0] <= 287.5 and hi[1] <= 410.5  # dans les marges
    # dessin 180 × 120 tourné d'un quart de tour : 120 de large, 180 de haut
    w, hh = h.size_mm
    assert np.isclose(w / hh, 120 / 180, atol=0.01)
    # rotation sens horaire à l'écran (y vers le bas) : le haut du dessin passe à droite
    top = h.to_page((h.center[0], h.center[1] - 50))
    assert top[0] > 148.5 + 20


def test_svg_to_page_to_source_round_trip(formes):
    h = SE.SvgHatcher(formes, (297, 420), 10, "custom", rotation=33, scale=(1.3, 0.7))
    for p in [(0, 0), (20, 20), (150, 45), (190, 130)]:
        assert np.allclose(h.to_source(h.to_page(p)), p, atol=1e-9)


def test_session_transform_svg_dimensions(formes, tmp_path):
    s = Session(output_dir=tmp_path)
    s.open_svg(formes)
    h = s.hatcher
    s.transform_svg(width_mm=90)                       # proportions verrouillées
    assert np.allclose(h.dims_mm, (90, 60)) and h.placement == "custom"
    s.transform_svg(height_mm=30, keep_ratio=False)    # hauteur seule
    assert np.allclose(h.dims_mm, (90, 30))
    s.transform_svg(width_mm=45)                       # garde le nouveau rapport 3:1
    assert np.allclose(h.dims_mm, (45, 15))
    s.transform_svg(placement="original")
    assert np.allclose(h.dims_mm, (180, 120))
    s.transform_svg(rotation=400)
    assert s.svg_rotation == 40 and h.rotation == 40
    # changer de format garde la taille choisie
    s.transform_svg(width_mm=100)
    s.params.paper = "A4"
    s.place_svg()
    assert np.allclose(h.dims_mm, (100, 200 / 3)) and h.page_mm == (210, 297)
    with pytest.raises(ValueError):
        s.transform_svg(width_mm=-5)


def test_svg_hatches_follow_rotation(formes, tmp_path):
    s = Session(output_dir=tmp_path)
    s.hatch = SE.HatchParams(spacing=2, angle=0, connect=False, inset=0)
    s.open_svg(formes)
    h = s.hatcher
    h.toggle(*h.to_page((20, 20)))                     # le carré
    s.hatch_selection()

    def direction():
        seg = max(h.hatches(), key=lambda l: np.hypot(*(l[-1] - l[0])))
        d = seg[-1] - seg[0]
        return math.degrees(math.atan2(d[1], d[0])) % 180

    assert min(direction(), 180 - direction()) < 1     # horizontales
    s.transform_svg(rotation=30)
    assert abs(direction() - 30) < 1.5                 # elles tournent avec le dessin
    assert h.selected_labels() and h.filled_labels()   # sélection et remplissage gardés


def test_svg_preview_does_not_change_state(formes):
    h = SE.SvgHatcher(formes, (297, 420))
    before = [p.copy() for p in h.drawing]
    lines, corners = h.preview(rotation=45, scale=(0.5, 0.5))
    assert len(lines) == len(before) and corners.shape == (4, 2)
    assert h.rotation == 0 and all(np.array_equal(a, b) for a, b in zip(before, h.drawing))
    assert not np.allclose(lines[0], before[0])


# --------------------------------------------------------------------------
# Projet .AAD et exports
# --------------------------------------------------------------------------

def test_project_round_trip(formes, tmp_path):
    from assistant_artistique import generators as G
    img, _disk = subject_on_background()
    from PIL import Image as PILImage
    PILImage.fromarray(img).save(tmp_path / "photo.png")
    s = Session(output_dir=tmp_path / "out")
    s.open_image(tmp_path / "photo.png")
    s.params.paper, s.params.pen_width_mm, s.params.brightness = "A4", 0.8, 12
    s.make_lines()
    s.set_art("spiro", G.preset("spiro", "Dentelle"))
    s.make_art()
    s.merge_layers(boolean_op="strokes", clearance_mm=2.0)
    s.gcode.draw_speed = 3100
    s.open_svg(formes)
    s.transform_svg(rotation=15, width_mm=120)
    s.hatcher.toggle(*s.hatcher.to_page((20, 20)))
    s.hatch_selection()
    s.hatcher.toggle(*s.hatcher.to_page((60, 120)))     # sélection sans remplissage

    path = s.save_project(tmp_path / "mon projet")
    assert path.suffix == ".AAD" and path.exists()
    t = Session.load_project(path)
    assert t.params == s.params and t.art_kind == "spiro" and t.gen["spiro"] == s.gen["spiro"]
    assert t.gcode.draw_speed == 3100 and t.merge_selection == s.merge_selection
    assert np.array_equal(t.image, s.image) and t.image_name == s.image_name
    assert set(t.results) == set(s.results)
    for k, r in s.results.items():
        u = t.results[k]
        assert u.layout == r.layout and u.desc == r.desc and u.svg_path == r.svg_path
        assert len(u.drawing_mm) == len(r.drawing_mm)
        assert all(np.allclose(a, b, atol=1e-3) for a, b in zip(u.drawing_mm, r.drawing_mm))
    h, g = s.hatcher, t.hatcher
    assert g.path.name == h.path.name and np.allclose(g.dims_mm, h.dims_mm)
    assert g.rotation == h.rotation and g.selected_labels() and len(g.selection) == 2
    assert len(g.hatches()) == len(h.hatches())
    # on peut continuer à travailler sur le projet rouvert
    t.make_gcode()
    t.merge_layers(**t.merge_selection[1])


def test_project_rejects_other_files(tmp_path):
    bad = tmp_path / "x.AAD"
    bad.write_text("pas un zip")
    with pytest.raises(RuntimeError):
        Session.load_project(bad)
    import zipfile
    with zipfile.ZipFile(tmp_path / "y.AAD", "w") as z:
        z.writestr("autre.txt", "x")
    with pytest.raises(RuntimeError):
        Session.load_project(tmp_path / "y.AAD")


def test_project_tolerates_unknown_and_missing_fields(tmp_path):
    import json
    import zipfile
    s = Session(output_dir=tmp_path)
    s.make_art()
    path = s.save_project(tmp_path / "p.AAD")
    with zipfile.ZipFile(path) as z:
        doc = json.loads(z.read("project.json"))
        files = {n: z.read(n) for n in z.namelist() if n != "project.json"}
    doc["params"]["champ_futur"] = 1          # projet d'une version plus récente
    del doc["params"]["blur"]                 # ... ou plus ancienne
    doc["params"]["paper"] = 42               # type inattendu : valeur par défaut
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("project.json", json.dumps(doc))
        for n, data in files.items():
            z.writestr(n, data)
    t = Session.load_project(path)
    assert t.params.blur == Params().blur and t.params.paper == Params().paper
    assert "art" in t.results


def test_export_svgs_and_gcodes(formes, tmp_path):
    s = Session(output_dir=tmp_path / "out")
    with pytest.raises(RuntimeError):
        s.export_svgs(tmp_path / "exp")
    s.make_art()
    s.open_svg(formes)
    paths = s.export_svgs(tmp_path / "exp")
    assert sorted(p.name for p in paths) == ["creation_creation.svg", "formes_hachures.svg"]
    assert all(p.read_text().count('id="cadre"') == 1 for p in paths)
    done = s.export_gcodes(tmp_path / "exp")
    assert sorted(p.name for _, p, _ in done) == ["creation_creation.gcode",
                                                  "formes_hachures.gcode"]
    # les GCODE habituels (à côté des SVG) ne sont pas touchés par l'export
    assert not s.results["art"].svg_path.with_suffix(".gcode").exists()


# --------------------------------------------------------------------------
# Édition SVG : union et ombre portée
# --------------------------------------------------------------------------

def _square(x, y, w):
    return np.array([[x, y], [x + w, y], [x + w, y + w], [x, y + w], [x, y]], float)


@pytest.fixture
def carres(tmp_path):
    """Deux carrés qui se chevauchent et un troisième à part (mm)."""
    p = tmp_path / "carres.svg"
    from assistant_artistique.svg_io import write_svg
    p.write_text("""<svg xmlns="http://www.w3.org/2000/svg" width="200mm" height="100mm"
viewBox="0 0 200 100">
<path d="M10 10 H60 V60 H10 Z" fill="none" stroke="black"/>
<path d="M40 40 H90 V90 H40 Z" fill="none" stroke="black"/>
<path d="M130 20 H180 V70 H130 Z" fill="none" stroke="black"/>
<path d="M100 95 L190 95" fill="none" stroke="black"/>
</svg>""")
    return p


def test_polygons_and_selection(carres):
    h = SE.SvgHatcher(carres, (297, 420), 10, "original")
    assert len(h.polygon_ids()) == 3                       # la ligne n'est pas une forme
    assert h.toggle_polygon(*h.to_page((20, 20))) == 1
    assert h.toggle_polygon(*h.to_page((50, 50))) == 1     # zone commune : le plus petit… égal
    assert h.poly_selection == []                          # 2e clic sur la même : retirée
    assert h.toggle_polygon(*h.to_page((150, 95))) == 0    # sur la ligne ouverte
    h.toggle_polygon(*h.to_page((20, 20)))
    h.toggle_polygon(*h.to_page((85, 85)))
    assert h.selected_polygons() == [1, 2]
    m = h.polygons_mask([1])
    assert m[tuple(np.round(np.array(h.to_page((20, 20)))[::-1] / h.res).astype(int))]


def test_union_removes_inner_crossings(carres, tmp_path):
    s = Session(output_dir=tmp_path)
    s.svg_placement = "original"
    s.open_svg(carres)
    h = s.hatcher
    with pytest.raises(RuntimeError):
        s.union_selection()                                # rien de choisi
    h.toggle_polygon(*h.to_page((20, 20)))
    h.toggle_polygon(*h.to_page((85, 85)))
    s.union_selection()
    assert len(h.source) == 3 and len(h.poly_selection) == 1
    u = h.polygon(h.poly_selection[0])
    assert u.area == pytest.approx(2 * 2500 - 400, rel=1e-4)
    # plus aucun trait à l'intérieur de la forme unie : la zone commune n'est plus coupée
    from shapely.geometry import Point
    for p in h.source:
        for q in p:
            assert not u.buffer(-0.01).contains(Point(q))
    labs = {h.region_at(*h.to_page(p)) for p in [(20, 20), (50, 50), (85, 85)]}
    assert len(labs) == 1
    s.undo_svg()
    assert len(h.source) == 4 and h.selected_polygons() == [1, 2]


def test_shadow_offset_direction_and_rotation(carres, tmp_path):
    s = Session(output_dir=tmp_path)
    s.svg_placement = "original"
    s.open_svg(carres)
    h = s.hatcher
    h.toggle_polygon(*h.to_page((150, 30)))               # le carré isolé
    s.shadow = SE.ShadowParams(distance=5, angle=0)       # vers la droite
    s.shadow_selection()
    sq = np.array([h.to_page(p) for p in _square(130, 20, 50)])
    sh = np.vstack(h.drawing[len(h.source):])
    assert sh[:, 0].max() == pytest.approx(sq[:, 0].max() + 5, abs=1e-3)
    assert sh[:, 0].min() >= sq[:, 0].max() - 1e-6        # partie cachée retirée
    # l'ombre garde sa direction sur la feuille quand le dessin tourne
    s.transform_svg(rotation=90)
    sq = np.array([h.to_page(p) for p in _square(130, 20, 50)])
    sh = np.vstack(h.drawing[len(h.source):])
    assert sh[:, 0].max() == pytest.approx(sq[:, 0].max() + 5, abs=1e-3)
    # l'ombre crée une surface qu'on peut hachurer
    x = sq[:, 0].max() + 2.5
    y = (sq[:, 1].min() + sq[:, 1].max()) / 2 + 2.5
    h.toggle(x, y)
    s.hatch_selection()
    assert h.hatches()
    s.unshadow_selection()
    assert not h.shadows and len(h.drawing) == len(h.source)


def test_shadow_follows_union_and_live_undo(carres, tmp_path):
    s = Session(output_dir=tmp_path)
    s.open_svg(carres)
    h = s.hatcher
    h.toggle_polygon(*h.to_page((20, 20)))
    s.shadow_selection()
    h.toggle_polygon(*h.to_page((85, 85)))
    s.union_selection()                                   # l'ombre passe à la forme unie
    assert len(h.shadows) == 1 and h.shadows[0].owners == h.poly_selection
    n = len(h.history)
    for d in (4, 6, 8):                                    # réglage au curseur
        s.shadow.distance = d
        s.shadow_selection(tag=("ombre", tuple(h.poly_selection)))
    assert len(h.history) == n + 1
    s.undo_svg()
    assert h.shadows[0].params.distance == 3


def test_project_keeps_edited_shapes(carres, tmp_path):
    s = Session(output_dir=tmp_path)
    s.open_svg(carres)
    h = s.hatcher
    h.toggle_polygon(*h.to_page((20, 20)))
    h.toggle_polygon(*h.to_page((85, 85)))
    s.union_selection()
    s.shadow = SE.ShadowParams(7, 120)
    s.shadow_selection()
    t = Session.load_project(s.save_project(tmp_path / "e.AAD"))
    g = t.hatcher
    assert len(g.source) == len(h.source) and g.ids == h.ids and g._next_id == h._next_id
    assert [sh.owners for sh in g.shadows] == [sh.owners for sh in h.shadows]
    assert g.shadows[0].params == SE.ShadowParams(7, 120) and t.shadow == s.shadow
    assert len(g.drawing) == len(h.drawing)
    assert all(np.allclose(a, b, atol=1e-3) for a, b in zip(g.drawing, h.drawing))


# --------------------------------------------------------------------------
# Orientation de la feuille
# --------------------------------------------------------------------------

def test_paper_orientation():
    from assistant_artistique.layout import compute_layout, paper_size
    assert paper_size("A4") == (210, 297) and paper_size("A4", "landscape") == (297, 210)
    with pytest.raises(ValueError):
        paper_size("A4", "travers")
    lay = compute_layout((0, 0, 300, 100), "A3", 10, "landscape")
    assert (lay.width_mm, lay.height_mm, lay.orientation) == (420, 297, "landscape")
    assert lay.scale == pytest.approx(400 / 300)


def test_set_orientation_rotates_image_and_drawings(tmp_path):
    img = np.full((300, 600, 3), 255, np.uint8)          # photo paysage
    img[100:200, 50:150] = 0                             # carré noir à gauche
    Image.fromarray(img).save(tmp_path / "paysage.png")
    s = Session(output_dir=tmp_path / "out")
    s.open_image(tmp_path / "paysage.png")
    assert s.image.shape[0] > s.image.shape[1]           # feuille portrait : image tournée
    s.make_outline()
    s.make_art()

    def dark_centre_mm():
        lay = s.layout()
        ys, xs = np.nonzero(s.image[..., 0] < 128)
        x0, y0, _, _ = image_rect(s.image.shape)
        c = np.array([[xs.mean() + x0, ys.mean() + y0]])
        return lay.to_mm([c])[0][0]

    def outline_centre_mm():
        pts = np.vstack([p for p in s.results["outline"].drawing_mm
                         if np.ptp(p, axis=0).max() < 100])      # le carré, pas le cadre
        return (pts.min(axis=0) + pts.max(axis=0)) / 2

    before = [p.copy() for p in s.results["outline"].drawing_mm]
    assert np.allclose(outline_centre_mm(), dark_centre_mm(), atol=2)
    done = s.set_orientation("landscape")
    assert s.page_mm == (420, 297) and s.image.shape[1] > s.image.shape[0]
    assert {r.kind for r in done} == {"outline", "art"}
    assert s.results["art"].layout.orientation == "landscape"
    assert np.allclose(outline_centre_mm(), dark_centre_mm(), atol=2)   # toujours superposés
    assert dark_centre_mm()[0] < 210                     # le carré est revenu à gauche
    s.set_orientation("portrait")
    after = s.results["outline"].drawing_mm
    assert all(np.allclose(a, b, atol=1e-9) for a, b in zip(before, after))
    assert s.set_orientation("portrait") == []


def test_open_image_follows_orientation(tmp_path):
    Image.fromarray(np.zeros((300, 600, 3), np.uint8)).save(tmp_path / "p.png")
    Image.fromarray(np.zeros((600, 300, 3), np.uint8)).save(tmp_path / "q.png")
    s = Session(output_dir=tmp_path)
    s.params.orientation = "landscape"
    assert s.open_image(tmp_path / "p.png").shape[:2] == (450, 900)    # pas tournée
    assert s.open_image(tmp_path / "q.png").shape[:2] == (450, 900)    # tournée


# --------------------------------------------------------------------------
# Bordure autour d'un SVG
# --------------------------------------------------------------------------

@pytest.mark.parametrize("shape", ["rect", "round", "contour"])
def test_border_shapes(carres, tmp_path, shape):
    s = Session(output_dir=tmp_path)
    s.svg_placement = "original"
    s.open_svg(carres)
    h = s.hatcher
    s.border = SE.BorderParams(shape, distance=6, radius=4)
    s.border_svg()
    assert h.border_lines and not h.border_outside()
    body = np.vstack(h.drawing[:len(h.source)])
    b = np.vstack(h.border_lines)
    assert np.allclose(b.min(axis=0), body.min(axis=0) - 6, atol=0.05)
    assert np.allclose(b.max(axis=0), body.max(axis=0) + 6, atol=0.05)
    from shapely.geometry import Point, Polygon
    ring = Polygon(h.border_lines[0])
    if shape == "contour":
        # à 6 mm de chaque trait, partout
        d = min(Polygon(l).exterior.distance(Point(p)) for l in h.border_lines
                for p in body[::25])
        assert d == pytest.approx(6, abs=0.1)
    else:
        assert len(h.border_lines) == 1
        if shape == "round":
            assert ring.area < (np.ptp(b[:, 0]) * np.ptp(b[:, 1]))     # coins arrondis
    # l'espace entre dessin et bordure se hachure
    left = body[np.argmin(body[:, 0])]                  # 3 mm à gauche du dessin
    lab = h.region_at(left[0] - 3, left[1])
    assert lab and lab not in h.outside
    s.unborder_svg()
    assert h.border is None and len(h.drawing) == len(h.source)
    s.undo_svg()
    assert h.border.shape == shape


def test_border_fits_page_and_persists(carres, tmp_path):
    s = Session(output_dir=tmp_path)
    s.open_svg(carres)                                   # ajusté à la feuille
    h = s.hatcher
    s.border = SE.BorderParams("rect", distance=20)
    s.border_svg()
    b = np.vstack(h.border_lines)
    pw, ph = h.page_mm
    m = s.params.margin_mm
    assert b.min() >= m - 1e-6 and b[:, 0].max() <= pw - m + 1e-6
    assert b[:, 1].max() <= ph - m + 1e-6
    assert np.isclose(b[:, 0].min(), m) or np.isclose(b[:, 1].min(), m)   # touche une marge
    s.transform_svg(rotation=30)                         # reste droite sur la feuille
    b = h.border_lines[0]
    assert len(b) == 5 and np.allclose(b[0, 1], b[1, 1])
    s.params.orientation = "landscape"
    s.place_svg()
    t = Session.load_project(s.save_project(tmp_path / "b.AAD"))
    assert t.params.orientation == "landscape" and t.hatcher.page_mm == (420, 297)
    assert t.hatcher.border == h.border and t.border == s.border
    assert np.allclose(t.hatcher.border_lines[0], h.border_lines[0], atol=1e-3)


# --------------------------------------------------------------------------
# Plusieurs SVG dans l'Édition SVG, déplacement
# --------------------------------------------------------------------------

def test_move_svg(formes, tmp_path):
    s = Session(output_dir=tmp_path)
    s.open_svg(formes)
    h = s.hatcher
    c0 = np.array(h.page_center)
    s.transform_svg(translate=(30, -20))
    assert np.allclose(h.page_center, c0 + [30, -20])
    s.transform_svg(position=(100, 300))
    assert np.allclose(h.page_center, (100, 300))
    s.transform_svg(rotation=45)                       # tourne sur place
    assert np.allclose(h.page_center, (100, 300))
    s.params.paper = "A4"                  # même écart au centre de la feuille
    s.place_svg()
    assert np.allclose(h.page_center, (100 - 148.5 + 105, 300 - 210 + 148.5))
    s.transform_svg(placement="center")
    assert np.allclose(h.page_center, (105, 148.5))
    s.undo_svg()
    assert np.allclose(h.page_center, (56.5, 238.5))


def test_several_svgs_in_one_document(formes, carres, tmp_path):
    s = Session(output_dir=tmp_path)
    s.open_svg(formes)
    s.transform_svg(width_mm=100)
    r = s.add_svg(carres)
    h = s.hatcher
    assert [o.path.name for o in h.objects] == ["formes.svg", "carres.svg"]
    assert h.active == h.objects[1].oid and h.stem == "formes+carres"
    assert r.svg_path.name == "formes+carres_hachures.svg" and r.svg_path.exists()
    assert len(h.source) == len(h.objects[0].source) + len(h.objects[1].source)
    assert len(set(h.ids)) == len(h.ids)               # identifiants uniques
    first = [p.copy() for p in h.drawing[:len(h.objects[0].source)]]
    s.transform_svg(translate=(0, 150), width_mm=60)    # seul l'objet actif bouge
    assert np.allclose(h.dims_mm[0], 60)
    assert all(np.allclose(a, b) for a, b in zip(first, h.drawing))
    assert h.objects[0].dims_mm[0] == pytest.approx(100)
    # un clic sur un objet le désigne
    c0 = h.objects[0].page_center
    assert h.object_at(*c0) == h.objects[0].oid
    s.transform_svg(rotation=90, oid=h.objects[0].oid)
    assert h.active == h.objects[0].oid and h.objects[0].rotation == 90
    # hachures liées à un objet : elles le suivent
    s.hatcher.set_active(h.objects[1].oid)
    o2 = h.objects[1]
    h.toggle(*o2.apply((20, 20)))
    s.hatch_selection()
    before = [l.copy() for l in h.hatches()]
    s.transform_svg(translate=(5, 7))
    after = h.hatches()
    assert len(after) == len(before)
    assert np.allclose(np.vstack(after).mean(axis=0), np.vstack(before).mean(axis=0) + [5, 7],
                       atol=0.3)
    # enregistrement de l'ensemble dans un nouveau fichier
    out = s.save_as("svgfill", tmp_path / "ensemble.svg")
    back = svg_io.read_svg(out)
    assert len(back) == len(h.result())
    # retirer un SVG, annuler
    s.remove_svg()
    assert len(h.objects) == 1 and not h.fills
    with pytest.raises(RuntimeError):
        s.remove_svg()
    s.undo_svg()
    assert len(h.objects) == 2 and h.fills


def test_union_across_svgs(carres, tmp_path):
    s = Session(output_dir=tmp_path)
    s.svg_placement = "original"
    s.open_svg(carres)
    s.add_svg(carres)                                  # même dessin, posé dessus
    h = s.hatcher
    a, b = h.objects
    s.transform_svg(translate=(20, 0))
    h.toggle_polygon(*a.apply((150, 30)))              # carré isolé du 1er
    h.toggle_polygon(*b.apply((170, 30)))              # le même, décalé, du 2e
    pa = h.page_polygon(h.poly_selection[0]).area
    s.union_selection()
    assert len(h.poly_selection) == 1 and h.poly_selection[0] in a.ids
    u = h.page_polygon(h.poly_selection[0])
    assert u.area == pytest.approx(pa * 1.4, rel=1e-3)     # 50×50 + 20×50
    assert len(b.source) == 3 and len(a.source) == 4


def test_project_with_several_svgs(formes, carres, tmp_path):
    s = Session(output_dir=tmp_path)
    s.open_svg(formes)
    s.add_svg(carres)
    s.transform_svg(translate=(10, 80), rotation=20)
    h = s.hatcher
    h.toggle(*h.objects[0].apply((20, 20)))
    s.hatch_selection()
    t = Session.load_project(s.save_project(tmp_path / "m.AAD"))
    g = t.hatcher
    assert [o.path.name for o in g.objects] == ["formes.svg", "carres.svg"]
    assert g.active == h.active
    for k, v in h.objects[1].state().items():
        assert g.objects[1].state()[k] == (pytest.approx(v, rel=1e-6)
                                           if isinstance(v, float) else v)
    assert len(g.drawing) == len(h.drawing)
    assert all(np.allclose(x, y, atol=1e-3) for x, y in zip(g.drawing, h.drawing))
    assert len(g.hatches()) == len(h.hatches())


def test_project_from_single_svg_version(formes, tmp_path):
    """Projets enregistrés avant le multi-SVG : un seul fichier, points (x, y)."""
    import json
    import zipfile
    s = Session(output_dir=tmp_path)
    s.open_svg(formes)
    s.transform_svg(rotation=30)
    h = s.hatcher
    h.toggle(*h.to_page((20, 20)))
    s.hatch_selection()
    path = s.save_project(tmp_path / "v.AAD")
    with zipfile.ZipFile(path) as z:
        doc = json.loads(z.read("project.json"))
        files = {n: z.read(n) for n in z.namelist() if n != "project.json"}
    hd = doc["hatcher"]
    o = hd.pop("objects")[0]
    hd["file"] = "sources/svg/formes.svg"
    files["sources/svg/formes.svg"] = files.pop(o["file"])
    hd["ids"] = o["ids"]
    hd["selection"] = [p[1:] for p in hd["selection"]]
    for f in hd["fills"]:
        f["seeds"] = [p[1:] for p in f["seeds"]]
    doc["svg"].update(rotation=30.0, scale=[h.sx, h.sy], placement="fit")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("project.json", json.dumps(doc))
        for n, data in files.items():
            if not n.startswith("drawings"):
                z.writestr(n, data)
    t = Session.load_project(path)
    g = t.hatcher
    assert g.rotation == 30 and len(g.objects) == 1 and len(g.hatches()) == len(h.hatches())


# --------------------------------------------------------------------------
# Assemblage avec le SVG édité, ordre des calques
# --------------------------------------------------------------------------

def _svg_session(tmp_path, formes):
    img, _disk = subject_on_background()
    Image.fromarray(img).save(tmp_path / "photo.png")
    s = Session(output_dir=tmp_path / "out")
    s.open_image(tmp_path / "photo.png")
    s.make_lines()
    s.make_art()
    s.open_svg(formes)
    s.transform_svg(width_mm=120)
    h = s.hatcher
    h.toggle(*h.to_page((20, 20)))
    s.hatch_selection()
    return s


def test_merge_available_and_errors(formes, tmp_path):
    s = Session(output_dir=tmp_path)
    assert s.merge_available() == []
    s.open_svg(formes)
    s.make_art()
    assert s.merge_available() == ["art", "svg"]
    with pytest.raises(RuntimeError, match="vectorisation"):
        s.merge_layers(order=["vector", "svg"])
    with pytest.raises(RuntimeError, match="deux"):
        s.merge_layers(order=["svg"])
    with pytest.raises(ValueError):
        s.merge_layers(order=["svg", "photo"])
    r = s.merge_layers(order=["svg", "art"])          # création + SVG, sans image
    assert r.svg_path.name == "creation_fusion.svg"


@pytest.mark.parametrize("op", ["zone", "strokes"])
def test_merge_three_layers_no_overlap(formes, tmp_path, op):
    s = _svg_session(tmp_path, formes)
    h = s.hatcher
    svg_all = [*h.drawing, *h.hatches()]
    s.merge_layers(order=["svg", "art", "vector"], boolean_op=op, clearance_mm=1.0)
    assert s.results["art_cut"].drawing_mm and s.results["vector_cut"].drawing_mm
    gap = s.pen_width + 1.0 - 3 * 0.125
    vec = s.results["vector_cut"].drawing_mm
    art = s.results["art_cut"].drawing_mm
    assert "svg_cut" not in s.results                  # le calque du dessus reste entier
    assert _min_dist(vec, svg_all) >= gap
    assert _min_dist(art, svg_all) >= gap
    assert _min_dist(art, vec) >= gap
    merged = s.results["merge"].drawing_mm
    # stylo 1 (hachures, par défaut) d'abord : les hachures du SVG y sont, intactes
    pen, first = s.merge_pen_layers[0]
    assert pen == 1 and len(merged) >= len(first)
    assert all(any(np.array_equal(a, b) for b in first) for a in h.hatches())


def test_merge_svg_has_priority(formes, tmp_path):
    s = _svg_session(tmp_path, formes)
    h = s.hatcher
    s.transform_svg(width_mm=60, position=(148.5, 395))      # à cheval sur le bas de l'image
    svg_all = [*h.drawing, *h.hatches()]
    # même demandé dessous, le SVG passe devant : il n'est jamais découpé
    s.merge_layers(order=["vector", "art", "svg"], boolean_op="zone")
    assert s.merge_selection[1]["order"] == ["svg", "vector", "art"]
    assert "svg_cut" not in s.results
    assert not s.svg_path_for("svg_cut").exists()
    vec = s.results["vector_cut"].drawing_mm
    assert _min_dist(vec, svg_all) >= s.pen_width + 1.0 - 3 * 0.125
    merged = s.results["merge"].drawing_mm
    first = s.merge_pen_layers[0][1]
    assert len(merged) >= len(first)
    assert all(any(np.array_equal(a, b) for b in first) for a in h.hatches())


def test_merge_with_svg_gcode_pen_change_and_project(formes, tmp_path):
    s = _svg_session(tmp_path, formes)
    s.merge_layers(order=["svg", "art"], boolean_op="none")
    (k, path, st), = s.make_gcode(["merge"])
    text = path.read_text()
    assert text.count("CHANGEMENT DE STYLO") == 1 and st.pen_changes == 1
    t = Session.load_project(s.save_project(tmp_path / "a.AAD"))
    assert t.merge_selection[1]["order"] == ["svg", "art"]
    assert [(n, len(d)) for n, d in t.merge_pen_layers] == \
        [(n, len(d)) for n, d in s.merge_pen_layers]
    (k, path2, st2), = t.make_gcode(["merge"])
    assert st2.pen_changes == 1
    # une nouvelle image garde le SVG édité, prêt à être assemblé
    s.open_image(tmp_path / "photo.png")
    assert "svgfill" in s.results and "svg" in s.merge_available()


# --------------------------------------------------------------------------
# Reprendre vectorisation / création dans l'Édition SVG
# --------------------------------------------------------------------------

def test_edit_results_in_svg_editor(formes, tmp_path):
    img, _disk = subject_on_background()
    Image.fromarray(img).save(tmp_path / "photo.png")
    s = Session(output_dir=tmp_path / "out")
    assert s.editable_results() == []
    with pytest.raises(RuntimeError):
        s.edit_result("vector")
    s.open_image(tmp_path / "photo.png")
    s.make_stipple()
    s.make_art()
    assert s.editable_results() == ["vector", "art"]
    s.edit_result("vector")                             # sans document : nouveau document
    h = s.hatcher
    vec = s.results[s.last_vector].drawing_mm
    assert len(h.objects) == 1 and h.objects[0].path.name == "photo_vectorisation.svg"
    assert all(np.allclose(a, b) for a, b in zip(vec, h.drawing))     # à sa place exacte
    assert len(h.polygon_ids()) > 50                   # chaque cercle est une forme
    s.edit_result("art")                               # puis ajoutée au document
    art = s.results["art"].drawing_mm
    o = h.objects[1]
    assert all(np.allclose(a, o.apply(b)) for a, b in zip(art, o.source))
    assert h.stem == "photo_vectorisation+photo_creation"
    # on la modifie comme un SVG : déplacement, hachures, union, projet
    s.transform_svg(translate=(0, 20))
    assert np.allclose(o.apply(o.source[0]), art[0] + [0, 20])
    pid = h.polygon_ids()[0]
    h.poly_selection = [pid]
    s.shadow_selection()
    t = Session.load_project(s.save_project(tmp_path / "r.AAD"))
    assert len(t.hatcher.objects) == 2 and t.hatcher.shadows
    assert all(np.allclose(a, b, atol=1e-3) for a, b in zip(t.hatcher.drawing, h.drawing))
    s.merge_layers(order=["svg", "vector"])
    assert "merge" in s.editable_results()


# --------------------------------------------------------------------------
# Formes avec trous, hachures des ombres
# --------------------------------------------------------------------------

@pytest.fixture
def trous(tmp_path):
    """Un mot stylisé : un contour, deux trous, une île dans le 2e trou."""
    p = tmp_path / "trous.svg"
    p.write_text("""<svg xmlns="http://www.w3.org/2000/svg" width="200mm" height="100mm"
viewBox="0 0 200 100"><path d="M10 10 H190 V90 H10 Z M30 30 H60 V70 H30 Z
M120 30 H170 V70 H120 Z M135 40 H155 V60 H135 Z" fill="none" stroke="black"/></svg>""")
    return p


def test_holes_are_not_part_of_shape(trous):
    h = SE.SvgHatcher(trous, (297, 420), 10, "original")
    word, hole1, hole2, island = h.polygon_ids()
    assert [h.depth(p) for p in (word, hole1, hole2, island)] == [0, 1, 1, 2]
    assert sorted(h.holes(word)) == [hole1, hole2] and h.holes(hole2) == [island]
    assert h.page_polygon(word).area == pytest.approx(180 * 80 - 30 * 40 - 50 * 40, rel=1e-3)
    # un clic dans le mot : le mot ; dans un trou : le trou ; dans l'île : l'île
    assert h.polygon_at(*h.to_page((100, 50))) == word
    assert h.polygon_at(*h.to_page((45, 50))) == hole1
    assert h.polygon_at(*h.to_page((145, 50))) == island
    h.toggle_polygon(*h.to_page((100, 50)))
    m = h.polygons_mask(h.selected_polygons())
    at = lambda x, y: m[tuple(np.round(np.array(h.to_page((x, y)))[::-1] / h.res).astype(int))]  # noqa: E731
    assert at(100, 50) and not at(45, 50) and not at(145, 50) and not at(128, 50)
    h.toggle_polygon(*h.to_page((100, 50)))              # désélection
    assert h.poly_selection == []
    h.select_all_polygons()                               # formes pleines seulement
    assert sorted(h.poly_selection) == sorted([word, island])


def test_union_keeps_holes(trous, tmp_path):
    s = Session(output_dir=tmp_path)
    s.svg_placement = "original"
    s.open_svg(trous)
    h = s.hatcher
    h.toggle_polygon(*h.to_page((100, 50)))
    s.union_selection()                                   # rien ne croise : identique
    assert len(h.source) == 4
    word = h.poly_selection[0]
    assert h.page_polygon(word).area == pytest.approx(180 * 80 - 30 * 40 - 50 * 40, rel=1e-3)
    h.toggle_polygon(*h.to_page((45, 50)))                # mot + 1er trou : trou bouché
    s.union_selection()
    assert len(h.source) == 3


def test_hatched_shadow(trous, tmp_path):
    s = Session(output_dir=tmp_path)
    s.svg_placement = "original"
    s.open_svg(trous)
    h = s.hatcher
    h.select_all_polygons()
    with pytest.raises(RuntimeError):
        s.hatch_shadows()                                 # pas encore d'ombre
    s.shadow = SE.ShadowParams(distance=6, angle=45)
    s.shadow_selection()
    s.hatch = SE.HatchParams(spacing=1.0, angle=0, inset=0.3)
    s.hatch_shadows()
    lines = h.shadow_hatch_lines
    assert lines and all(np.allclose(l[:, 1], l[0, 1]) for l in lines if len(l) == 2)
    # les hachures sont dans l'ombre, pas dans la forme
    from shapely.geometry import LineString
    word = h.page_polygon(h.poly_selection[0])
    assert all(LineString(l).intersection(word).length < 0.5 for l in lines)
    assert len(h.hatches()) == len(lines)                 # comptées avec les hachures
    # elles suivent l'ombre, se gardent si on la règle, partent avec elle
    n = len(lines)
    s.shadow.distance = 10
    s.shadow_selection(tag="x")
    assert len(h.shadow_hatch_lines) > 0 and h.shadows[0].hatch is not None
    t = Session.load_project(s.save_project(tmp_path / "o.AAD"))
    assert t.hatcher.shadows[0].hatch == h.shadows[0].hatch
    assert len(t.hatcher.shadow_hatch_lines) == len(h.shadow_hatch_lines)
    (k, path, st), = s.make_gcode(["svgfill"])
    assert st.pen_changes == 1                            # hachures d'ombre : 1er stylo
    s.hatch_shadows(False)
    assert not h.shadow_hatch_lines
    s.undo_svg()
    assert h.shadow_hatch_lines and n


# ------------------------------------------------------- dossier de projet
def _photo(path, w=400, h=300):
    from PIL import Image
    a = np.zeros((h, w, 3), np.uint8)
    a[:, : w // 2] = 255
    a[h // 3: 2 * h // 3, w // 4: 3 * w // 4] = 90
    Image.fromarray(a).save(path)
    return path


def test_project_folder_holds_everything(tmp_path):
    s = Session.create_project(tmp_path / "travaux", "Mon projet")
    folder = tmp_path / "travaux" / "Mon projet"
    assert s.output_dir == folder and (folder / "Mon projet.AAD").exists()
    with pytest.raises(FileExistsError):
        Session.create_project(tmp_path / "travaux", "Mon projet")
    src = _photo(tmp_path / "ailleurs.png")
    s.open_image(src)
    assert s.image_path == folder / "ailleurs.png" and s.image_path.exists()
    r = s.make_outline()
    assert r.svg_path.parent == folder
    (k, g, _), = s.make_gcode([r.kind])
    assert g.parent == folder
    s.save_project(s.project_file)

    # rouvert depuis un dossier déplacé : les fichiers suivent
    moved = tmp_path / "déplacé"
    folder.rename(moved)
    t = Session.load_project(moved / "Mon projet.AAD")
    assert t.output_dir == moved and t.image_path == moved / "ailleurs.png"
    assert t.image is not None and r.kind in t.results

    # enregistrer sous : nouveau dossier, sources copiées
    f = t.move_project(tmp_path / "autre", "Copie")
    assert f == tmp_path / "autre" / "Copie" / "Copie.AAD" and f.exists()
    assert (tmp_path / "autre" / "Copie" / "ailleurs.png").exists()
    assert (tmp_path / "autre" / "Copie" / f"Copie_{r.svg_path.name.split('_', 2)[-1]}").exists() \
        or any(p.suffix == ".svg" for p in (tmp_path / "autre" / "Copie").iterdir())


def test_image_framing(tmp_path):
    s = Session.create_project(tmp_path, "Cadre")
    s.open_image(_photo(tmp_path / "p.png"))
    base = s.layout().image_rect_mm
    s.frame_image(zoom=0.5, offset=(10.0, -5.0))
    x, y, w, h = s.layout().image_rect_mm
    assert w == pytest.approx(base[2] / 2) and h == pytest.approx(base[3] / 2)
    cx = x + w / 2 - (base[0] + base[2] / 2)
    assert cx == pytest.approx(10.0)
    s.make_outline()
    s.frame_image(rotation=90.0)                      # les pixels changent : tracés à refaire
    assert s.image.shape[0] > s.image.shape[1] or s.image.shape[0] == s.image.shape[1] \
        or "outline" not in s.results
    assert "outline" not in s.results
    x, y, w, h = s.layout().image_rect_mm
    s.crop_image_mm((x, y, x + w / 2, y + h))         # moitié gauche
    assert s.image_crop is not None
    assert s.image_crop[2] - s.image_crop[0] == pytest.approx(0.5, abs=0.02)
    s.save_project(s.project_file)
    t = Session.load_project(s.project_file)
    assert (t.image_rotation, t.image_crop, t.image_zoom) == \
        (s.image_rotation, s.image_crop, s.image_zoom)
    assert t.image.shape == s.image.shape


def test_stl_hidden_lines_export_and_project(tmp_path):
    from assistant_artistique import stl3d
    s = Session.create_project(tmp_path, "Objet")
    f = tmp_path / "deux.stl"
    tris = np.concatenate([stl3d.box_tris(0, 0, 0, 40, 40, 40),
                           stl3d.box_tris(10, 10, 40, 30, 30, 60)])
    stl3d.write_stl(f, tris)
    m = s.open_stl(f)
    assert s.stl_path == tmp_path / "Objet" / "deux.stl" and m.n_faces == 24
    s.set_stl_view(view="Dessus")
    top = s.stl_lines()
    # vu de dessus : le grand carré et le petit, rien de caché à dessiner
    pts = np.concatenate(top)
    W, H = s.page_mm
    assert pts.min() >= 0 and pts[:, 0].max() <= W and pts[:, 1].max() <= H
    s.set_stl_view(view="Face")
    face = s.stl_lines()
    total = sum(float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum()) for p in face)
    pr = s.stl_projection()
    k = pr.scale
    # face : contour du grand carré (4×40) + petit (3 côtés × 20), et l'arête du bas du
    # petit, qui se superpose au haut du grand
    assert (220 - 3) * k <= total <= (240 + 3) * k
    r = s.export_stl()
    assert r.svg_path == tmp_path / "Objet" / "Objet_stl.svg" and r.svg_path.exists()
    (kind, g, _), = s.make_gcode(["stl"])
    assert g.exists()
    s.set_stl_view(width_mm=50.0)
    pr = s.stl_projection()
    assert np.ptp(pr.xy[:, 0]) == pytest.approx(50.0, abs=0.1)
    s.save_project(s.project_file)
    t = Session.load_project(s.project_file)
    assert t.stl_view == s.stl_view and "stl" in t.results
    assert len(t.stl_lines()) == len(s.stl_lines())          # maillage relu à la demande


def test_stl_sphere_occlusion():
    from assistant_artistique import stl3d
    mesh = stl3d.Mesh(stl3d.sphere_tris(0, 0, 0, 30, 32))
    pr = stl3d.Projection(mesh, stl3d.StlView(), (210.0, 297.0), 10.0)
    lines = stl3d.hidden_lines(pr, 90.0)              # seul le contour apparent
    pts = np.concatenate(lines)
    c = (pts.max(axis=0) + pts.min(axis=0)) / 2
    rad = np.hypot(*(pts - c).T)
    assert rad.min() > 0.9 * rad.max()                # un cercle, pas de lignes au centre


def test_svg_extrusion(tmp_path):
    from assistant_artistique import stl3d
    svg = tmp_path / "formes.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="50mm" '
                   'viewBox="0 0 100 50"><rect x="0" y="0" width="40" height="40"/>'
                   '<rect x="10" y="10" width="20" height="20"/>'
                   '<path d="M50 45 L95 45" fill="none" stroke="black"/></svg>')
    s = Session.create_project(tmp_path, "Relief")
    m = s.open_svg_extrude(svg, depth_mm=5.0)
    assert s.stl_svg == tmp_path / "Relief" / "formes.svg"
    assert s.stl_path == tmp_path / "Relief" / "formes_extrusion.stl" and s.stl_path.exists()
    v, f = m.vertices, m.faces
    solid = np.ones(len(f), bool)
    solid[m.edge_faces[m.edge_faces[:, 1] < 0, 0]] = False             # sans la paroi
    fs = f[solid]
    vol = np.einsum("ij,ij->i", v[fs[:, 0]], np.cross(v[fs[:, 1]], v[fs[:, 2]])).sum() / 6
    assert vol == pytest.approx((40 * 40 - 20 * 20) * 5, rel=1e-3)   # le carré est troué
    assert np.ptp(v[:, 2]) == pytest.approx(5.0)
    # le trait ouvert est une paroi : 4 bords libres, le solide n'en a aucun
    assert (m.edge_faces[:, 1] < 0).sum() == 4
    s.set_stl_view(view="Dessus")
    assert s.stl_lines()
    m2 = s.set_extrude(bevel_mm=1.0)
    v, f = m2.vertices, m2.faces
    solid = np.ones(len(f), bool)
    solid[m2.edge_faces[m2.edge_faces[:, 1] < 0, 0]] = False
    fs = f[solid]
    vol2 = np.einsum("ij,ij->i", v[fs[:, 0]], np.cross(v[fs[:, 1]], v[fs[:, 2]])).sum() / 6
    assert vol2 < vol and s.stl_view.rx == 0.0                         # vue gardée
    with pytest.raises(ValueError):
        s.set_extrude(depth_mm=0)
    assert s.stl_extrude.depth_mm == 5.0
    r = s.export_stl()
    assert r.svg_path.exists() and "formes.svg" in r.desc
    s.save_project(s.project_file)
    t = Session.load_project(s.project_file)
    assert t.stl_svg == s.stl_svg and t.stl_extrude == s.stl_extrude
    t.set_extrude(depth_mm=8.0)
    assert np.ptp(t.stl_mesh.vertices[:, 2]) == pytest.approx(8.0)
    s.open_stl(t.stl_path)                                             # un vrai STL : plus d'extrusion
    assert s.stl_svg is None


def test_line_drawing_faces_shadow_hatch_union(tmp_path):
    """Un dessin fait de segments (export STL) : les surfaces qu'ils entourent
    sont des formes, qu'on peut ombrer, hachurer et unir."""
    from assistant_artistique import stl3d
    s = Session.create_project(tmp_path, "Traits")
    f = tmp_path / "cube.stl"
    stl3d.write_stl(f, stl3d.box_tris(0, 0, 0, 30, 30, 30))
    s.open_stl(f)
    r = s.export_stl()
    assert not any(len(p) > 3 and np.hypot(*(p[0] - p[-1])) < 0.3 for p in r.drawing_mm)
    s.open_svg(r.svg_path)
    h = s.hatcher
    ids = h.polygon_ids()
    assert len(ids) == 3                                 # les 3 faces visibles du cube
    for pid in ids:
        q = h.page_polygon(pid).representative_point()
        assert h.toggle_polygon(q.x, q.y) == pid
    s.shadow_selection()
    assert h.shadows and h._shadow_lines()
    s.hatch_polygons()
    assert len(h.filled_labels()) == 3 and h.hatches()
    s.hatch_polygons(remove=True)
    assert not h.filled_labels()
    s.save_project(s.project_file)
    t = Session.load_project(s.project_file)
    assert t.hatcher.shadows[0].owners == h.shadows[0].owners
    # union de deux faces : l'arête commune disparaît, une seule forme reste
    h.clear_poly_selection()
    for pid in ids[:2]:
        q = h.page_polygon(pid).representative_point()
        h.toggle_polygon(q.x, q.y)
    area = sum(h.page_polygon(p).area for p in ids[:2])
    s.union_selection()
    assert len(h.polygon_ids()) == 2
    (new,) = h.selected_polygons()
    assert h.page_polygon(new).area == pytest.approx(area, rel=0.01)
    assert all(len(sh.owners) == 3 - 1 for sh in h.shadows)   # ombre suivie
    assert h.undo() and len(h.polygon_ids()) == 3


def test_export_extrusion_stl(tmp_path):
    from assistant_artistique import stl3d
    svg = tmp_path / "carre.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="50mm" height="50mm" '
                   'viewBox="0 0 50 50"><rect x="5" y="5" width="40" height="30"/></svg>')
    s = Session.create_project(tmp_path, "Relief")
    with pytest.raises(RuntimeError):
        s.export_extrusion_stl()
    s.open_svg_extrude(svg, depth_mm=4.0)
    out = s.export_extrusion_stl()
    assert out == tmp_path / "Relief" / "Relief_carre_extrusion.stl"
    tris = stl3d.read_stl(out)
    pts = tris.reshape(-1, 3)
    assert np.ptp(pts, axis=0) == pytest.approx([40, 30, 4], abs=1e-3)   # en mm
    other = s.export_extrusion_stl(tmp_path / "ailleurs" / "piece")
    assert other.suffix == ".stl" and other.exists()


def test_flow_hatch_follows_guides():
    from assistant_artistique import flowhatch
    res = 0.1
    mask = np.zeros((600, 600), np.uint8)
    mask[50:550, 50:550] = 1
    guide = np.c_[np.linspace(10, 50, 50), np.full(50, 30.0)]          # horizontal
    lines = flowhatch.flow_hatch_mask(mask, res, [guide], 2.0, connect=False)
    assert len(lines) > 10
    for l in lines:                                                     # dans la surface
        assert l.min() >= 5 - 0.2 and l.max() <= 55 + 0.2
    # en travers d'un guide horizontal : des hachures verticales
    d = np.concatenate([np.diff(l, axis=0) for l in lines])
    assert np.abs(d[:, 1]).sum() > 20 * np.abs(d[:, 0]).sum()
    # écart régulier : des lignes voisines restent à plus de la moitié de l'écart
    xs = sorted(float(np.median(l[:, 0])) for l in lines if np.ptp(l[:, 1]) > 30)
    assert np.min(np.diff(xs)) > 1.0
    # trait continu : les hachures sont reliées en un seul trait fluide
    joined = flowhatch.flow_hatch_mask(mask, res, [guide], 2.0)
    assert len(joined) <= 2
    total = sum(np.hypot(*np.diff(l, axis=0).T).sum() for l in lines)
    assert sum(np.hypot(*np.diff(l, axis=0).T).sum() for l in joined) >= total
    along = flowhatch.flow_hatch_mask(mask, res, [guide], 2.0, perpendicular=False,
                                      connect=False)
    d = np.concatenate([np.diff(l, axis=0) for l in along])
    assert np.abs(d[:, 0]).sum() > 20 * np.abs(d[:, 1]).sum()
    g = flowhatch.smooth_guide(np.c_[np.arange(30.0), np.tile([0.0, 0.4], 15)])
    assert np.abs(g[:, 1] - 0.2).max() < 0.3                           # tremblement lissé


def test_flow_fill_in_svg_edit(tmp_path):
    svg = tmp_path / "rond.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="100mm" '
                   'viewBox="0 0 100 100"><circle cx="50" cy="50" r="45" fill="none" '
                   'stroke="black"/></svg>')
    s = Session.create_project(tmp_path, "Flux")
    s.open_svg(svg)
    h = s.hatcher
    cx, cy = np.mean(h.corners(), axis=0)
    with pytest.raises(RuntimeError):
        s.flow_selection()
    h.toggle(cx, cy)
    with pytest.raises(RuntimeError):                                  # pas de guide
        s.flow_selection()
    assert not s.add_guide([(cx, cy), (cx + 0.2, cy)])                 # trop court
    assert s.add_guide([(cx - 40, cy + 10 * np.sin(t)) for t in np.linspace(0, 3, 30)][:0]
                       or [(cx - 40 + t, cy + 10 * np.sin(t / 10)) for t in range(80)])
    s.flow_selection()
    (f,) = h.fills
    assert f.guides and f.lines and not h.guides                       # guide utilisé
    assert h.flow_labels()
    n = len(f.lines)
    # le flux suit le SVG quand on le tourne
    s.hatcher.push_history()
    h.set_transform(rotation=90)
    assert abs(len(h.fills[0].lines) - n) <= max(3, n // 5)
    assert h.undo() and h.rotation == 0
    s.save_project(s.project_file)
    t = Session.load_project(s.project_file)
    tf = t.hatcher.fills[0]
    # (recalculé à la réouverture : ±1 ligne selon les arrondis de la machine)
    assert tf.guides and abs(len(tf.lines) - len(h.fills[0].lines)) <= 2 and tf.perpendicular
    s.reset_svg()
    assert s.hatcher is None and "svgfill" not in s.results


def test_stl_to_svg_edit(tmp_path):
    from assistant_artistique import stl3d
    s = Session.create_project(tmp_path, "Envoi")
    f = tmp_path / "cube.stl"
    stl3d.write_stl(f, stl3d.box_tris(0, 0, 0, 30, 30, 30))
    s.open_stl(f)
    r = s.stl_to_svg_edit()
    assert r.kind == "svgfill" and s.hatcher is not None
    assert len(s.hatcher.polygon_ids()) == 3                           # faces sélectionnables


def test_outline_smoothing(tmp_path):
    from assistant_artistique.geometry import smooth_polyline, resample_uniform
    sq = resample_uniform(np.array([[0, 0], [100, 0], [100, 100], [0, 100], [0, 0]], float), 20)
    soft = smooth_polyline(sq, 1.0)
    assert np.allclose(soft[0], soft[-1])                               # reste fermé
    # angles adoucis : plus aucun virage brusque
    v = np.diff(soft, axis=0)
    a = np.degrees(np.abs(np.angle(np.exp(1j * np.diff(np.arctan2(v[:, 1], v[:, 0]))))))
    assert a.max() < 30
    assert np.array_equal(smooth_polyline(sq, 0), sq)
    op = np.array([[0, 0], [30, 0], [30, 30], [60, 30]], float)
    q = smooth_polyline(op, 1.0)
    assert np.allclose(q[0], op[0]) and np.allclose(q[-1], op[-1])     # extrémités fixes
    s = Session(output_dir=tmp_path)
    s.open_image(_photo(tmp_path / "p.png"))
    s.params.simplify = 10
    def sharpest(d):
        out = 0.0
        for p in d:
            v = np.diff(p, axis=0)
            v = v[np.hypot(*v.T) > 1e-9]
            if len(v) > 1:
                t = np.arctan2(v[:, 1], v[:, 0])
                out = max(out, float(np.degrees(np.abs(np.angle(np.exp(1j * np.diff(t))))).max()))
        return out
    a0 = sharpest(s.make_outline().drawing)
    s.params.outline_smooth = 80
    a1 = sharpest(s.make_outline().drawing)
    assert a0 >= 85 and a1 < a0 / 2                                     # coins arrondis


def test_guide_centered_in_shape(tmp_path):
    """Un guide tracé près d'un bord d'une forme allongée est ramené au milieu."""
    import cv2
    from assistant_artistique import flowhatch
    res = 0.1
    mask = np.zeros((400, 1000), np.uint8)
    mask[120:280, 50:950] = 1                                        # bande de 16 mm
    labels = cv2.connectedComponents(mask, connectivity=4)[1]
    g = np.c_[np.linspace(10, 90, 40), np.full(40, 13.5)]             # 6,5 mm du centre
    c = flowhatch.center_guide(g, labels, res)
    assert np.abs(c[3:-3, 1] - 20.0).max() < 0.3
    # dans l'Édition SVG : clic par clic, puis lissé et recentré
    svg = tmp_path / "bande.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="200mm" height="40mm" '
                   'viewBox="0 0 200 40"><path d="M10 10 L190 10 L190 30 L10 30 Z" '
                   'fill="none" stroke="black"/></svg>')
    s = Session.create_project(tmp_path, "Bande")
    s.open_svg(svg)
    h = s.hatcher
    pts = [h.to_page((x, 12)) for x in (20, 70, 120, 180)]           # près du bord haut
    assert s.add_guide(pts)
    gp = h.guide_lines()[0]
    mid = [h.to_source(q)[1] for q in gp[3:-3]]
    assert np.abs(np.array(mid) - 20).max() < 0.6
    assert s.add_guide(pts, center=False)
    raw = [h.to_source(q)[1] for q in h.guide_lines()[1]]
    assert np.abs(np.array(raw) - 12).max() < 0.6


# ------------------------------------------------------- surface de travail
def test_work_area_limits_placement_and_gcode(tmp_path):
    from assistant_artistique import gcode, stl3d
    s = Session(output_dir=tmp_path)
    s.params.paper = "A3"                                   # 297 × 420 mm
    s.open_image(_photo(tmp_path / "p.png"))
    assert s.work_area() is None
    s.gcode.origin = "bottom_left"
    s.set_work_area(max_y=390)                              # le traceur ne va pas au-delà
    x0, y0, x1, y1 = s.work_area()
    assert (x0, x1) == (0, 297) and (y0, y1) == pytest.approx((30, 420))
    r = s.make_outline()
    pts = np.vstack(r.drawing_mm)
    assert pts[:, 1].min() >= 30 - 1e-6                     # dans la zone atteinte
    (_, _, st), = s.make_gcode([r.kind])
    assert st.outside_mm == 0
    s.gcode.max_y = 200                                     # plus petite que le dessin placé
    (_, g, st), = s.make_gcode([r.kind])
    assert st.outside_mm > 0 and "ATTENTION" in g.read_text()
    assert "hors de la surface de travail" in st.summary()
    # origine en haut à gauche, avec un décalage
    prm = gcode.GcodeParams(origin="top_left", offset_x=10, max_x=300, max_y=0)
    assert gcode.reach_rect(prm, (297, 420))[0] == -10 and \
        gcode.reach_rect(prm, (297, 420))[2] == 290
    # le SVG édité et l'objet STL sont aussi placés dans la surface
    svg = tmp_path / "carre.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="100mm" '
                   'viewBox="0 0 100 100"><rect x="0" y="0" width="100" height="100" '
                   'fill="none" stroke="black"/></svg>')
    s.set_work_area(max_y=300)
    s.open_svg(svg)
    assert np.vstack(s.hatcher.drawing)[:, 1].min() >= 120 - 1e-6
    f = tmp_path / "cube.stl"
    stl3d.write_stl(f, stl3d.box_tris(0, 0, 0, 30, 30, 30))
    s.open_stl(f)
    assert s.stl_projection().xy[:, 1].min() >= 120 - 1e-6


def test_mix_vectorisations(tmp_path):
    s = Session(output_dir=tmp_path)
    s.open_image(_photo(tmp_path / "p.png"))
    with pytest.raises(RuntimeError):
        s.mix_vectors(["outline", "lines"])                 # pas encore calculées
    s.make_outline()
    s.make_lines()
    assert set(s.vector_parts) == {"outline", "lines"} and s.last_vector == "lines"
    with pytest.raises(RuntimeError):
        s.mix_vectors(["outline"])
    r = s.mix_vectors(["outline", "lines"], "zone", 1.0)
    assert r.kind == "mix" and s.last_vector == "mix"
    assert r.svg_path.name == "p_vectorisation.svg"
    n_none = len(s.mix_vectors(["outline", "lines"], "none").drawing)
    assert n_none == len(s.vector_parts["outline"][0]) + len(s.vector_parts["lines"][0])
    # le mix sert à l'Assemblage et au GCODE comme une vectorisation
    assert "vector" in s.merge_available()
    (k, _g, _st), = s.make_gcode(["mix"])
    assert k == "mix"
    t = Session.load_project(s.save_project(tmp_path / "m.AAD"))
    assert set(t.vector_parts) == {"outline", "lines"} and t.mix_selection["order"] == \
        ["outline", "lines"]
    s.frame_image(rotation=10)                               # nouvelle image : tout à refaire
    assert not s.vector_parts


def test_art_placement_3d(tmp_path):
    s = Session(output_dir=tmp_path)
    r0 = s.make_art()
    b0 = np.vstack(r0.drawing_mm)
    w0 = np.ptp(b0[:, 0])
    r = s.set_art_place(scale=0.5)
    assert np.ptp(np.vstack(r.drawing_mm)[:, 0]) == pytest.approx(w0 / 2, rel=0.02)
    r = s.set_art_place(scale=1.0, offset=(20.0, 0.0))
    assert np.vstack(r.drawing_mm)[:, 0].min() == pytest.approx(b0[:, 0].min() + 20, abs=0.1)
    # rotation X de 60° : le dessin est écrasé verticalement (cos 60° = 0,5)
    r = s.set_art_place(offset=(0.0, 0.0), rx=60)
    b = np.vstack(r.drawing_mm)
    assert np.ptp(b[:, 1]) == pytest.approx(np.ptp(b0[:, 1]) * 0.5, rel=0.03)
    assert np.ptp(b[:, 0]) == pytest.approx(w0, rel=0.03)
    # perspective : le haut et le bas n'ont plus la même largeur
    r = s.set_art_place(perspective=80)
    b = np.vstack(r.drawing_mm)
    top = b[b[:, 1] < np.percentile(b[:, 1], 10)]
    bot = b[b[:, 1] > np.percentile(b[:, 1], 90)]
    assert abs(np.ptp(top[:, 0]) - np.ptp(bot[:, 0])) > 2
    # trop grande : coupée au bord de la feuille
    r = s.set_art_place(rx=0, perspective=0, scale=4.0)
    b = np.vstack(r.drawing_mm)
    pw, ph = s.page_mm
    assert b.min() >= -1e-6 and b[:, 0].max() <= pw + 1e-6 and b[:, 1].max() <= ph + 1e-6
    assert "placement" in r.desc
    t = Session.load_project(s.save_project(tmp_path / "a.AAD"))
    assert t.art_place == s.art_place
    r = s.set_art_place(reset=True)
    assert np.allclose(np.vstack(r.drawing_mm), b0)


def test_merge_pens(formes, tmp_path):
    s = _svg_session(tmp_path, formes)
    s.merge_pens.update(svg_hatch=3, svg_contours=1, art=5)
    s.merge_layers(order=["svg", "art"], boolean_op="none")
    pens = [n for n, _d in s.merge_pen_layers]
    assert pens == sorted(pens) and set(pens) == {1, 3, 5}
    svg = s.results["merge"].svg_path.read_text()
    assert svg.count("<g ") == 3 and "#d62828" in svg and "Stylo 5" in svg
    (_, g, st), = s.make_gcode(["merge"])
    assert st.pen_changes == 2 and "Stylo 3 (rouge)" in g.read_text()
    s.merge_pens = {k: 1 for k in s.merge_pens}             # un seul stylo : pas de pause
    s.merge_layers(order=["svg", "art"], boolean_op="none")
    (_, g, st), = s.make_gcode(["merge"])
    assert st.pen_changes == 0 and "<g " not in s.results["merge"].svg_path.read_text()


def test_stl_barcode_fill(tmp_path):
    from assistant_artistique import stl3d
    s = Session(output_dir=tmp_path)
    f = tmp_path / "cube.stl"
    stl3d.write_stl(f, stl3d.box_tris(0, 0, 0, 30, 30, 30))
    s.open_stl(f)
    s.set_stl_view(view="Iso")
    base = s.stl_lines()
    s.set_stl_fill(enabled=True, faces="top", angle=0, spacing=1.0, randomness=0)
    top = s.stl_lines()[len(base):]
    assert top and all(abs(l[0][1] - l[-1][1]) < 1e-6 for l in top)     # horizontaux
    pr = s.stl_projection()
    faces = stl3d.visible_faces(pr, base)
    assert len(faces) == 3                                              # 3 faces du cube
    s.set_stl_fill(faces="all")
    allf = s.stl_lines()[len(base):]
    assert len(allf) > len(top)
    # écart régulier puis aléatoire : même densité moyenne, écarts plus variés
    s.set_stl_fill(faces="top", angle=90)
    reg = s.stl_lines()[len(base):]
    s.set_stl_fill(randomness=100)
    rnd = s.stl_lines()[len(base):]
    gaps = lambda ls: np.diff(np.unique(np.round([l[0][0] for l in ls], 6)))  # noqa: E731
    assert np.std(gaps(rnd)) > 3 * np.std(gaps(reg))
    assert 0.5 < len(rnd) / len(reg) < 2
    r = s.export_stl()
    assert "remplissage" in r.desc
    t = Session.load_project(s.save_project(tmp_path / "s.AAD"))
    assert t.stl_fill == s.stl_fill


def test_pens_per_tab_and_merge_reset(formes, tmp_path):
    from assistant_artistique.pipeline import pen_color
    s = _svg_session(tmp_path, formes)
    # chaque tracé dans la couleur de son stylo : SVG, et GCODE en un passage
    s.set_pen("vector", 3)
    assert 'stroke="#d62828"' in s.results["lines"].svg_path.read_text()
    assert s.pen_layers("lines")[0][0] == 3 and pen_color(1) == "#010101"
    (_, _g, st), = s.make_gcode(["lines"])
    assert st.pen_changes == 0
    # le SVG édité : un calque par stylo ; GCODE dans l'ordre des stylos
    s.set_pen("svg_hatch", 4)
    s.set_pen("svg_contours", 2)
    pens = [n for n, _d in s.pen_layers("svgfill")]
    assert pens == [2, 4]
    text = s.results["svgfill"].svg_path.read_text()
    assert text.count("<g ") == 2 and "#2a9d3c" in text
    (_, g, st), = s.make_gcode(["svgfill"])
    assert st.pen_changes == 1 and "Stylo 4 (vert)" in g.read_text()
    # reset de l'assemblage
    s.merge_pens["art"] = 6
    s.merge_layers(order=["svg", "art"], boolean_op="none")
    assert "merge" in s.results and "art_cut" in s.results
    s.reset_merge()
    assert not {"merge", "art_cut", "vector_cut", "svg_cut"} & set(s.results)
    assert s.merge_selection is None and s.merge_pens["art"] == 1
    assert s.merge_pens["vector"] == 1                    # remis par défaut


def test_water_drips(formes, tmp_path):
    from assistant_artistique import svgedit
    s = Session(output_dir=tmp_path)
    s.open_svg(formes)
    h = s.hatcher
    with pytest.raises(RuntimeError):
        s.drip_selection()                                   # aucune forme choisie
    rect = h.toggle_polygon(*h.to_page((40, 40)))            # le rectangle
    assert rect
    before = len(h.drawing)
    s.drip_selection(count=3, length_min=8, length_max=12, width=3, inside=False, seed=2)
    mine = [d for d in h.drips if d.owner == rect]
    assert len(mine) == 3 and all(not d.inside for d in mine)
    assert h.drip_lines and len(h.drawing) > before
    g = h.base_polygon(rect)
    # à l'extérieur, sous le bord du bas : les gouttes pendent sous la forme
    for d in mine:
        sh = h.drip_shape(d)
        assert sh.bounds[3] > g.bounds[3] + 4 and 8 * 0.9 <= sh.bounds[3] - g.bounds[3] <= 13
    # le bout de contour recouvert par une goutte est effacé
    from shapely.geometry import LineString
    body = [p for p in h.drawing[:len(h.drawing) - len(h.drip_lines) - len(h.shadow_lines)
                                 - len(h.border_lines)]]
    neck = h.drip_shape(mine[0]).buffer(-0.05)
    assert not any(LineString(p).intersects(neck) for p in body if len(p) > 1)
    # une goutte se déplace le long du contour, et ⌘Z la remet
    i = h.drips.index(mine[0])
    a0 = h.drip_anchor(h.drips[i])
    s.move_drip(i, a0[0] + 15, a0[1])
    a1 = h.drip_anchor(h.drips[i])
    assert a1[0] == pytest.approx(a0[0] + 15, abs=0.2) and a1[1] == pytest.approx(a0[1], abs=0.2)
    assert h.undo() and np.allclose(h.drip_anchor(h.drips[i]), a0)
    # à l'intérieur : elles coulent dans la forme depuis le bord du haut
    s.drip_selection(inside=True, count=2, seed=5)
    mine = [d for d in h.drips if d.owner == rect]
    assert len(mine) == 2 and all(d.inside for d in mine)
    for d in mine:
        sh = h.drip_shape(d)
        assert sh.bounds[3] < g.bounds[3] and sh.bounds[1] < g.bounds[1] + 0.5
    # gardées dans le projet ; retirées ; disparaissent avec leur forme
    t = Session.load_project(s.save_project(tmp_path / "d.AAD"))
    assert len(t.hatcher.drips) == len(h.drips) and t.drip.inside
    s.undrip_selection()
    assert not [d for d in h.drips if d.owner == rect]
    s.drip_selection(inside=False)
    h.toggle_polygon(*h.to_page((130, 60)))                  # + le cercle
    s.union_selection()
    assert not [d for d in h.drips if d.owner == rect]


def test_3d_shadow(tmp_path):
    from assistant_artistique import stl3d
    s = Session(output_dir=tmp_path)
    f = tmp_path / "cube.stl"
    stl3d.write_stl(f, stl3d.box_tris(0, 0, 0, 30, 30, 30))
    s.open_stl(f)
    s.set_stl_view(view="Face")                              # un carré vu de face
    obj, sh = s.stl_parts()
    assert sh == []
    s.set_stl_shadow(enabled=True, distance=10, angle=0)     # vers la droite
    obj, sh = s.stl_parts()
    pts = np.vstack(sh)
    lo, hi = np.vstack(obj).min(axis=0), np.vstack(obj).max(axis=0)
    # l'ombre dépasse à droite de 10 mm, rien n'est dessiné sous l'objet
    assert pts[:, 0].max() == pytest.approx(hi[0] + 10, abs=0.3)
    inside = (pts[:, 0] > lo[0] + 0.5) & (pts[:, 0] < hi[0] - 0.5) & \
        (pts[:, 1] > lo[1] + 0.5) & (pts[:, 1] < hi[1] - 0.5)
    assert not inside.any()
    n_plain = len(sh)
    s.set_stl_shadow(hatch=True, hatch_spacing=1.0, hatch_angle=90)
    _obj, sh2 = s.stl_parts()
    assert len(sh2) > n_plain + 5
    # dans le SVG (calque du stylo de l'ombre), pas dans le STL de l'extrusion
    s.merge_pens["stl_shadow"] = 3
    r = s.export_stl()
    assert s.stl_split == len(obj) and "ombre" in r.desc
    assert [n for n, _d in s.pen_layers("stl")] == [1, 3]
    assert "#d62828" in r.svg_path.read_text()
    t = Session.load_project(s.save_project(tmp_path / "o.AAD"))
    assert t.stl_shadow == s.stl_shadow and t.stl_split == s.stl_split
    svg = tmp_path / "carre.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="40mm" height="40mm" '
                   'viewBox="0 0 40 40"><rect x="5" y="5" width="30" height="30"/></svg>')
    s.open_svg_extrude(svg, depth_mm=5)
    out = s.export_extrusion_stl()
    tris = stl3d.read_stl(out).reshape(-1, 3)
    assert np.ptp(tris, axis=0) == pytest.approx([30, 30, 5], abs=1e-3)   # sans ombre


def test_drips_are_part_of_the_shape(formes, tmp_path):
    from shapely.geometry import LineString
    s = Session(output_dir=tmp_path)
    s.open_svg(formes)
    h = s.hatcher
    rect = h.toggle_polygon(*h.to_page((40, 40)))
    base = h.base_polygon(rect)
    s.drip_selection(count=4, length_min=8, length_max=16, width=4, inside=False, seed=3)
    mine = [d for d in h.drips if d.owner == rect]
    # tailles toutes différentes
    assert len({round(d.width, 3) for d in mine}) == len(mine)
    assert len({round(d.length, 3) for d in mine}) == len(mine)
    # la forme comprend ses gouttes : surface plus grande, plus basse
    g = h.page_polygon(rect)
    assert g.area > base.area and g.bounds[3] > base.bounds[3] + 5
    # l'ombre suit les gouttes : elle descend sous la goutte la plus longue
    s.shadow.distance, s.shadow.angle = 5.0, 90.0
    s.shadow_selection()
    low = max(p[:, 1].max() for p in h.shadow_lines)
    assert low == pytest.approx(g.bounds[3] + 5, abs=0.3)
    # tout en courbes : pas de long segment droit dans le contour des gouttes
    for p in h.drip_lines:
        seg = np.hypot(*np.diff(p, axis=0).T)
        assert seg.max() < 2.0
    # une goutte ne remonte jamais : glissée sur le bord du haut, elle reste en bas
    i = h.drips.index(mine[0])
    t = h.drip_t_at(i, *h.to_page((40, 9)))             # près du bord du haut
    assert h._drip_ok(rect, t, False)
    a = np.array(h._ring(rect)[0].interpolate(t, normalized=True).coords[0])
    assert a[1] == pytest.approx(base.bounds[3], abs=0.5)
    # à l'intérieur, la forme est creusée
    s.drip_selection(inside=True, count=2, seed=1)
    assert h.page_polygon(rect).area < base.area
    for d in h.drips:
        sh = h.drip_shape(d)
        assert sh.bounds[3] < base.bounds[3]                       # reste dans la forme
    # l'union garde les gouttes dans le nouveau contour (elles en font partie)
    s.drip_selection(inside=False, count=3, seed=2)
    before = h.page_polygon(rect).bounds[3]
    h.toggle_polygon(*h.to_page((130, 60)))
    s.union_selection()
    news = h.selected_polygons()
    assert news and not h.drips                          # gouttes intégrées au contour
    assert max(h.page_polygon(n).bounds[3] for n in news) >= before - 0.3
    assert any(LineString(p).length > 0 for p in h.drawing)


def test_sketch_lines_follow_darkness():
    from assistant_artistique import sketch
    g = np.full((200, 300), 255, np.uint8)
    g[:, :100] = 20                                     # gauche sombre, droite blanche
    g[:, 100:200] = 150
    lines = sketch.sketch_lines(g, density=80, seg_min=3, seg_max=8, seed=3)
    assert lines and all(len(l) >= 2 for l in lines)
    pts = np.vstack(lines)
    dark, mid, white = ((pts[:, 0] < 98).sum(), ((pts[:, 0] > 102) & (pts[:, 0] < 198)).sum(),
                        (pts[:, 0] > 205).sum())
    assert dark > mid > white
    assert white < 0.03 * len(pts)
    # même graine → même résultat ; autre graine → autre tirage
    again = sketch.sketch_lines(g, density=80, seg_min=3, seg_max=8, seed=3)
    assert len(again) == len(lines) and np.allclose(again[0], lines[0])
    assert sketch.sketch_lines(np.full((50, 50), 255, np.uint8)) == []


def test_streamlines_follow_edges_and_spacing():
    from assistant_artistique import sketch
    g = np.full((240, 240), 255, np.uint8)
    yy, xx = np.mgrid[:240, :240]
    g[np.hypot(xx - 120, yy - 120) < 80] = 40           # disque sombre
    lines = sketch.streamlines(g, spacing_min=3, spacing_max=12, smooth=4)
    assert lines
    pts = np.vstack(lines)
    r = np.hypot(pts[:, 0] - 120, pts[:, 1] - 120)
    assert (r > 95).mean() < 0.05                        # rien dans le blanc
    # autour du bord du disque, les lignes tournent avec lui (tangentes au cercle)
    seg = np.vstack([np.c_[l[:-1], l[1:]] for l in lines])
    mid = (seg[:, :2] + seg[:, 2:]) / 2
    rm = np.hypot(mid[:, 0] - 120, mid[:, 1] - 120)
    ring = (rm > 60) & (rm < 78)
    d = seg[ring, 2:] - seg[ring, :2]
    radial = (mid[ring] - 120) / rm[ring, None]
    cos = np.abs((d * radial).sum(1)) / (np.linalg.norm(d, axis=1) + 1e-9)
    assert np.median(cos) < 0.3
    # pas de lignes qui se chevauchent : distance min entre points de lignes différentes
    from scipy.spatial import cKDTree
    ids = np.concatenate([np.full(len(l), i) for i, l in enumerate(lines)])
    dist, j = cKDTree(pts).query(pts, k=2)
    other = ids[j[:, 1]] != ids
    assert (dist[other, 1] > 1.0).mean() > 0.97


def test_sketch_and_streamlines_in_session(tmp_path):
    s = Session(output_dir=tmp_path)
    s.open_image(_photo(tmp_path / "p.png"))
    s.params.sketch_max_segments = 3000
    r = s.make_sketch()
    assert r.kind == "sketch" and r.svg_path.name == "p_vectorisation.svg"
    r2 = s.make_streamlines()
    assert r2.kind == "streamlines" and s.last_vector == "streamlines"
    assert {"sketch", "streamlines"} <= set(s.vector_parts)
    m = s.mix_vectors(["sketch", "streamlines"], "none")
    assert len(m.drawing) == len(r.drawing) + len(r2.drawing)
    (k, _g, _st), = s.make_gcode(["mix"])
    assert k == "mix"
    t = Session.load_project(s.save_project(tmp_path / "s.AAD"))
    assert {"sketch", "streamlines"} <= set(t.vector_parts)
    assert t.params.sketch_max_segments == 3000


def test_sketch_centered_reset_surprise_and_limit(tmp_path):
    from assistant_artistique.config import Params
    from assistant_artistique.layout import drawing_rect
    s = Session(output_dir=tmp_path)
    a = np.full((200, 400, 3), 40, np.uint8)            # image paysage, toute sombre
    from PIL import Image
    Image.fromarray(a).save(tmp_path / "large.png")
    s.open_image(tmp_path / "large.png")
    ref = drawing_rect(s.make_lines().drawing)
    s.params.sketch_max_segments = 1500
    r = s.make_sketch()
    assert sum(len(l) - 1 for l in r.drawing) <= 1500
    for res in (s.make_streamlines(), ):
        x0, y0, w, h = drawing_rect(res.drawing)
        assert abs(y0 - ref[1]) < 15 and abs(y0 + h - ref[1] - ref[3]) < 15   # même cadre
    v = s.sketch_surprise(5)
    assert v and all(getattr(s.params, k) == x for k, x in v.items())
    s.sketch_reset()
    d = Params()
    assert s.params.sketch_erase == d.sketch_erase and s.params.sketch_max_segments == 0
    # sans limite : le tracé va jusqu'à la densité
    s.params.sketch_seg_min, s.params.sketch_seg_max = 3, 6
    r = s.make_sketch()
    assert sum(len(l) - 1 for l in r.drawing) > 1500


def test_sketch_hatching_follows_start_angle():
    from assistant_artistique import sketch
    g = np.full((200, 200), 150, np.uint8)               # gris clair → hachures
    lines = sketch.sketch_lines(g, density=60, seg_min=4, seg_max=8, start_angle_min=40,
                                start_angle_max=50, delta_angle=90, shading=80,
                                shading_delta=0, seed=2)
    d = np.vstack([np.diff(l, axis=0) for l in lines])
    ang = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 180
    assert np.median(np.abs(ang - 45)) < 8


def test_lbg_more_regular_than_lloyd():
    from scipy.spatial import cKDTree
    from assistant_artistique import stipple as S
    g = np.tile(np.linspace(30, 230, 400).astype(np.uint8), (300, 1))
    cv = {}
    for m in ("lloyd", "lbg"):
        st = S.stipple(g, n_points=2500, iterations=20, method=m, r_min=1, r_max=1)
        c = st.centers
        dens = S.density_map(g)[c[:, 1].astype(int), c[:, 0].astype(int)]
        dist, _ = cKDTree(c).query(c, k=2)
        r = dist[:, 1] * np.sqrt(dens)
        cv[m] = r.std() / r.mean()
        assert abs(len(c) - 2500) < 0.15 * 2500            # LBG garde ~N points
    assert cv["lbg"] < cv["lloyd"]


def test_tsp_path_short_and_complete():
    from assistant_artistique import stipple as S
    rng = np.random.default_rng(3)
    c = rng.random((3000, 2)) * 500
    o = S.tsp_path(c, time_limit=5)
    assert sorted(o.tolist()) == list(range(3000))
    # proche de l'optimum (≈ 0,7124·√(N·A) pour des points au hasard)
    assert S.path_length(c, o) < 1.12 * 0.7124 * np.sqrt(3000 * 500 * 500)
    assert S.path_length(c, o) < 0.8 * S.path_length(c, S.hilbert_order(c))


def test_stipple_renders_voronoi_delaunay_tsp(tmp_path):
    s = Session(output_dir=tmp_path)
    s.open_image(_photo(tmp_path / "p.png"))
    s.params.stipple_points = 1500
    counts = {}
    for shape in ("circle", "tsp", "voronoi", "cells", "delaunay"):
        s.params.stipple_shape = shape
        r = s.make_stipple()
        counts[shape] = len(r.drawing)
        assert r.drawing and all(len(p) >= 2 for p in r.drawing)
    assert counts["tsp"] == 1                               # un seul trait continu
    assert counts["voronoi"] < counts["delaunay"] * 2
    assert counts["cells"] > 1000
    # longueur max : les grandes arêtes de Delaunay disparaissent
    s.params.stipple_shape = "delaunay"
    full = len(s.make_stipple().drawing)
    s.params.stipple_max_edge = 7.0
    r = s.make_stipple()
    seg = np.concatenate([np.hypot(*np.diff(p, axis=0).T) for p in r.drawing_mm])
    assert seg.max() <= 7.0 + 1e-3 and len(r.drawing) != full
    # cellules : toujours vides (hachées, elles noirciraient toute l'image)
    s.params.stipple_shape, s.params.stipple_fill = "cells", "hatched"
    s.params.stipple_max_edge = 0
    assert len(s.make_stipple().drawing) == counts["cells"]


def test_vector_surprise_all_styles(tmp_path):
    s = Session(output_dir=tmp_path)
    s.open_image(_photo(tmp_path / "p.png"))
    s.params.sketch_max_segments = 2000
    for kind in s.SURPRISE_KINDS:
        for seed in (1, 2):
            v = s.vector_surprise(kind, seed)
            assert v and all(getattr(s.params, k) == x for k, x in v.items())
        if kind == "stipple":
            s.params.stipple_points = min(s.params.stipple_points, 3000)
        if kind == "sketch":
            s.params.sketch_max_segments = 2000
        r = getattr(s, {"outline": "make_outline", "spiral": "make_spiral",
                        "lines": "make_lines", "stipple": "make_stipple",
                        "sketch": "make_sketch", "streamlines": "make_streamlines"}[kind])()
        assert r.drawing
    # deux tirages différents
    a = s.vector_surprise("stipple", 1)
    b = s.vector_surprise("stipple", 7)
    assert a != b
    with pytest.raises(ValueError):
        s.vector_surprise("mix")


def test_sketch_zones_fine_inside_coarse_outside(tmp_path):
    from assistant_artistique import sketch
    m = sketch.zone_mask((100, 200), [np.array([[0, 0], [0.5, 0], [0.5, 1], [0, 1]])], 0)
    assert m[:, :95].min() == 1 and m[:, 105:].max() == 0
    soft = sketch.zone_mask((100, 200), [np.array([[0, 0], [0.5, 0], [0.5, 1], [0, 1]])], 20)
    assert 0.3 < soft[50, 100] < 0.7                       # fondu centré sur le bord
    s = Session(output_dir=tmp_path)
    a = np.full((300, 300, 3), 70, np.uint8)
    from PIL import Image
    Image.fromarray(a).save(tmp_path / "gris.png")
    s.open_image(tmp_path / "gris.png")
    s.zone_add([(0, 0), (0.5, 0), (0.5, 1), (0, 1)])        # moitié gauche nette
    s.params.sketch_zone_feather = 0
    s.params.sketch_seg_min, s.params.sketch_seg_max = 0.5, 2
    s.set_rest_value("sketch_seg_min", 6)
    s.set_rest_value("sketch_seg_max", 12)
    r = s.make_sketch()
    x0, _y, w, _h = r.layout.image_rect_mm
    seg = np.concatenate([np.c_[(p[:-1] + p[1:]) / 2, np.hypot(*np.diff(p, axis=0).T)]
                          for p in r.drawing_mm])
    left = seg[seg[:, 0] < x0 + 0.4 * w, 2]
    right = seg[seg[:, 0] > x0 + 0.6 * w, 2]
    assert np.median(left) < 2.1 and np.median(right) > 5.5
    assert "zone" in r.desc
    assert s.zone_undo() and not s.zone_undo()
    with pytest.raises(RuntimeError):
        s.zone_add([(0.1, 0.1), (0.1001, 0.1), (0.1, 0.1001)])
    with pytest.raises(RuntimeError):
        s.zone_from_cutout()                               # pas de détourage
    s.zone_add_ellipse(0.5, 0.5, 0.2, 0.1)
    s.open_image(tmp_path / "gris.png")                     # autre image : zones effacées
    assert not s.sketch_zones


def test_zones_for_every_vectorisation(tmp_path):
    from PIL import Image
    s = Session(output_dir=tmp_path)
    yy, xx = np.mgrid[:300, :300]
    a = (120 + 80 * np.sin(xx / 7.0) * np.sin(yy / 9.0)).astype(np.uint8)
    Image.fromarray(np.dstack([a] * 3)).save(tmp_path / "motif.png")
    s.open_image(tmp_path / "motif.png")
    s.params.stipple_points = 2000
    plain = {k: getattr(s, f"make_{k}")() for k in ("outline", "spiral", "lines", "stipple",
                                                    "streamlines")}
    s.zone_add([(0, 0), (0.5, 0), (0.5, 1), (0, 1)])         # moitié gauche nette
    s.params.sketch_zone_feather = 0
    x0, _y, w, _h = plain["spiral"].layout.image_rect_mm

    def halves(r):
        if r.kind == "stipple":                  # une forme par point : on compte les formes
            pts = np.array([p.mean(axis=0) for p in r.drawing_mm])
        else:
            pts = np.vstack(r.drawing_mm)
        return pts[pts[:, 0] < x0 + 0.4 * w], pts[pts[:, 0] > x0 + 0.6 * w]

    for k in ("spiral", "lines", "stipple", "streamlines", "outline"):
        r = getattr(s, f"make_{k}")()
        assert "zone" in r.desc, k
        L, R = halves(r)
        L0, R0 = halves(plain[k])
        # à gauche, autant de détail qu'avant ; à droite, nettement moins
        assert len(R) < 0.8 * len(R0), k
        assert len(L) > 0.6 * len(L0), k
    # pointillisme : 0 point hors des zones → rien à droite
    s.set_rest_value("stipple_points", 0)
    L, R = halves(s.make_stipple())
    assert len(R) == 0 and len(L) > 0


def test_rest_settings_all_styles(tmp_path):
    from assistant_artistique.config import REST_ATTRS, REST_DEFAULTS
    s = Session(output_dir=tmp_path)
    s.open_image(_photo(tmp_path / "p.png"))
    # valeurs par défaut hors des zones : plus grossières ou identiques
    assert s.rest_value("wave_width") == REST_DEFAULTS["wave_width"]
    assert s.rest_value("distance") == s.params.distance
    assert s.rest_value("stream_gamma") == s.params.stream_gamma
    s.set_rest_value("amplitude", 9)
    assert s.rest_params().amplitude == 9 and s.params.amplitude != 9
    with pytest.raises(KeyError):
        s.set_rest_value("distance", 12)                  # commun aux deux
    for attrs in REST_ATTRS.values():
        for a in attrs:
            assert hasattr(s.params, a), a
    # tous les styles calculent avec des réglages hors zones quelconques
    s.zone_add_ellipse(0.5, 0.5, 0.25, 0.25)
    s.params.sketch_zone_feather = 200                      # fondu jusqu'à 200 mm
    for a, v in (("rounding", 100), ("flatten", 50), ("smoothing", 20), ("stream_angle", 90),
                 ("stream_white", 80), ("stream_min_length", 10), ("sketch_delta", 30),
                 ("sketch_start_min", 0), ("stipple_rmax", 3.0), ("shape_rotation", 30),
                 ("outline_blur", 6)):
        s.set_rest_value(a, v)
    s.params.sketch_max_segments = 2000
    s.params.stipple_points = 1500
    for k in ("outline", "spiral", "lines", "stipple", "sketch", "streamlines"):
        r = getattr(s, f"make_{k}")()
        assert r.drawing and "zone" in r.desc, k
    # enregistrés avec le projet
    t = Session.load_project(s.save_project(tmp_path / "r.AAD"))
    assert t.rest_value("amplitude") == 9 and t.rest_value("rounding") == 100


def test_wave_zone_amplitude_differs(tmp_path):
    from PIL import Image
    s = Session(output_dir=tmp_path)
    Image.fromarray(np.full((300, 300, 3), 60, np.uint8)).save(tmp_path / "g.png")
    s.open_image(tmp_path / "g.png")
    s.zone_add([(0, 0), (0.5, 0), (0.5, 1), (0, 1)])
    s.params.sketch_zone_feather = 0
    s.params.amplitude = 8
    s.set_rest_value("amplitude", 1)
    s.set_rest_value("wave_width", 1)
    s.set_rest_value("wave_blur", 0)
    r = s.make_lines()
    x0, _y, w, _h = r.layout.image_rect_mm
    amp = {}
    for side, lo, hi in (("in", 0.1, 0.4), ("out", 0.6, 0.9)):
        spans = []
        for p in r.drawing_mm:
            sel = p[(p[:, 0] > x0 + lo * w) & (p[:, 0] < x0 + hi * w)]
            if len(sel) > 4:
                spans.append(np.ptp(sel[:, 1]))
        amp[side] = np.median(spans)
    assert amp["in"] > 3 * amp["out"]


def test_mosaic_tiles_and_mix(tmp_path):
    from assistant_artistique import mosaic
    for n in (1, 2, 7, 13, 30):
        r = mosaic.equal_tiles(0, 0, 300, 200, n)
        a = np.array([(c - x) * (d - y) for x, y, c, d in r])
        assert len(r) == n and np.allclose(a, 60000 / n)
        rr = mosaic.random_tiles(0, 0, 300, 200, n, np.random.default_rng(n))
        b = np.array([(c - x) * (d - y) for x, y, c, d in rr])
        assert len(rr) == n and abs(b.sum() - 60000) < 1e-6
        if n >= 7:
            assert b.max() / b.min() > 1.5                    # tailles variées
    k = mosaic.assign(["a", "b", "c"], 7, np.random.default_rng(0))
    assert len(k) == 7 and set(k) == {"a", "b", "c"}
    s = Session(output_dir=tmp_path)
    s.open_image(_photo(tmp_path / "p.png"))
    s.make_spiral()
    s.make_lines()
    with pytest.raises(RuntimeError):
        s.mix_mosaic(["spiral", "stipple"], 6)                  # pointillisme pas calculé
    r = s.mix_mosaic(["spiral", "lines"], 6, "equal", gap_mm=2, frames=True, seed=4)
    assert r.kind == "mix" and "Mosaïque de 6" in r.desc
    frames = [p for p in r.drawing_mm if len(p) == 5 and np.allclose(p[0], p[-1])]
    assert len(frames) >= 6
    again = s.mix_mosaic(["spiral", "lines"], 6, "equal", gap_mm=2, frames=True, seed=4)
    assert len(again.drawing) == len(r.drawing)                 # même tirage
    x0, y0, w, h = r.layout.image_rect_mm
    pts = np.vstack(r.drawing_mm)
    assert pts[:, 0].min() >= x0 - 1e-6 and pts[:, 0].max() <= x0 + w + 1e-6
    r1 = s.mix_mosaic(["lines"], 1, "random", seed=1)
    assert len(r1.drawing) > 0
    assert s.mix_selection["mode"] == "mosaic" and s.mix_selection["mosaic"]["n"] == 1
    t = Session.load_project(s.save_project(tmp_path / "m.AAD"))
    assert t.mix_selection["mosaic"]["sizes"] == "random"


def test_mosaic_rotation(tmp_path):
    from assistant_artistique import mosaic
    s = Session(output_dir=tmp_path)
    s.open_image(_photo(tmp_path / "p.png"))
    s.make_spiral()
    s.make_lines()
    r0 = s.mix_mosaic(["spiral", "lines"], 6, "equal", 2, True, seed=4)
    assert all(t.angle == 0 for t in s.mosaic_tiles)
    r = s.mix_mosaic(["spiral", "lines"], 6, "equal", 2, True, seed=4, max_angle=10)
    angs = [t.angle for t in s.mosaic_tiles]
    assert all(abs(a) <= 10 for a in angs) and max(abs(a) for a in angs) > 2
    assert "rotation ±10°" in r.desc
    # même tirage, angle max doublé : mêmes cases, angles doublés
    s.mix_mosaic(["spiral", "lines"], 6, "equal", 2, True, seed=4, max_angle=20)
    assert np.allclose([t.angle for t in s.mosaic_tiles], np.array(angs) * 2)
    # rotation à la souris d'une case : elle passe au-dessus
    i = mosaic.tile_at(s.mosaic_tiles, *s.mosaic_tiles[2].center, s.mosaic_order)
    assert i == 2
    r2 = s.mosaic_rotate(2, 30)
    assert s.mosaic_tiles[2].angle == 30 and s.mosaic_order[-1] == 2
    assert "à la main" in r2.desc
    s.mosaic_rotate(0, -15)
    assert s.mosaic_order[-2:] == [2, 0]
    assert s.mix_selection["mosaic"]["angles"] == {"2": 30.0, "0": -15.0}
    # le bord d'une case tournée est bien tourné
    poly = s.mosaic_tiles[2].polygon()
    e = poly[1] - poly[0]
    assert abs(np.degrees(np.arctan2(e[1], e[0])) - 30) < 1e-6
    # pas de chevauchement visible : rien de la case 1 sous la case 2 (au-dessus)
    import shapely
    top = shapely.Polygon(s.mosaic_tiles[2].polygon()).buffer(-0.3)
    t = Session.load_project(s.save_project(tmp_path / "mr.AAD"))
    assert t.mix_selection["mosaic"]["angles"]["2"] == 30.0
    assert len(r0.drawing) > 0 and not top.is_empty


def test_project_extension_and_old_eatyone_files(tmp_path):
    import json
    import zipfile
    s = Session(output_dir=tmp_path)
    s.open_image(_photo(tmp_path / "p.png"))
    for name in ("a.eatyone", "b.aad", "c"):
        assert s.save_project(tmp_path / name).suffix == ".AAD"
    path = s.save_project(tmp_path / "v.AAD")
    with zipfile.ZipFile(path) as z:
        assert json.loads(z.read("project.json"))["format"] == "AAD2027"
    # un projet de l'ancienne version (EATYone, .eatyone) se rouvre
    old = tmp_path / "ancien.eatyone"
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(old, "w") as zout:
        for item in zin.namelist():
            data = zin.read(item)
            if item == "project.json":
                doc = json.loads(data)
                doc["format"] = "EATYone"
                data = json.dumps(doc).encode()
            zout.writestr(item, data)
    t = Session.load_project(old)
    assert t.image is not None
    new = Session.create_project(tmp_path / "projets", "Nouveau")
    assert (tmp_path / "projets" / "Nouveau" / "Nouveau.AAD").exists() and new.title == "Nouveau"


def test_translations_table():
    import re
    from assistant_artistique import i18n
    from assistant_artistique.i18n_en import EN
    for fr, en in EN.items():                        # mêmes parties variables
        nf = fr.replace("{{", "").replace("}}", "").count("{}")
        ne = len(re.findall(r"\{\d*\}", en.replace("{{", "").replace("}}", "")))
        assert ne <= nf, fr
    i18n.set_lang("en")
    try:
        assert i18n.tr("Ouvrir une image…") == "Open an image…"
        assert i18n.tr("3 formes sélectionnées") == "3 shapes selected"
        assert i18n.tr("Erreur : Rien à tracer : l'image est trop claire pour ces réglages.") \
            == "Error: Nothing to draw: the image is too light for these settings."
        assert i18n.tr("Mosaïque de 6 cases (tailles égales) : Spirale, Lignes") == \
            "Mosaic of 6 cells (equal sizes): Spiral, Lines"
        assert i18n.tr("Pointillisme adaptatif  ✓") == "Adaptive stippling  ✓"
        assert i18n.tr("/Users/moi/Mon projet.AAD") == "/Users/moi/Mon projet.AAD"
        assert i18n.tr("3.5 mm") == "3.5 mm"
    finally:
        i18n.set_lang("fr")
    assert i18n.tr("Ouvrir une image…") == "Ouvrir une image…"

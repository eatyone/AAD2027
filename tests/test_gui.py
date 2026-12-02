"""Interface : onglets, outils de l'Édition SVG, projet (écran virtuel)."""

import os
import tempfile
import time

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp()    # projets récents : pas ceux de l'utilisateur
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from assistant_artistique import gui  # noqa: E402
from assistant_artistique.pipeline import Session  # noqa: E402

FORMES = """<svg xmlns="http://www.w3.org/2000/svg" width="180mm" height="120mm"
viewBox="0 0 180 120"><rect x="10" y="10" width="60" height="40" fill="none" stroke="black"/>
<circle cx="130" cy="60" r="40" fill="none" stroke="black"/></svg>"""


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(app, tmp_path):
    w = gui.MainWindow(Session(output_dir=tmp_path / "out"))
    w._no_confirm = True
    w.resize(1300, 900)
    w.show()
    app.processEvents()
    yield w
    w.close()


def wait(app, w):
    for i in range(3000):
        app.processEvents()
        if not w._busy_now:
            break
        if i > 50:
            time.sleep(0.005)
        time.sleep(0.02)
    app.processEvents()


def test_tabs(win, app):
    names = [win.tabs.tabText(i) for i in range(win.tabs.count())]
    assert names == ["Projet", "Image", "Vectorisation", "Création", "Assemblage",
                     "Édition SVG", "3D", "GCODE"]
    for i, sec in enumerate(win.sections):
        win.tabs.setCurrentIndex(i)
        app.processEvents()
        assert [s.isVisible() for s in win.sections] == [k == i for k in range(len(win.sections))]


def test_svg_edit_tools_and_project(win, app, tmp_path):
    svg = tmp_path / "formes.svg"
    svg.write_text(FORMES)
    win.tabs.setCurrentIndex(win.sections.index(win.hatch_section))
    win.open_svg_file(str(svg))
    wait(app, win)
    h = win.session.hatcher
    assert win._shown == "svgfill" and win.canvas.edit_mode is None   # outil Sélection

    # dimensions au clavier (proportions verrouillées)
    w0, h0 = h.source_size                 # 160 × 90 mm (cadre des formes)
    win.svg_w.setValue(90)
    wait(app, win)
    hh = 90 * h0 / w0
    assert np.allclose(h.dims_mm, (90, hh)) and win.svg_h.value() == pytest.approx(hh, abs=0.05)

    # rotation à la souris : un quart de tour autour du centre
    win._set_svg_tool("rotate")
    assert win.canvas.edit_mode == "rotate"
    cx, cy = np.mean(h.corners(), axis=0)
    win.canvas.editStarted.emit(cx + 40, cy)
    win.canvas.editMoved.emit(cx, cy + 40)
    win._edit_preview()
    assert win.session.svg_rotation == 0                  # aperçu seulement
    win.canvas.editFinished.emit(cx, cy + 40)
    wait(app, win)
    assert win.session.svg_rotation == pytest.approx(90)
    assert win.svg_rot.value() == pytest.approx(90)

    # taille à la souris : moitié
    win._set_svg_tool("scale")
    cx, cy = np.mean(h.corners(), axis=0)
    win.canvas.editStarted.emit(cx + 40, cy)
    win.canvas.editFinished.emit(cx + 20, cy)
    wait(app, win)
    assert np.allclose(h.dims_mm, (45, hh / 2))

    # hors de l'onglet Édition SVG, la souris ne fait plus tourner le dessin
    win.tabs.setCurrentIndex(0)
    app.processEvents()
    assert win.canvas.edit_mode is None

    # projet : enregistrer, nouveau, rouvrir
    assert win.save_project(tmp_path / "p.AAD")
    assert win.new_project(tmp_path / "projets", "Autre")
    assert win.session.title == "Autre" and (tmp_path / "projets" / "Autre" / "Autre.AAD").exists()
    assert "Autre" in win.windowTitle()
    assert not win.session.results and win.session.hatcher is None
    win.open_project(tmp_path / "p.AAD")
    wait(app, win)
    g = win.session.hatcher
    assert g is not None and np.allclose(g.dims_mm, (45, hh / 2)) and g.rotation == 90
    assert "p" in win.windowTitle()

    # exports
    win.export_svgs(tmp_path / "exp")
    win.export_gcodes(tmp_path / "exp")
    wait(app, win)
    assert sorted(p.name for p in (tmp_path / "exp").iterdir()) == \
        ["formes_hachures.gcode", "formes_hachures.svg"]


def test_svg_edit_modes(win, app, tmp_path):
    svg = tmp_path / "formes.svg"
    svg.write_text(FORMES)
    win.tabs.setCurrentIndex(win.sections.index(win.hatch_section))
    win.open_svg_file(str(svg))
    wait(app, win)
    h = win.session.hatcher
    assert [b.text() for b in win.svg_modes.values()] == ["Hachures", "Union", "Ombre",
                                                          "Gouttes", "Bordure"]
    win._set_svg_mode("union")
    assert win.svg_pages["union"].isVisible() and not win.svg_pages["hatch"].isVisible()
    win._on_canvas_click(*h.to_page((20, 20)))            # rectangle
    win._on_canvas_click(*h.to_page((130, 60)))           # cercle
    assert h.selected_polygons() == [1, 2] and not h.selection
    assert win.svg_union_btn.isEnabled()
    win.on_svg_union()
    wait(app, win)
    assert len(h.source) == 2                              # deux formes séparées : 2 contours
    win._set_svg_mode("shadow")
    win.on_svg_shadow()
    wait(app, win)
    assert h.shadows and win.svg_unshadow_btn.isEnabled()
    win.session.shadow.distance = 9
    win._shadow_live()
    wait(app, win)
    assert h.shadows[0].params.distance == 9
    win.on_svg_undo()
    wait(app, win)
    assert h.shadows[0].params.distance == 3
    for _ in range(2):                                    # ombre, puis union
        win.on_svg_undo()
        wait(app, win)
    assert not h.shadows and len(h.source) == 2 and not h.can_undo


def test_orientation_and_border(win, app, tmp_path):
    from PIL import Image
    Image.fromarray(np.full((300, 600, 3), 200, np.uint8)).save(tmp_path / "p.png")
    win.on_orientation("landscape")                       # sans rien d'ouvert : immédiat
    assert win.session.page_mm == (420, 297)
    assert all(b.isChecked() for b in win.orient_btns["landscape"])
    win.load(tmp_path / "p.png")
    assert win.session.image.shape[:2] == (450, 900)
    svg = tmp_path / "formes.svg"
    svg.write_text(FORMES)
    win.tabs.setCurrentIndex(win.sections.index(win.hatch_section))
    win.open_svg_file(str(svg))
    wait(app, win)
    h = win.session.hatcher
    win._set_svg_mode("border")
    assert win.svg_pages["border"].isVisible()
    win.on_svg_border()
    wait(app, win)
    assert h.border is not None and win.svg_unborder_btn.isEnabled()
    win.session.border.distance = 12
    win._border_live()
    wait(app, win)
    assert h.border.distance == 12
    win.on_toggle_orientation()
    wait(app, win)
    assert win.session.page_mm == (297, 420) and h.page_mm == (297, 420)
    assert win.session.image.shape[:2] == (900, 450)
    assert all(b.isChecked() for b in win.orient_btns["portrait"])
    win.on_svg_unborder()
    wait(app, win)
    assert h.border is None


def test_several_svgs_and_move_tool(win, app, tmp_path):
    a, b = tmp_path / "a.svg", tmp_path / "b.svg"
    a.write_text(FORMES)
    b.write_text(FORMES)
    win.tabs.setCurrentIndex(win.sections.index(win.hatch_section))
    win.open_svg_file(str(a))
    wait(app, win)
    win.add_svg_files([b])
    wait(app, win)
    h = win.session.hatcher
    assert len(h.objects) == 2 and win.svg_list.count() == 2 and win.svg_list.currentRow() == 1
    assert win.svg_remove_btn.isEnabled()
    win.svg_w.setValue(60)                                # n'agit que sur le SVG actif
    wait(app, win)
    assert h.objects[1].dims_mm[0] == pytest.approx(60)
    assert h.objects[0].dims_mm[0] != pytest.approx(60)
    # outil Déplacer : un glissé sur le 1er SVG le choisit et le déplace
    win._set_svg_tool("move")
    assert win.canvas.edit_mode == "move"
    o1 = h.objects[0]
    x, y = o1.corners()[0] + [3, 3]           # coin du 1er SVG, hors du 2e (plus petit)
    c0 = np.array(o1.page_center)
    win.canvas.editStarted.emit(x, y)
    win.canvas.editMoved.emit(x + 30, y + 10)
    win._edit_preview()
    win.canvas.editFinished.emit(x + 30, y + 10)
    wait(app, win)
    assert h.active == o1.oid and win.svg_list.currentRow() == 0
    assert np.allclose(h.objects[0].page_center, c0 + [30, 10])
    win.svg_y.setValue(100)
    wait(app, win)
    assert h.objects[0].page_center[1] == pytest.approx(100)
    win.svg_list.setCurrentRow(1)
    assert h.active == h.objects[1].oid
    win.on_svg_remove()
    wait(app, win)
    assert len(h.objects) == 1 and not win.svg_remove_btn.isEnabled()
    assert win.session.results["svgfill"].svg_path.name == "a_hachures.svg"


def test_gcode_preview_stays_in_its_tab(win, app, tmp_path):
    svg = tmp_path / "formes.svg"
    svg.write_text(FORMES)
    tab = {sec: i for i, sec in enumerate(win.sections)}
    win.tabs.setCurrentIndex(tab[win.hatch_section])
    win.open_svg_file(str(svg))
    wait(app, win)
    win.tabs.setCurrentIndex(tab[win.gcode_section])
    win.session.make_gcode(["svgfill"])
    win.preview_gcode(win.session.results["svgfill"].svg_path.with_suffix(".gcode"))
    assert win.canvas.gcode_active and win._shown == "gcode"
    # Édition SVG : on retrouve le SVG, pas le GCODE
    win.tabs.setCurrentIndex(tab[win.hatch_section])
    assert not win.canvas.gcode_active and win._shown == "svgfill"
    # retour dans GCODE : l'aperçu revient
    win.tabs.setCurrentIndex(tab[win.gcode_section])
    assert win.canvas.gcode_active and win._shown == "gcode"
    # onglet sans contenu propre (Fichiers) : ce qui était affiché avant le GCODE
    win.tabs.setCurrentIndex(0)
    assert not win.canvas.gcode_active and win._shown == "svgfill"
    # onglet Création sans création : rien de propre, on garde l'affichage d'avant
    win.tabs.setCurrentIndex(tab[win.gcode_section])
    win.tabs.setCurrentIndex(tab[win.art_section])
    assert not win.canvas.gcode_active and win._shown == "svgfill"


def test_assemble_chosen_layers(win, app, tmp_path):
    svg = tmp_path / "formes.svg"
    svg.write_text(FORMES)
    win.open_svg_file(str(svg))
    wait(app, win)
    win.on_art()
    wait(app, win)
    tab = {sec: i for i, sec in enumerate(win.sections)}
    win.tabs.setCurrentIndex(tab[win.asm_section])
    assert win.layer_status["svg"].text().startswith("✓")
    # par défaut : vectorisation + création, mais pas de vectorisation ici
    assert not win.merge_btn.isEnabled()
    win.layer_checks["vector"].setChecked(False)
    win.layer_checks["svg"].setChecked(True)
    items = [win.cut_box.itemText(i) for i in range(win.cut_box.count())]
    assert items == ["SVG édité › Création"]                # le SVG a la priorité
    assert win.merge_btn.isEnabled()
    win.layer_checks["vector"].setChecked(True)
    items = [win.cut_box.itemText(i) for i in range(win.cut_box.count())]
    assert items == ["SVG édité › Vectorisation › Création",
                     "SVG édité › Création › Vectorisation"]
    win.layer_checks["vector"].setChecked(False)
    win.on_merge()
    wait(app, win)
    assert win._shown == "merge"
    assert win.session.merge_selection[1]["order"] == ["svg", "art"]
    win.layer_checks["art"].setChecked(False)              # un seul calque : impossible
    assert not win.merge_btn.isEnabled() and not win.cut_box.isEnabled()


def test_take_creation_into_svg_editor(win, app, tmp_path):
    assert not win.svg_take_btns["art"].isEnabled()
    win.on_art()
    wait(app, win)
    assert win.svg_take_btns["art"].isEnabled() and not win.svg_take_btns["vector"].isEnabled()
    win.on_svg_take("art")
    wait(app, win)
    h = win.session.hatcher
    assert h is not None and win._shown == "svgfill"
    assert win.sections[win.tabs.currentIndex()] is win.hatch_section
    assert win.svg_list.count() == 1 and "creation" in win.svg_list.item(0).text()


def test_holes_selection_and_shadow_hatching(win, app, tmp_path):
    svg = tmp_path / "trous.svg"
    svg.write_text("""<svg xmlns="http://www.w3.org/2000/svg" width="200mm" height="100mm"
viewBox="0 0 200 100"><path d="M10 10 H190 V90 H10 Z M30 30 H60 V70 H30 Z" fill="none"
stroke="black"/></svg>""")
    win.tabs.setCurrentIndex(win.sections.index(win.hatch_section))
    win.open_svg_file(str(svg))
    wait(app, win)
    h = win.session.hatcher
    win._set_svg_mode("shadow")
    win.on_svg_poly_all()
    assert len(h.poly_selection) == 1                     # le mot, pas son trou
    assert not win.svg_shadow_hatch_btn.isEnabled()
    win.on_svg_shadow()
    wait(app, win)
    assert win.svg_shadow_hatch_btn.isEnabled() and not win.svg_shadow_unhatch_btn.isEnabled()
    win.on_svg_shadow_hatch(True)
    wait(app, win)
    assert h.shadow_hatch_lines and win.svg_shadow_unhatch_btn.isEnabled()
    win.on_svg_poly_clear()
    assert h.poly_selection == []


def test_slider_values_typed_on_keyboard(win, app):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    sliders = win.findChildren(gui.LabeledSlider)
    assert len(sliders) > 50
    for sl in sliders:                                    # chaque valeur affichée se retape
        for v in (sl.slider.minimum(), sl.slider.maximum()):
            assert gui.parse_number(sl._fmt(sl.slider_value_for(sl._fmt(v)))) == \
                gui.parse_number(sl._fmt(v))
    pen = next(s for s in sliders if "paisseur" in s._label)
    QTest.mouseDClick(pen.value, Qt.MouseButton.LeftButton)
    assert pen.editor.isVisible() and pen.editor.text() == "0,3"
    pen.editor.setText("2,5 mm")
    QTest.keyClick(pen.editor, Qt.Key.Key_Return)
    assert not pen.editor.isVisible() and win.session.params.pen_width_mm == pytest.approx(2.5)
    QTest.mouseDClick(pen.value, Qt.MouseButton.LeftButton)
    pen.editor.setText("7")
    QTest.keyClick(pen.editor, Qt.Key.Key_Escape)        # Échap : rien ne change
    assert win.session.params.pen_width_mm == pytest.approx(2.5)
    QTest.mouseDClick(pen.value, Qt.MouseButton.LeftButton)
    pen.editor.setText("500")                             # hors limites : au maximum
    QTest.keyClick(pen.editor, Qt.Key.Key_Return)
    assert win.session.params.pen_width_mm == pytest.approx(15)
    QTest.mouseDClick(pen.value, Qt.MouseButton.LeftButton)
    pen.editor.setText("abc")                             # pas un nombre : inchangé
    QTest.keyClick(pen.editor, Qt.Key.Key_Return)
    assert win.session.params.pen_width_mm == pytest.approx(15)
    assert gui.parse_number("−") is None and gui.parse_number("-12,5°") == -12.5



def test_image_framing_tools(win, app, tmp_path):
    from PIL import Image
    win.new_project(tmp_path / "projets", "Cadre")
    src = tmp_path / "photo.png"
    Image.fromarray(np.tile(np.linspace(0, 255, 400, dtype=np.uint8), (300, 1))).save(src)
    win.open_path(src)
    s = win.session
    assert win.sections[win.tabs.currentIndex()] is win.image_section
    assert (s.output_dir / "photo.png").exists()          # copiée dans le projet
    assert all(w.isEnabled() for w in win.img_frame_widgets if w is not win.img_uncrop_btn)

    # zoom au clavier
    win.img_zoom.setValue(50)
    wait(app, win)
    assert s.image_zoom == pytest.approx(0.5)

    # déplacer à la souris
    win._set_img_tool("move")
    assert win.canvas.edit_mode == "move"
    x, y, w, h = s.layout().image_rect_mm
    win._on_edit_start(x + w / 2, y + h / 2)
    win.canvas.editMoved.emit(x + w / 2 + 10, y + h / 2)
    win._on_edit_end(x + w / 2 + 10, y + h / 2 + 5)
    wait(app, win)
    assert np.allclose(s.image_offset, (10, 5), atol=0.01)

    # rotation au clavier : l'image est retournée, l'aperçu suit
    win.img_rot.setValue(30)
    wait(app, win)
    assert s.image_rotation == pytest.approx(30)

    # recadrage : rectangle tracé à la souris
    win._set_img_tool("crop")
    assert win.canvas.edit_mode == "crop"
    x, y, w, h = s.layout().image_rect_mm
    win._on_edit_start(x + w * 0.25, y + h * 0.25)
    win._edit_preview()
    win._on_edit_end(x + w * 0.75, y + h * 0.75)
    wait(app, win)
    assert s.image_crop is not None and win.img_uncrop_btn.isEnabled()
    win.on_img_reset()
    wait(app, win)
    assert s.image_crop is None and s.image_rotation == 0 and s.image_zoom == 1
    # les outils ne s'appliquent pas hors de l'onglet Image
    win.tabs.setCurrentIndex(win.sections.index(win.hatch_section))
    app.processEvents()
    assert win._edit_ctx() is None


def test_stl_tab(win, app, tmp_path):
    from assistant_artistique import stl3d
    win.new_project(tmp_path / "projets", "Objet")
    f = tmp_path / "cube.stl"
    stl3d.write_stl(f, stl3d.box_tris(0, 0, 0, 20, 20, 20))
    win.open_path(f)
    wait(app, win)
    s = win.session
    assert win.sections[win.tabs.currentIndex()] is win.stl_section
    assert (s.output_dir / "cube.stl").exists()
    assert win._shown == "stl_preview" and win._edit_ctx() == "stl"
    assert win.canvas.edit_mode == "orbit"

    win._stl_set(view="Face")
    wait(app, win)
    assert (s.stl_view.rx, s.stl_view.rz) == stl3d.VIEWS["Face"][::2]
    assert win.stl_rot["rx"].value() == pytest.approx(-90)

    # orbite à la souris
    b = np.asarray(win._stl_box)
    c = b.mean(axis=0)
    win._on_edit_start(*c)
    win._on_edit_end(c[0] + 50, c[1])
    wait(app, win)
    assert s.stl_view.rz != pytest.approx(0)

    # taille au clavier
    win.stl_width.setValue(80)
    wait(app, win)
    b = np.asarray(win._stl_box)
    assert b[:, 0].max() - b[:, 0].min() == pytest.approx(80, abs=0.5)

    win.on_stl_export()
    wait(app, win)
    assert "stl" in s.results and (s.output_dir / "Objet_stl.svg").exists()
    assert "stl" in s.gcode_candidates()
    # l'aperçu 3D ne reste pas dans un autre onglet
    win.tabs.setCurrentIndex(win.sections.index(win.image_section))
    app.processEvents()
    assert win._shown != "stl_preview"


def test_project_dialog(app, tmp_path):
    dlg = gui.ProjectDialog(None, "start", default_dir=tmp_path)
    dlg.name_edit.setText("Essai")
    dlg._create()
    assert dlg.result_choice == ("new", tmp_path, "Essai")
    (tmp_path / "Pris").mkdir()
    (tmp_path / "Pris" / "Pris.AAD").write_bytes(b"")
    dlg2 = gui.ProjectDialog(None, "new", default_dir=tmp_path)
    dlg2.name_edit.setText("")
    assert not dlg2.create_btn.isEnabled()


def test_stl_tab_svg_extrusion(win, app, tmp_path):
    win.new_project(tmp_path / "projets", "Relief")
    svg = tmp_path / "formes.svg"
    svg.write_text(FORMES)
    win.tabs.setCurrentIndex(win.sections.index(win.stl_section))
    assert win.ext_labels[0].isHidden()
    win.open_path(svg)                       # glissé dans l'onglet STL : extrusion
    wait(app, win)
    s = win.session
    assert s.stl_svg is not None and win._shown == "stl_preview"
    assert not win.ext_labels[0].isHidden() and win.session.hatcher is None
    win.ext_depth.setValue(25)
    wait(app, win)
    wait(app, win)
    assert np.ptp(s.stl_mesh.vertices[:, 2]) == pytest.approx(25.0)
    win.ext_solid.setChecked(False)
    wait(app, win)
    assert not s.stl_extrude.solid and (s.stl_mesh.edge_faces[:, 1] < 0).any()
    win.on_stl_export()
    wait(app, win)
    assert "stl" in s.results


def test_extrusion_export_stl_button(win, app, tmp_path):
    win.new_project(tmp_path / "projets", "Relief")
    svg = tmp_path / "formes.svg"
    svg.write_text(FORMES)
    win.open_svg_extrude(svg)
    wait(app, win)
    assert not win.ext_stl_btn.isHidden() and win.ext_stl_btn.isEnabled()
    out = tmp_path / "piece.stl"
    win.export_extrusion_stl(out)
    wait(app, win)
    assert out.exists() and out.stat().st_size > 84


def _drag(win, app, pts):
    win._on_edit_start(*pts[0])
    for q in pts[1:-1]:
        win._on_edit_move(*q)
    win._edit_preview()
    win._on_edit_end(*pts[-1])
    wait(app, win)


def test_svg_flow_guides_and_reset(win, app, tmp_path):
    win.new_project(tmp_path / "projets", "Flux")
    svg = tmp_path / "formes.svg"
    svg.write_text(FORMES)
    win.tabs.setCurrentIndex(win.sections.index(win.hatch_section))
    win.open_path(svg)
    wait(app, win)
    h = win.session.hatcher
    win._set_svg_tool("guide")
    assert win.canvas.edit_mode == "guide" and win._svg_mode == "hatch"
    a, b = np.array(h.to_page((15, 30))), np.array(h.to_page((165, 60)))
    pts = [tuple(a + (b - a) * t + np.array([0, 8 * np.sin(5 * t)])) for t in np.linspace(0, 1, 30)]
    _drag(win, app, pts)
    assert len(h.guides) == 1 and win.canvas._guides
    assert win.svg_guide_undo_btn.isEnabled() and not win.svg_flow_btn.isEnabled()
    win._set_svg_tool("select")
    win._on_canvas_click(*h.to_page((40, 30)))
    win._on_canvas_click(*h.to_page((130, 60)))
    app.processEvents()
    assert h.selected_labels() and win.svg_flow_btn.isEnabled()
    win.svg_flow_dir.setCurrentIndex(1)
    assert win.session.flow_perpendicular is False
    win.on_svg_flow()
    wait(app, win)
    assert h.fills and h.fills[0].guides and not h.fills[0].perpendicular
    assert win.canvas._guides                       # le guide reste affiché (violet)
    win.on_svg_undo() if hasattr(win, "on_svg_undo") else h.undo()
    wait(app, win)
    win.on_svg_reset()
    wait(app, win)
    assert win.session.hatcher is None and not win.svg_reset_btn.isEnabled()


def test_stl_send_to_svg_edit(win, app, tmp_path):
    from assistant_artistique import stl3d
    win.new_project(tmp_path / "projets", "Envoi")
    f = tmp_path / "cube.stl"
    stl3d.write_stl(f, stl3d.box_tris(0, 0, 0, 20, 20, 20))
    win.open_path(f)
    wait(app, win)
    win.on_stl_to_edit()
    wait(app, win)
    assert win.sections[win.tabs.currentIndex()] is win.hatch_section
    assert win.session.hatcher is not None and win._shown == "svgfill"
    assert len(win.session.hatcher.polygon_ids()) == 3


def test_guide_by_clicks(win, app, tmp_path):
    win.new_project(tmp_path / "projets", "Clics")
    svg = tmp_path / "formes.svg"
    svg.write_text(FORMES)
    win.tabs.setCurrentIndex(win.sections.index(win.hatch_section))
    win.open_path(svg)
    wait(app, win)
    h = win.session.hatcher
    win._set_svg_tool("guide")
    pts = [h.to_page(q) for q in ((100, 40), (130, 30), (160, 60), (140, 90))]
    for q in pts:                                   # des clics (sans glisser)
        win._on_edit_start(*q)
        win._on_edit_end(*q)
    assert len(win._guide_poly) == 4 and not h.guides
    win._on_guide_hover(*h.to_page((120, 95)))
    assert win.canvas._guide_live is not None and len(win.canvas._guide_live) == 5
    win._on_guide_key("backspace")
    assert len(win._guide_poly) == 3
    assert win.svg_guide_end_btn.isEnabled()
    win.canvas.editDoubleClicked.emit(*pts[2])     # double-clic : terminé
    assert len(h.guides) == 1 and not win._guide_poly
    g = h.guide_lines()[0]
    assert len(g) > 10                              # lissé en courbe
    # Échap annule un guide en cours
    win._on_edit_start(*pts[0])
    win._on_edit_end(*pts[0])
    win._on_guide_key("escape")
    assert not win._guide_poly and len(h.guides) == 1


def test_project_tab_work_area(win, app, tmp_path):
    assert win.tabs.tabText(0) == "Projet"
    win.new_project(tmp_path / "projets", "Zone")
    win.session.params.paper = "A3"
    win.work_spins["max_y"].setValue(390)
    wait(app, win)
    assert win.session.gcode.max_y == 390
    assert win.canvas._reach is not None
    win.work_spins["max_y"].setValue(0)
    wait(app, win)
    assert win.canvas._reach is None


def test_image_export_and_vector_mix(win, app, tmp_path):
    from PIL import Image
    win.new_project(tmp_path / "projets", "Mix")
    a = np.zeros((300, 400, 3), np.uint8)
    a[:, :200] = 255
    Image.fromarray(a).save(tmp_path / "photo.png")
    win.open_path(tmp_path / "photo.png")
    wait(app, win)
    assert win.img_export_btn.isEnabled()
    out = win.export_image(tmp_path / "sortie.jpg")
    assert out.exists() and out.suffix == ".jpg"
    assert not win.mix_btn.isEnabled()
    win.on_outline()
    wait(app, win)
    win.on_lines()
    wait(app, win)
    for i in range(win.mix_list.count()):           # cocher contour et lignes
        it = win.mix_list.item(i)
        if it.data(Qt.ItemDataRole.UserRole) in ("outline", "lines"):
            it.setCheckState(Qt.CheckState.Checked)
    app.processEvents()
    assert win.mix_btn.isEnabled()
    win.on_mix()
    wait(app, win)
    assert "mix" in win.session.results and win._shown == "mix"


def test_art_place_tools(win, app):
    win.tabs.setCurrentIndex(win.sections.index(win.art_section))
    win.on_art()
    wait(app, win)
    s = win.session
    assert win._shown == "art" and win.art_scale.isEnabled()
    win._set_art_tool("orbit")
    assert win._edit_ctx() == "art" and win.canvas.edit_mode == "orbit"
    win._on_edit_start(100, 150)
    win.canvas.editMoved.emit(130, 120)
    win._edit_preview()
    win._on_edit_end(130, 120)
    wait(app, win)
    assert s.art_place.ry == pytest.approx(18) and s.art_place.rx == pytest.approx(18)
    assert win.art_rot["ry"].value() == pytest.approx(18)
    win.art_scale.setValue(50)
    wait(app, win)
    assert s.art_place.scale == pytest.approx(0.5)
    win.art_place_reset_btn.click()
    wait(app, win)
    assert s.art_place.is_identity


def test_assembly_pen_boxes(win, app):
    assert set(win.pen_boxes) == {"vector", "art", "svg_contours", "svg_hatch",
                                  "svg_shadow", "svg_shadow_hatch"}
    win.pen_boxes["art"].setCurrentIndex(win.pen_boxes["art"].findData(4))
    assert win.session.merge_pens["art"] == 4


def test_stl_fill_controls(win, app, tmp_path):
    from assistant_artistique import stl3d
    win.new_project(tmp_path / "projets", "Code")
    f = tmp_path / "cube.stl"
    stl3d.write_stl(f, stl3d.box_tris(0, 0, 0, 20, 20, 20))
    win.open_path(f)
    wait(app, win)
    assert not win.stl_fill_angle.isEnabled()
    win.stl_fill_check.setChecked(True)
    wait(app, win)
    time.sleep(0.3)
    wait(app, win)
    assert win.session.stl_fill.enabled and win.stl_fill_angle.isEnabled()
    win.stl_fill_faces.setCurrentIndex(win.stl_fill_faces.findData("all"))
    seed = win.session.stl_fill.seed
    win.stl_fill_seed_btn.click()
    assert win.session.stl_fill.seed == seed + 1 and win.session.stl_fill.faces == "all"


def test_pens_in_tabs_colour_the_preview(win, app, tmp_path):
    from PIL import Image
    a = np.zeros((300, 400, 3), np.uint8)
    a[:, :200] = 255
    Image.fromarray(a).save(tmp_path / "photo.png")
    win.open_path(tmp_path / "photo.png")
    wait(app, win)
    win.on_lines()
    wait(app, win)
    boxes = win.pen_combos["vector"]
    assert len(boxes) == 2                       # onglets Vectorisation et Assemblage
    boxes[0].setCurrentIndex(boxes[0].findData(3))
    app.processEvents()
    assert win.session.pen_of("vector") == 3
    assert boxes[1].currentData() == 3           # même réglage partout
    assert {c[3] for c in win.canvas._chunks} == {"#d62828"}
    for elem in ("art", "stl", "svg_contours", "svg_hatch", "svg_shadow", "svg_shadow_hatch"):
        assert elem in win.pen_combos


def test_merge_reset_button(win, app, tmp_path):
    from PIL import Image
    a = np.zeros((300, 400, 3), np.uint8)
    a[:, :200] = 255
    Image.fromarray(a).save(tmp_path / "photo.png")
    win.open_path(tmp_path / "photo.png")
    wait(app, win)
    win.on_outline()
    wait(app, win)
    win.on_art()
    wait(app, win)
    win.tabs.setCurrentIndex(win.sections.index(win.asm_section))
    win.on_merge()
    wait(app, win)
    assert win._shown == "merge"
    win.bool_box.setCurrentIndex(win.bool_box.findData("none"))
    win.merge_reset_btn.click()
    wait(app, win)
    s = win.session
    assert "merge" not in s.results and win._shown != "merge"
    assert win.bool_box.currentData() == "zone" and s.merge_selection is None


def test_gcode_preview_stays_in_its_tab(win, app, tmp_path):
    from PIL import Image
    a = np.zeros((300, 400, 3), np.uint8)
    a[:, :200] = 255
    Image.fromarray(a).save(tmp_path / "photo.png")
    win.open_path(tmp_path / "photo.png")
    wait(app, win)
    win.on_outline()
    wait(app, win)
    win.tabs.setCurrentIndex(win.sections.index(win.gcode_section))
    win.travel_check.setChecked(True)
    win.on_gcode()
    # on change d'onglet avant la fin du calcul
    win.tabs.setCurrentIndex(win.sections.index(win.vect_section))
    wait(app, win)
    assert not win.canvas.gcode_active and win._shown == "outline"
    assert not win.canvas._travels                # pas de trajets du GCODE ici
    win.tabs.setCurrentIndex(win.sections.index(win.gcode_section))
    app.processEvents()
    assert win.canvas.gcode_active                # on le retrouve dans son onglet
    for sec in (win.image_section, win.sections[0], win.art_section, win.asm_section,
                win.hatch_section, win.vect_section):
        win.tabs.setCurrentIndex(win.sections.index(win.gcode_section))
        app.processEvents()
        win.tabs.setCurrentIndex(win.sections.index(sec))
        app.processEvents()
        assert not win.canvas.gcode_active and not win.canvas._travels


def test_new_project_then_open_image(win, app, tmp_path):
    """Régression : après un changement de projet (panneau reconstruit), les
    anciens widgets détruits ne doivent plus être utilisés."""
    from PIL import Image
    from PySide6.QtCore import QCoreApplication, QEvent
    win.new_project(tmp_path / "projets", "Un")
    win.new_project(tmp_path / "projets", "Deux")
    for _ in range(3):                       # destruction effective des anciens widgets
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()
    a = np.zeros((300, 400, 3), np.uint8)
    a[:, :200] = 255
    Image.fromarray(a).save(tmp_path / "photo.png")
    win.open_path(tmp_path / "photo.png")
    wait(app, win)
    assert win.session.image is not None and win._shown == "image"
    assert all(len(v) <= 2 for v in win.pen_combos.values())
    win.pen_combos["vector"][0].setCurrentIndex(3)
    assert win.session.pen_of("vector") == win.pen_combos["vector"][0].currentData()


def test_svg_drips_mode(win, app, tmp_path):
    svg = tmp_path / "formes.svg"
    svg.write_text(FORMES)
    win.tabs.setCurrentIndex(win.sections.index(win.hatch_section))
    win.open_path(svg)
    wait(app, win)
    h = win.session.hatcher
    win._set_svg_mode("drips")
    assert not win.svg_drip_btn.isEnabled() and not win.svg_tools["drip"].isEnabled()
    win._on_canvas_click(*h.to_page((40, 30)))
    app.processEvents()
    assert win.svg_drip_btn.isEnabled()
    win.drip_count.setValue(2)
    win.drip_side.setCurrentIndex(1)                          # intérieur
    win.on_svg_drips()
    wait(app, win)
    assert len(h.drips) == 2 and all(d.inside for d in h.drips)
    # déplacer une goutte à la souris, le long du contour
    win._set_svg_tool("drip")
    assert win.canvas.edit_mode == "drip"
    a = h.drip_anchor(h.drips[0])
    win._on_edit_start(*a)
    win.canvas.editMoved.emit(a[0] + 6, a[1] - 3)
    win._edit_preview()
    win._on_edit_end(a[0] + 6, a[1] - 3)
    wait(app, win)
    b = h.drip_anchor(h.drips[0])
    assert b[0] == pytest.approx(a[0] + 6, abs=0.3) and b[1] == pytest.approx(a[1], abs=0.3)
    assert win._shown == "svgfill"
    win._set_svg_mode("hatch")
    assert win._svg_tool == "select"
    seed = win.session.drip.seed
    win._set_svg_mode("drips")
    win.on_svg_drips_reroll()
    wait(app, win)
    assert win.session.drip.seed == seed + 1
    win.on_svg_undrip()
    wait(app, win)
    assert not h.drips


def test_3d_tab_shadow_controls(win, app, tmp_path):
    from assistant_artistique import stl3d
    assert "3D" in [win.tabs.tabText(i) for i in range(win.tabs.count())]
    f = tmp_path / "cube.stl"
    stl3d.write_stl(f, stl3d.box_tris(0, 0, 0, 20, 20, 20))
    win.open_path(f)
    wait(app, win)
    assert not win.stl_shadow_dist.isEnabled()
    win.stl_shadow_check.setChecked(True)
    time.sleep(0.3)
    wait(app, win)
    assert win.session.stl_shadow.enabled and win.stl_shadow_dist.isEnabled()
    assert not win.stl_shadow_hspacing.isEnabled()
    win.stl_shadow_hatch.setChecked(True)
    assert win.stl_shadow_hspacing.isEnabled()
    win.pen_combos["stl_shadow"][0].setCurrentIndex(
        win.pen_combos["stl_shadow"][0].findData(4))
    time.sleep(0.3)
    wait(app, win)
    assert "#2a9d3c" in {c[3] for c in win.canvas._chunks}    # l'ombre en vert


def test_sketch_and_streamlines_buttons(win, app, tmp_path):
    from PIL import Image
    win.new_project(tmp_path / "projets", "Sketch")
    yy, xx = np.mgrid[:240, :320]
    a = np.clip(xx * 0.8, 0, 255).astype(np.uint8)
    Image.fromarray(np.dstack([a] * 3)).save(tmp_path / "degrade.png")
    win.open_path(tmp_path / "degrade.png")
    wait(app, win)
    win.session.params.sketch_max_segments = 2000
    assert win.sketch_btn.isEnabled() and win.stream_btn.isEnabled()
    win.on_sketch()
    wait(app, win)
    assert win._shown == "sketch" and win.session.results["sketch"].drawing
    seed = win.session.params.sketch_seed
    win.on_sketch_reroll()
    wait(app, win)
    assert win.session.params.sketch_seed == seed + 1
    win.on_streamlines()
    wait(app, win)
    assert win._shown == "streamlines"
    labels = [win.mix_list.item(i).data(Qt.ItemDataRole.UserRole)
              for i in range(win.mix_list.count())]
    assert "sketch" in labels and "streamlines" in labels


def test_sketch_reset_and_surprise(win, app, tmp_path):
    from PIL import Image
    from assistant_artistique.config import Params
    win.new_project(tmp_path / "projets", "Surprise")
    Image.fromarray(np.full((120, 160, 3), 60, np.uint8)).save(tmp_path / "g.png")
    win.open_path(tmp_path / "g.png")
    wait(app, win)
    p = win.session.params
    win.on_sketch_surprise()
    wait(app, win)
    assert win._shown == "sketch"
    sl, f = win.sketch_sliders["sketch_erase"]
    assert sl.slider.value() == round(p.sketch_erase * f)
    win.on_sketch_reset()
    assert p.sketch_erase == Params().sketch_erase
    assert sl.slider.value() == round(Params().sketch_erase * f)
    sl, f = win.sketch_sliders["sketch_max_segments"]
    sl.slider.setValue(4)
    assert p.sketch_max_segments == 2000


def test_vectorisation_type_menu(win, app):
    box = win.vect_kind_box
    keys = [box.itemData(i) for i in range(box.count())]
    assert keys == ["outline", "spiral", "lines", "stipple", "sketch", "streamlines", "mix"]
    win.tabs.setCurrentIndex(2)
    app.processEvents()
    for key, visible, hidden in (
            ("sketch", win.sketch_btn, win.stipple_btn),
            ("stipple", win.stipple_btn, win.sketch_btn),
            ("spiral", win.spiral_btn, win.lines_btn),
            ("lines", win.lines_btn, win.spiral_btn),
            ("mix", win.mix_list, win.outline_btn),
            ("outline", win.outline_btn, win.mix_list)):
        box.setCurrentIndex(box.findData(key))
        app.processEvents()
        assert visible.isVisible() and not hidden.isVisible(), key
    assert not win.lines_angle.isVisible()              # angle : seulement pour les lignes
    # une page courte ne garde pas la hauteur de la plus grande
    box.setCurrentIndex(box.findData("sketch"))
    app.processEvents()
    tall = win.vect_stack.sizeHint().height()
    box.setCurrentIndex(box.findData("outline"))
    app.processEvents()
    assert win.vect_stack.sizeHint().height() < tall / 2
    # les vectorisations calculées sont cochées dans le menu
    win.session.vector_parts["sketch"] = [np.zeros((2, 2))]
    win._mark_vect_types()
    assert box.itemText(keys.index("sketch")).endswith("✓")
    del win.session.vector_parts["sketch"]
    win._mark_vect_types()


def test_stipple_render_choices(win, app):
    box = win.shape_box
    win.vect_kind_box.setCurrentIndex(win.vect_kind_box.findData("stipple"))
    win.tabs.setCurrentIndex(2)
    app.processEvents()
    for key in ("tsp", "voronoi", "cells", "delaunay", "square"):
        box.setCurrentIndex(box.findData(key))
        app.processEvents()
        assert win.session.params.stipple_shape == key
        assert win.tsp_smooth.isVisible() == (key == "tsp")
        assert win.cell_inset.isVisible() == (key == "cells")
        assert win.max_edge.isVisible() == (key in ("cells", "delaunay"))
        assert win.fill_row.isVisible() == (key == "square")
        assert win.rotation_slider.isVisible() == (key == "square")
    m = win.stipple_method_box
    m.setCurrentIndex(m.findData("lloyd"))
    assert win.session.params.stipple_method == "lloyd"
    assert win.stipple_btn.text() == "Pointillisme"


def test_surprise_button_on_every_style(win, app, tmp_path):
    from PIL import Image
    win.new_project(tmp_path / "projets", "Surprises")
    yy, xx = np.mgrid[:160, :200]
    Image.fromarray(np.dstack([np.clip(xx * 1.2, 0, 255).astype(np.uint8)] * 3)).save(
        tmp_path / "g.png")
    win.open_path(tmp_path / "g.png")
    wait(app, win)
    p = win.session.params
    for kind in ("outline", "spiral", "lines", "stipple", "streamlines", "sketch"):
        p.sketch_max_segments = 1500
        win.on_vect_surprise(kind)
        if kind == "sketch":
            p.sketch_max_segments = 1500
        wait(app, win)
        assert win._shown == kind, kind
        # les curseurs suivent les nouveaux réglages
        for attr, lst in win.param_sliders.items():
            for sl, f in lst:
                if attr.startswith({"outline": "outline_", "streamlines": "stream_",
                                    "stipple": "stipple_g"}.get(kind, "~")):
                    assert sl.slider.value() == max(sl.slider.minimum(),
                                                    min(sl.slider.maximum(),
                                                        round(getattr(p, attr) * f))), attr
    assert win.shape_box.currentData() == p.stipple_shape


def test_sketch_detail_zones(win, app, tmp_path):
    from PIL import Image
    win.new_project(tmp_path / "projets", "Zones")
    yy, xx = np.mgrid[:200, :260]
    Image.fromarray(np.dstack([np.clip(xx * 0.9, 0, 255).astype(np.uint8)] * 3)).save(
        tmp_path / "g.png")
    win.open_path(tmp_path / "g.png")
    wait(app, win)
    s = win.session
    win.tabs.setCurrentIndex(win.sections.index(win.vect_section))
    box = win.vect_kind_box
    box.setCurrentIndex(box.findData("sketch"))
    app.processEvents()
    assert not win.zone_undo_btn.isEnabled()
    # outil Ellipse : glisser sur l'image
    win.zone_btns["ellipse"].click()
    assert win.canvas.edit_mode == "zone"
    x, y, w, h = s.layout().image_rect_mm
    win.canvas.editStarted.emit(x + w * 0.3, y + h * 0.3)
    win.canvas.editMoved.emit(x + w * 0.5, y + h * 0.5)
    assert win.canvas._zone_live is not None
    win.canvas.editFinished.emit(x + w * 0.6, y + h * 0.7)
    assert len(s.sketch_zones) == 1 and len(win.canvas._zones) == 1
    z = s.sketch_zones[0]
    assert abs(z[:, 0].min() - 0.3) < 0.02 and abs(z[:, 1].max() - 0.7) < 0.02
    # lasso
    win.zone_btns["lasso"].click()
    assert not win.zone_btns["ellipse"].isChecked()
    win.canvas.editStarted.emit(x + w * 0.7, y + h * 0.1)
    for fx, fy in ((0.9, 0.1), (0.9, 0.3), (0.7, 0.3)):
        win.canvas.editMoved.emit(x + w * fx, y + h * fy)
    win.canvas.editFinished.emit(x + w * 0.7, y + h * 0.3)
    assert len(s.sketch_zones) == 2 and win.zone_undo_btn.isEnabled()
    win.on_zone_undo()
    assert len(s.sketch_zones) == 1
    # le Sketch utilise la zone
    s.params.sketch_max_segments = 3000
    win.on_sketch()
    wait(app, win)
    assert "zone" in s.results["sketch"].desc
    # les zones valent pour les autres styles
    box.setCurrentIndex(box.findData("stipple"))
    app.processEvents()
    assert win.zone_box.isVisible() and len(win.canvas._zones) == 1
    assert win.zone_edit_btns["rest"].isEnabled()
    s.params.stipple_points = 1500
    win.on_stipple()
    wait(app, win)
    assert "zone" in s.results["stipple"].desc
    # le Mix n'a pas de zones : l'outil est rangé, les zones cachées
    box.setCurrentIndex(box.findData("mix"))
    app.processEvents()
    assert not win.zone_box.isVisible()
    assert win.canvas.edit_mode is None and not win.canvas._zones
    # enregistrées avec le projet
    t = Session.load_project(s.save_project(tmp_path / "z.AAD"))
    assert len(t.sketch_zones) == 1 and np.allclose(t.sketch_zones[0], z, atol=1e-4)
    win.on_zone_clear()
    assert not s.sketch_zones


def test_zone_rest_editing(win, app, tmp_path):
    from PIL import Image
    win.new_project(tmp_path / "projets", "Reste")
    Image.fromarray(np.full((160, 200, 3), 90, np.uint8)).save(tmp_path / "g.png")
    win.open_path(tmp_path / "g.png")
    wait(app, win)
    s = win.session
    box = win.vect_kind_box
    win.tabs.setCurrentIndex(win.sections.index(win.vect_section))
    box.setCurrentIndex(box.findData("spiral"))
    app.processEvents()
    assert not win.zone_edit_btns["rest"].isEnabled()       # pas de zone
    s.zone_add_ellipse(0.5, 0.5, 0.2, 0.2)
    win._update_zone_ui()
    win.zone_edit_btns["rest"].click()
    assert win._edit_rest and win.zone_edit_banner.isVisible()
    amp = next(sl for a, sl, f in win._vect_sliders if a == "amplitude")
    dist = next(sl for a, sl, f in win._vect_sliders if a == "distance")
    ww = next(sl for a, sl, f in win._vect_sliders if a == "wave_width")
    assert not dist.isEnabled() and ww.slider.value() == 3   # valeur par défaut hors zones
    before = s.params.amplitude
    amp.slider.setValue(12)
    assert s.params.amplitude == before and s.rest_value("amplitude") == 12
    # surprise hors des zones : les réglages de la zone ne bougent pas
    zone_vals = (s.params.amplitude, s.params.wave_width, s.params.smoothing)
    win.on_vect_surprise("spiral")
    wait(app, win)
    assert (s.params.amplitude, s.params.wave_width, s.params.smoothing) == zone_vals
    # retour à la zone : les curseurs montrent les valeurs de la zone
    win.zone_edit_btns["zone"].click()
    assert amp.slider.value() == s.params.amplitude and dist.isEnabled()
    # plus de zones : retour forcé au réglage de la zone
    win.zone_edit_btns["rest"].click()
    win.on_zone_clear()
    assert not win._edit_rest
    # fondu jusqu'à 200 mm
    fondu = win.param_sliders["sketch_zone_feather"][0][0]
    fondu.slider.setValue(fondu.slider.maximum())
    assert s.params.sketch_zone_feather == 200


def test_mix_mosaic_gui(win, app, tmp_path):
    from PIL import Image
    win.new_project(tmp_path / "projets", "Mosaique")
    yy, xx = np.mgrid[:160, :200]
    Image.fromarray(np.dstack([np.clip(xx * 1.2, 0, 255).astype(np.uint8)] * 3)).save(
        tmp_path / "g.png")
    win.open_path(tmp_path / "g.png")
    wait(app, win)
    win.on_spiral()
    wait(app, win)
    win.on_lines()
    wait(app, win)
    win.tabs.setCurrentIndex(win.sections.index(win.vect_section))
    win.vect_kind_box.setCurrentIndex(win.vect_kind_box.findData("mix"))
    win.mix_mode.setCurrentIndex(win.mix_mode.findData("mosaic"))
    app.processEvents()
    assert win.mix_mosaic_box.isVisible() and not win.mix_layers_box.isVisible()
    for i in range(win.mix_list.count()):
        it = win.mix_list.item(i)
        it.setCheckState(Qt.CheckState.Checked if it.data(Qt.ItemDataRole.UserRole) == "spiral"
                         else Qt.CheckState.Unchecked)
    assert win.mix_btn.isEnabled()                       # une seule suffit en mosaïque
    win.mosaic_n.slider.setValue(30)
    win.mosaic_sizes.setCurrentIndex(win.mosaic_sizes.findData("random"))
    win.on_mix()
    wait(app, win)
    sel = win.session.mix_selection["mosaic"]
    assert win._shown == "mix" and sel["n"] == 30 and sel["sizes"] == "random"
    seed = sel["seed"]
    win.on_mosaic_reroll()
    wait(app, win)
    assert win.session.mix_selection["mosaic"]["seed"] != seed
    win.mix_mode.setCurrentIndex(win.mix_mode.findData("layers"))
    app.processEvents()
    assert not win.mix_btn.isEnabled()                   # superposer : il en faut deux


def test_mosaic_mouse_rotation(win, app, tmp_path):
    from PIL import Image
    win.new_project(tmp_path / "projets", "Rotation")
    yy, xx = np.mgrid[:160, :200]
    Image.fromarray(np.dstack([np.clip(xx * 1.2, 0, 255).astype(np.uint8)] * 3)).save(
        tmp_path / "g.png")
    win.open_path(tmp_path / "g.png")
    wait(app, win)
    win.on_spiral()
    wait(app, win)
    win.on_lines()
    wait(app, win)
    win.tabs.setCurrentIndex(win.sections.index(win.vect_section))
    win.vect_kind_box.setCurrentIndex(win.vect_kind_box.findData("mix"))
    win.mix_mode.setCurrentIndex(win.mix_mode.findData("mosaic"))
    for i in range(win.mix_list.count()):
        it = win.mix_list.item(i)
        it.setCheckState(Qt.CheckState.Checked if it.data(Qt.ItemDataRole.UserRole)
                         in ("spiral", "lines") else Qt.CheckState.Unchecked)
    win.mosaic_n.slider.setValue(4)
    win.mosaic_angle.slider.setValue(6)
    win.on_mix()
    wait(app, win)
    s = win.session
    assert win.canvas.edit_mode == "mosaic"
    t = s.mosaic_tiles[1]
    cx, cy = t.center
    # glisser d'un point à droite du centre vers un point en dessous : +90°
    win.canvas.editStarted.emit(cx + 5, cy)
    win.canvas.editMoved.emit(cx + 3, cy + 3)
    assert win.canvas._zone_live is not None
    win.canvas.editFinished.emit(cx, cy + 5)
    wait(app, win)
    assert abs(s.mosaic_tiles[1].angle - (t.angle + 90)) < 0.2
    assert s.mosaic_order[-1] == 1
    # Mixer garde la rotation à la main ; « Annuler les rotations » l'enlève
    win.on_mix()
    wait(app, win)
    assert "1" in s.mix_selection["mosaic"]["angles"]
    win.on_mosaic_unrotate()
    wait(app, win)
    assert not s.mix_selection["mosaic"]["angles"]
    # clic hors de la mosaïque : rien
    x, y, w, h = s.layout().image_rect_mm
    win.canvas.editStarted.emit(x - 50, y - 50)
    assert win._edit is None


def test_language_switch(win, app):
    import re
    from PySide6.QtWidgets import QAbstractButton, QLabel
    from assistant_artistique import gui, i18n
    st = gui.settings()
    before = st.value("lang", "fr")
    try:
        win.set_language("en")
        assert i18n.lang() == "en" and win.lang_actions["en"].isChecked()
        tabs = [win.tabs.tabText(i) for i in range(win.tabs.count())]
        assert tabs == ["Project", "Image", "Vectorisation", "Creation", "Assembly",
                        "SVG Editing", "3D", "GCODE"]
        assert win.stipple_btn.text() == "Stippling"
        assert win.vect_kind_box.itemText(0) == "Outline of flat areas"
        assert win.menuBar().actions()[0].text() == "File"
        # presque plus de français visible
        fr = re.compile(r"[éèàùçêâôîû]")
        left = [w.text() for w in win.findChildren(QLabel) + win.findChildren(QAbstractButton)
                if fr.search(w.text()) and w.text() != "Français"]
        assert len(left) <= 2, left
        win.say("Chargez d'abord une image.")
        assert win.feedback.text() == "Load an image first."
        assert st.value("lang") == "en"
    finally:
        win.set_language("fr")
        st.setValue("lang", before)
    tabs = [win.tabs.tabText(i) for i in range(win.tabs.count())]
    assert tabs[3] == "Création" and win.stipple_btn.text() == "Pointillisme"
    assert win.menuBar().actions()[0].text() == "Fichier"

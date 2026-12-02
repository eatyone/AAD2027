"""Interface graphique PySide6 (remplace ControlP5 + SDrop)."""

from __future__ import annotations

import math
import re
import sys
import time
import traceback
from pathlib import Path
from typing import Callable

from dataclasses import replace

import numpy as np
from PySide6.QtCore import (QElapsedTimer, QEvent, QObject, QPointF, QRectF, QRunnable, QSize,
                            QSettings, QSizeF, Qt, QThreadPool, QTimer, QUrl, Signal)
from PySide6.QtGui import (QAction, QActionGroup, QColor, QDesktopServices, QIcon, QImage, QKeySequence,
                           QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QShortcut)
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout,
                               QCheckBox, QLabel, QMainWindow, QMessageBox, QPushButton,
                               QDoubleSpinBox, QLineEdit, QScrollArea, QSizePolicy, QSpinBox,
                               QAbstractItemView, QListWidget, QListWidgetItem, QSplitter, QStackedWidget, QTabBar,
                               QSlider, QToolButton, QVBoxLayout, QWidget)

from . import art, cutout, i18n
from .config import GUI_OUTPUT_DIR, ORIENTATIONS, PAPER_FORMATS
from .geometry import Drawing, point_count
from .layout import paper_size
from .pipeline import MERGE_LAYERS, VECTOR_KINDS, Result, Session

IMAGE_FILTER = "Images (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp)"
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".webp"}
PROJECT_EXT = ".AAD"
PROJECT_EXTS = {".aad", ".eatyone"}         # minuscules ; .eatyone : ancienne version
PROJECT_FILTER = "Projet AAD2027 (*.AAD *.aad *.eatyone)"

# Couleurs des passes successives dans l'aperçu du GCODE (changement de stylo)
PASS_COLORS = (QColor(0, 116, 217), QColor(0, 0, 0), QColor(0, 150, 90), QColor(200, 110, 0))

# Largeurs du panneau de gauche (redimensionnable : PANEL_MIN..PANEL_MAX)
PANEL_W = 380          # largeur par défaut
PANEL_MIN, PANEL_MAX = 345, 760
LABEL_W = 100          # largeur minimale des libellés ; ils s'élargissent avec le panneau
LABEL_MAX = 190
VALUE_W = 56

NAVY, BLUE = "rgb(0,45,90)", "rgb(0,116,217)"
STYLE = f"""
QMainWindow {{ background: rgb(235,235,235); }}
#canvasFrame {{ background: rgb(245,245,245); }}
#panel, #panelScroll, #panelScroll > QWidget > QWidget {{ background: rgb(235,235,235); }}
QLabel {{ color: rgb(90,90,90); }}
QLabel:disabled, QCheckBox:disabled {{ color: rgb(180,180,180); }}
#mainSplitter::handle {{ background: transparent; margin: 0 3px;
                         border-left: 2px dotted rgb(195,200,210); }}
#mainSplitter::handle:hover {{ border-left: 2px solid {BLUE}; }}
#feedback {{ background: rgb(235,235,235); padding: 6px; color: rgb(110,110,110); }}

QLineEdit#valueEdit {{ border: 1px solid {BLUE}; border-radius: 4px; padding: 1px 4px;
                      background: white; }}
/* barre d'onglets en haut */
#tabBar {{ background: transparent; }}
#tabBar::tab {{ background: rgb(222,224,228); color: {NAVY}; font-weight: bold;
                font-size: 13px; padding: 8px 16px; margin-right: 3px; border: none;
                border-top-left-radius: 6px; border-top-right-radius: 6px; }}
#tabBar::tab:selected {{ background: {NAVY}; color: white; }}
#tabBar::tab:hover:!selected {{ background: rgb(200,214,232); }}
#tabLine {{ background: {NAVY}; }}
/* sections (pages des onglets) */
#section {{ background: rgb(248,248,248); border-radius: 6px; }}
#sectionHeader {{ background: {NAVY}; color: white; font-weight: bold;
                  font-size: 13px; padding: 7px 10px; border: none;
                  border-top-left-radius: 6px; border-top-right-radius: 6px;
                  text-align: left; }}
#sectionHeader:!checked {{ border-radius: 6px; }}
#sectionHeader:hover {{ background: {BLUE}; }}
#sectionBody {{ background: rgb(248,248,248); border-bottom-left-radius: 6px;
                border-bottom-right-radius: 6px; }}
#subtitle {{ color: {NAVY}; font-weight: bold; font-size: 11px;
             border-bottom: 1px solid rgb(215,220,228); padding-bottom: 2px; }}
#value {{ color: rgb(60,60,60); }}
#path {{ color: rgb(130,130,130); font-size: 11px; }}

/* boutons : principal (bleu foncé) et secondaire (clair) */
QPushButton {{ background: {NAVY}; color: white; border: none; border-radius: 4px;
               padding: 5px 8px; min-height: 18px; }}
QPushButton:hover {{ background: {BLUE}; }}
QPushButton:disabled {{ background: rgb(190,196,204); color: rgb(240,240,240); }}
QPushButton#secondary {{ background: white; color: {NAVY}; border: 1px solid rgb(190,200,215); }}
QPushButton#secondary:hover {{ border-color: {BLUE}; color: {BLUE}; }}
QPushButton#secondary:checked {{ background: rgb(214,230,248); color: {NAVY};
                                 border: 1px solid {BLUE}; font-weight: bold; }}
QPushButton#secondary:disabled {{ color: rgb(180,180,180); border-color: rgb(220,220,220); }}
QComboBox {{ background: white; color: rgb(60,60,60); padding: 3px 6px;
             border: 1px solid rgb(190,200,215); border-radius: 4px; }}
"""


# --------------------------------------------------------------------------
# Exécution en arrière-plan (l'interface reste réactive pendant les calculs)
# --------------------------------------------------------------------------

class _Signals(QObject):
    done = Signal(object)
    failed = Signal(str)


class _Task(QRunnable):
    def __init__(self, fn: Callable[[], object]):
        super().__init__()
        self.fn = fn
        self.signals = _Signals()

    def run(self):
        try:
            result = self.fn()
        except Exception as exc:  # noqa: BLE001 — remonté à l'interface
            traceback.print_exc()
            self.signals.failed.emit(str(exc))
        else:
            self.signals.done.emit(result)


# --------------------------------------------------------------------------
# Rendu du tracé (exécuté en arrière-plan)
# --------------------------------------------------------------------------

# boîte englobante (mm), chemin, nb de points, couleur (stylo) ou None : noir
Chunk = tuple


def _hits(box: QRectF, visible: QRectF, margin: float = 1.0) -> bool:
    """Le morceau de tracé est-il dans la vue ? Le cadre est élargi : celui d'un
    trait parfaitement horizontal ou vertical est plat (hauteur ou largeur
    nulle), et QRectF.intersects le croirait toujours hors de la vue."""
    return box.adjusted(-margin, -margin, margin, margin).intersects(visible)


def render_view(chunks: list[Chunk], size: QSize, dpr: float, scale: float,
                origin: QPointF, paper: tuple[float, float], pen_mm: float) -> QImage:
    """Dessine le tracé tel qu'il apparaît à l'écran pour une vue donnée,
    avec l'épaisseur réelle du stylo, dans une image transparente."""
    img = QImage(max(1, round(size.width() * dpr)), max(1, round(size.height() * dpr)),
                 QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(dpr)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(origin)
    p.scale(scale, scale)
    p.setClipRect(QRectF(0, 0, *paper))
    pen = QPen(QColor(0, 0, 0))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    # angles « biseautés » : sur des segments très courts le rendu est quasi
    # identique aux angles arrondis, et 7 à 8 fois plus rapide
    pen.setJoinStyle(Qt.PenJoinStyle.BevelJoin)
    if pen_mm * scale * dpr > 1.0:
        pen.setWidthF(pen_mm)                 # épaisseur réelle, en mm
    else:
        pen.setCosmetic(True)                 # plus fin qu'un pixel : 1 px
        pen.setWidthF(1.0)
    p.setPen(pen)
    visible = QRectF(-origin / scale, QSizeF(size.width(), size.height()) / scale)
    visible.adjust(-pen_mm, -pen_mm, pen_mm, pen_mm)
    current = None
    for box, path, _n, color in chunks:
        if _hits(box, visible, max(pen_mm, 1.0)):
            if color != current:
                pen.setColor(QColor(color or "#000000"))
                p.setPen(pen)
                current = color
            p.drawPath(path)
    p.end()
    return img


class _RenderTask(QRunnable):
    def __init__(self, gen: int, args: tuple):
        super().__init__()
        self.gen, self.args = gen, args
        self.signals = _Signals()

    def run(self):
        try:
            img = render_view(*self.args)
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self.signals.failed.emit(str(exc))
        else:
            self.signals.done.emit((self.gen, img, self.args[3], QPointF(self.args[4])))


# --------------------------------------------------------------------------
# Zone d'affichage : la feuille de papier à l'échelle
# --------------------------------------------------------------------------

class Canvas(QWidget):
    """Affiche la feuille au format choisi, avec l'image ou le tracé à
    l'endroit où ils seront imprimés. Toutes les coordonnées sont en mm.

    Navigation :
    - molette de souris, pincement du touchpad, ou Cmd/Ctrl + défilement : zoom
      centré sur le pointeur ;
    - défilement à deux doigts sur le touchpad, ou glisser avec la souris :
      déplacement ;
    - double-clic, ou Cmd/Ctrl + 0 : ajuster la feuille à la fenêtre.

    Le tracé est dessiné à l'épaisseur du stylo dans une image calculée en
    arrière-plan. Pendant un zoom ou un déplacement, cette image est
    simplement agrandie / déplacée, puis recalculée quand le geste s'arrête.
    """

    MIN_ZOOM, MAX_ZOOM = 0.2, 60.0      # par rapport à la feuille ajustée
    CHUNK = 256                         # points par morceau de tracé

    zoomChanged = Signal(float)
    clicked = Signal(float, float)       # clic sans glisser : position en mm sur la feuille
    # outils d'édition (mode "rotate" / "scale") : glisser du bouton gauche, en mm
    editStarted = Signal(float, float)
    editMoved = Signal(float, float)
    editFinished = Signal(float, float)
    editHover = Signal(float, float)     # outil Guide : souris survolée, bouton relâché
    editDoubleClicked = Signal(float, float)
    editKey = Signal(str)                # "enter" / "escape" / "backspace" (outil Guide)

    def __init__(self, paper_mm: tuple[float, float], pen_mm: float = 0.3):
        super().__init__()
        self.setMinimumSize(450, 450)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self._paper = paper_mm
        self._pen_mm = pen_mm
        self._frame = True              # cadre de la feuille (comme dans les SVG)
        self._reach = None              # surface de travail du traceur (mm)
        self._travels: list | None = None   # déplacements à vide du GCODE (mm)
        self._guides: list = []             # guides des hachures en flux (mm)
        self._zones: list = []              # zones de détail du Sketch (mm)
        self._zone_live = None
        self._guide_live = None
        self._gc = None                     # prévisualisation d'un fichier GCODE
        self._overlay: QImage | None = None  # surfaces sélectionnées (calque bleu)
        self._overlay_rect = QRectF()
        self._press_pos: QPointF | None = None
        self._edit_mode: str | None = None   # None, "rotate" ou "scale"
        self._editing = False
        self._edit_box: np.ndarray | None = None   # cadre du SVG édité (4 coins, mm)
        self._edit_label = ""
        self._gc_progress = 0               # nombre de mouvements déjà exécutés
        self._gc_show_travel = True
        self._label = ""
        self._image: QImage | None = None
        self._image_rect = QRectF()
        # tracé découpé en morceaux : seuls les morceaux visibles sont dessinés
        self._chunks: list[Chunk] | None = None
        # vue : écran = origine + mm × échelle
        self._scale = 1.0
        self._origin = QPointF()
        self._fitted = True             # la vue suit la taille de la fenêtre
        self._drag_from: QPointF | None = None
        # rendu en arrière-plan
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._gen = 0                   # numéro de la vue / du contenu courant
        self._cache: tuple[int, QImage, float, QPointF] | None = None
        self._rendering = False
        self._render_again = False
        self._tasks: set[_RenderTask] = set()
        self._settle = QTimer(self, singleShot=True, interval=150)
        self._settle.timeout.connect(self._request_render)

    # ------------------------------------------------------------ rendu
    def _view_changed(self, settle: bool = True):
        """La vue a changé : l'image en cache sera recalée, puis recalculée."""
        self._gen += 1
        if settle:
            self._settle.start()
        else:
            self._request_render()
        self.update()

    def _request_render(self):
        if self._chunks is None or self.width() <= 0:
            return
        if self._rendering:
            self._render_again = True
            return
        self._rendering = True
        self._render_again = False
        args = (self._chunks, self.size(), self.devicePixelRatioF(), self._scale,
                QPointF(self._origin), self._paper, self._pen_mm)
        task = _RenderTask(self._gen, args)
        self._tasks.add(task)

        def done(result, task=task):
            self._tasks.discard(task)
            self._rendering = False
            gen, img, scale, origin = result
            if self._chunks is not None and (self._cache is None or gen > self._cache[0]):
                self._cache = (gen, img, scale, origin)
                self.update()
            if self._render_again or gen != self._gen:
                self._request_render()

        def failed(_msg, task=task):
            self._tasks.discard(task)
            self._rendering = False

        task.signals.done.connect(done)
        task.signals.failed.connect(failed)
        self._pool.start(task)

    @property
    def render_up_to_date(self) -> bool:
        return self._chunks is None or (self._cache is not None and self._cache[0] == self._gen)

    def wait_render(self, timeout_ms: int = 10000):
        """Attend la fin du rendu (utile pour les tests et les captures)."""
        timer = QElapsedTimer()
        timer.start()
        while not self.render_up_to_date and timer.elapsed() < timeout_ms:
            self._settle.stop()
            if not self._rendering:
                self._request_render()
            QApplication.processEvents()
            self._pool.waitForDone(20)
        QApplication.processEvents()

    # ------------------------------------------------------------ contenu
    def set_paper(self, paper_mm: tuple[float, float], label: str = ""):
        if paper_mm != self._paper:
            self._paper = paper_mm
            self._fitted = True
        self._label = label
        self.update()

    def show_gcode(self, preview, show_travel: bool = True):
        """Prévisualise un GCODE (gcode.Preview) : tracés en noir, déplacements à
        vide en pointillés rouges, position du stylo selon la progression."""
        draw_chunks, travel_chunks = [], []
        n = len(preview)
        if n:
            # tracés : suites de mouvements stylo baissé qui s'enchaînent
            idx = np.flatnonzero(preview.draw)
            if len(idx):
                breaks = np.flatnonzero((np.diff(idx) != 1) |
                                        (np.hypot(*(preview.start[idx[1:]] -
                                                    preview.end[idx[:-1]]).T) > 1e-6)) + 1
                layer_of = preview.layer if preview.layer is not None and len(preview.layer) \
                    else np.zeros(n, int)
                for run in np.split(idx, breaks):
                    color = PASS_COLORS[int(layer_of[run[0]]) % len(PASS_COLORS)] \
                        if preview.pauses else QColor(0, 0, 0)
                    pts = np.vstack([preview.start[run[:1]], preview.end[run]])
                    for a in range(0, len(run), self.CHUNK):
                        seg = pts[a:a + self.CHUNK + 1]
                        path = QPainterPath()
                        path.moveTo(*seg[0])
                        for x, y in seg[1:]:
                            path.lineTo(float(x), float(y))
                        (x0, y0), (x1, y1) = seg.min(axis=0), seg.max(axis=0)
                        draw_chunks.append((QRectF(x0, y0, x1 - x0, y1 - y0), path,
                                            int(run[a]), int(run[min(a + self.CHUNK, len(run)) - 1]),
                                            seg, color))
            tidx = np.flatnonzero(~preview.draw)
            for a in range(0, len(tidx), self.CHUNK):
                part = tidx[a:a + self.CHUNK]
                path = QPainterPath()
                for i in part:
                    path.moveTo(*preview.start[i])
                    path.lineTo(*preview.end[i])
                allp = np.vstack([preview.start[part], preview.end[part]])
                (x0, y0), (x1, y1) = allp.min(axis=0), allp.max(axis=0)
                travel_chunks.append((QRectF(x0, y0, x1 - x0, y1 - y0), path,
                                      int(part[0]), int(part[-1]), part))
        self._gc = dict(preview=preview, draw=draw_chunks, travel=travel_chunks)
        self._gc_progress = n
        self._gc_show_travel = show_travel
        self._image = None
        self._chunks = None
        self._cache = None
        self._travels = None
        self.update()

    def set_gcode_progress(self, k: int):
        if self._gc is not None:
            self._gc_progress = int(min(max(k, 0), len(self._gc["preview"])))
            self.update()

    def set_gcode_travel(self, on: bool):
        self._gc_show_travel = on
        self.update()

    def clear_gcode(self):
        self._gc = None

    @property
    def gcode_active(self) -> bool:
        return self._gc is not None

    def _draw_gcode(self, p: QPainter):
        gc = self._gc
        pv, k = gc["preview"], self._gc_progress
        scale = self._scale
        p.save()
        p.translate(self._origin)
        p.scale(scale, scale)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        visible = QRectF(-self._origin / scale, QSizeF(self.width(), self.height()) / scale)
        pen = QPen(QColor(0, 0, 0))
        if self._pen_mm * scale > 1.0:
            pen.setWidthF(self._pen_mm)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.BevelJoin)
        else:
            pen.setCosmetic(True)
        current = None
        for box, path, first, last, pts, color in gc["draw"]:
            if first >= k or not _hits(box, visible):
                continue
            if color != current:
                pen.setColor(color)
                p.setPen(pen)
                current = color
            if last < k:
                p.drawPath(path)
            else:                                    # morceau en cours de tracé
                part = pts[:k - first + 1]
                if len(part) > 1:
                    q = QPainterPath()
                    q.moveTo(*part[0])
                    for x, y in part[1:]:
                        q.lineTo(float(x), float(y))
                    p.drawPath(q)
        if self._gc_show_travel:
            tpen = QPen(QColor(220, 40, 40, 210))
            tpen.setCosmetic(True)
            tpen.setWidthF(1.2)
            tpen.setStyle(Qt.PenStyle.DashLine)
            p.setPen(tpen)
            for box, path, first, last, part in gc["travel"]:
                if first >= k or not _hits(box, visible):
                    continue
                if last < k:
                    p.drawPath(path)
                else:
                    q = QPainterPath()
                    for i in part[part < k]:
                        q.moveTo(*pv.start[i])
                        q.lineTo(*pv.end[i])
                    p.drawPath(q)
        p.restore()
        # position du stylo
        if len(pv) and k < len(pv):
            i = max(k - 1, 0)
            pos = pv.end[i] if k > 0 else pv.start[0]
            down = bool(pv.draw[min(k, len(pv) - 1)])
            c = self._origin + QPointF(*pos) * scale
            p.setPen(QPen(QColor(255, 255, 255), 2))
            p.setBrush(QColor(0, 116, 217) if down else QColor(220, 40, 40))
            p.drawEllipse(c, 6, 6)

    def set_overlay(self, mask: np.ndarray | None, res_mm: float = 0.1,
                    rgba=(0, 116, 217, 90)):
        """Calque coloré sur les pixels vrais de `mask` (carte de la feuille)."""
        if mask is None or not mask.any():
            self._overlay = None
            self.update()
            return
        h, w = mask.shape
        f = max(1, int(math.ceil(max(h, w) / 1600)))       # calque allégé
        small = mask[::f, ::f]
        sh, sw = small.shape
        img = np.zeros((sh, sw, 4), np.uint8)
        r, g, b, a = rgba
        img[small] = (b, g, r, a)                           # ARGB32 en mémoire : B, G, R, A
        self._overlay = QImage(img.data, sw, sh, 4 * sw, QImage.Format.Format_ARGB32).copy()
        self._overlay_rect = QRectF(0, 0, sw * f * res_mm, sh * f * res_mm)
        self.update()

    def set_guides(self, guides, live=None):
        """Guides des hachures en flux (mm), dessinés en violet par-dessus le
        tracé ; `live` : le guide en cours de tracé."""
        self._guides = [np.asarray(g, float) for g in (guides or []) if len(g) > 1]
        self._guide_live = None if live is None or len(live) < 2 else np.asarray(live, float)
        self.update()

    def set_zones(self, zones, live=None):
        """Zones de détail du Sketch (polygones en mm), en orange par-dessus
        l'image ou le tracé ; `live` : la zone en cours de tracé."""
        self._zones = [np.asarray(z, float) for z in (zones or []) if len(z) > 2]
        self._zone_live = None if live is None or len(live) < 2 else np.asarray(live, float)
        self.update()

    def set_travels(self, travels):
        """Affiche (ou masque, avec None) les déplacements à vide en rouge."""
        self._travels = travels
        self.update()

    def set_reach(self, rect):
        """Surface atteinte par le traceur (mm sur la feuille) ; None : toute."""
        self._reach = None if rect is None else tuple(float(v) for v in rect)
        self.update()

    def set_frame(self, on: bool):
        self._frame = on
        self.update()

    def set_pen_width(self, pen_mm: float):
        self._pen_mm = pen_mm
        if self._chunks is not None:
            self._view_changed(settle=False)

    def show_image(self, img: np.ndarray, rect_mm: tuple[float, float, float, float]):
        h, w = img.shape[:2]
        data = np.ascontiguousarray(img)
        self._image = QImage(data.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()
        self._image_rect = QRectF(*rect_mm)
        self._chunks = None
        self._cache = None
        self._gc = None
        self._overlay = None
        self.update()

    def show_drawing(self, drawing_mm: Drawing, colors=None):
        """`colors` : une couleur par tracé (stylo), ou une seule pour tout le
        dessin ; None : noir."""
        chunks: list[Chunk] = []
        if colors is None or isinstance(colors, str):
            colors = [colors] * len(drawing_mm)
        for poly, color in zip(drawing_mm, colors):
            for start in range(0, len(poly) - 1, self.CHUNK):
                seg = poly[start:start + self.CHUNK + 1]
                (x0, y0), (x1, y1) = seg.min(axis=0), seg.max(axis=0)
                path = QPainterPath()
                path.moveTo(float(seg[0, 0]), float(seg[0, 1]))
                for x, y in seg[1:]:
                    path.lineTo(float(x), float(y))
                chunks.append((QRectF(x0, y0, x1 - x0, y1 - y0), path, len(seg), color))
        self._chunks = chunks
        self._image = None
        self._cache = None
        self._travels = None
        self._gc = None
        self._overlay = None
        self._guides, self._guide_live = [], None
        self._view_changed(settle=False)

    # ------------------------------------------------------------ vue
    def _fit_scale(self) -> float:
        pw, ph = self._paper
        return max(1e-6, min((self.width() - 40) / pw, (self.height() - 50) / ph))

    def fit(self):
        """Ajuste la feuille entière à la fenêtre."""
        pw, ph = self._paper
        self._scale = self._fit_scale()
        self._origin = QPointF((self.width() - pw * self._scale) / 2,
                               (self.height() - 20 - ph * self._scale) / 2)
        self._fitted = True
        self.zoomChanged.emit(self.zoom)
        self._view_changed()

    @property
    def zoom(self) -> float:
        """Facteur de zoom par rapport à la feuille ajustée (1 = feuille entière)."""
        return self._scale / self._fit_scale()

    def zoom_by(self, factor: float, anchor: QPointF | None = None):
        """Zoome d'un facteur, en gardant fixe le point `anchor` (écran)."""
        if anchor is None:
            anchor = QPointF(self.width() / 2, self.height() / 2)
        fit = self._fit_scale()
        new_scale = min(max(self._scale * factor, fit * self.MIN_ZOOM), fit * self.MAX_ZOOM)
        mm = (anchor - self._origin) / self._scale
        self._scale = new_scale
        self._origin = anchor - mm * new_scale
        self._fitted = False
        self.zoomChanged.emit(self.zoom)
        self._view_changed()

    def pan_by(self, dx: float, dy: float):
        self._origin += QPointF(dx, dy)
        self._fitted = False
        self._view_changed()

    def resizeEvent(self, e):
        if self._fitted:
            self.fit()
        else:
            self._view_changed()
        super().resizeEvent(e)

    def showEvent(self, e):
        if self._fitted:
            self.fit()
        super().showEvent(e)

    # ------------------------------------------------------------ souris / touchpad
    def wheelEvent(self, e):
        mods = e.modifiers()
        zoom_mod = mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier)
        trackpad = e.phase() != Qt.ScrollPhase.NoScrollPhase or not e.pixelDelta().isNull()
        if trackpad and not zoom_mod:
            d = e.pixelDelta() if not e.pixelDelta().isNull() else e.angleDelta() / 4
            self.pan_by(d.x(), d.y())
        else:
            delta = e.angleDelta().y() or e.pixelDelta().y()
            self.zoom_by(1.0015 ** delta, e.position())
        e.accept()

    def event(self, e):
        # pincement / double-tape à deux doigts du touchpad (macOS)
        if e.type() == QEvent.Type.NativeGesture:
            g = e.gestureType()
            if g == Qt.NativeGestureType.ZoomNativeGesture:
                self.zoom_by(1.0 + e.value(), e.position())
                return True
            if g == Qt.NativeGestureType.SmartZoomNativeGesture:
                if self._fitted:
                    self.zoom_by(3.0, e.position())
                else:
                    self.fit()
                return True
        return super().event(e)

    # ------------------------------------------------------------ outils d'édition
    EDIT_CURSORS = {None: Qt.CursorShape.OpenHandCursor, "rotate": Qt.CursorShape.CrossCursor,
                    "crop": Qt.CursorShape.CrossCursor,
                    "orbit": Qt.CursorShape.PointingHandCursor,
                    "move": Qt.CursorShape.SizeAllCursor,
                    "guide": Qt.CursorShape.CrossCursor,
                    "zone": Qt.CursorShape.CrossCursor,
                    "mosaic": Qt.CursorShape.SizeAllCursor,
                    "drip": Qt.CursorShape.PointingHandCursor,
                    "scale": Qt.CursorShape.SizeFDiagCursor}

    def set_edit_mode(self, mode: str | None):
        """None : clic = sélection, glisser = déplacer la vue. "rotate" / "scale" :
        glisser du bouton gauche fait tourner / redimensionne (signaux edit*) ;
        le bouton du milieu et le touchpad déplacent toujours la vue."""
        if mode == self._edit_mode:
            return
        self._edit_mode = mode
        self._editing = False
        self.setMouseTracking(mode == "guide")
        self.setCursor(self.EDIT_CURSORS.get(mode, Qt.CursorShape.OpenHandCursor))
        self.update()

    @property
    def edit_mode(self) -> str | None:
        return self._edit_mode

    def set_edit_box(self, corners, label: str = ""):
        """Cadre du dessin en cours d'édition (4 coins en mm) et sa légende."""
        self._edit_box = None if corners is None else np.asarray(corners, float)
        self._edit_label = label
        self.update()

    def to_mm(self, pos: QPointF) -> tuple[float, float]:
        mm = (pos - self._origin) / self._scale
        return mm.x(), mm.y()

    def mousePressEvent(self, e):
        if self._edit_mode and e.button() == Qt.MouseButton.LeftButton:
            self._editing = True
            self.editStarted.emit(*self.to_mm(e.position()))
            return
        if e.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
            self._drag_from = e.position()
            self._press_pos = e.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self._editing:
            self.editMoved.emit(*self.to_mm(e.position()))
            return
        if self._edit_mode == "guide" and self._drag_from is None:
            self.editHover.emit(*self.to_mm(e.position()))
            return
        if self._drag_from is not None:
            d = e.position() - self._drag_from
            self._drag_from = e.position()
            self.pan_by(d.x(), d.y())

    def mouseReleaseEvent(self, e):
        if self._editing and e.button() == Qt.MouseButton.LeftButton:
            self._editing = False
            self.editFinished.emit(*self.to_mm(e.position()))
            return
        self._drag_from = None
        self.setCursor(self.EDIT_CURSORS.get(self._edit_mode, Qt.CursorShape.OpenHandCursor))
        if self._press_pos is not None and e.button() == Qt.MouseButton.LeftButton:
            moved = (e.position() - self._press_pos).manhattanLength()
            if moved < 5:                                   # un clic, pas un glisser
                mm = (e.position() - self._origin) / self._scale
                self.clicked.emit(mm.x(), mm.y())
        self._press_pos = None

    def mouseDoubleClickEvent(self, e):
        if self._edit_mode == "guide" and e.button() == Qt.MouseButton.LeftButton:
            self.editDoubleClicked.emit(*self.to_mm(e.position()))
            return
        if self._edit_mode:
            return
        self.fit()

    def keyPressEvent(self, e):
        if self._edit_mode == "guide":
            k = {Qt.Key.Key_Return: "enter", Qt.Key.Key_Enter: "enter",
                 Qt.Key.Key_Escape: "escape", Qt.Key.Key_Backspace: "backspace",
                 Qt.Key.Key_Delete: "backspace"}.get(e.key())
            if k:
                self.editKey.emit(k)
                return
        super().keyPressEvent(e)

    # ------------------------------------------------------------ dessin
    def _draw_thin(self, p: QPainter):
        """Tracé rapide en trait d'1 px (en attendant le premier rendu)."""
        scale = self._scale
        p.save()
        p.translate(self._origin)
        p.scale(scale, scale)
        p.setClipRect(QRectF(0, 0, *self._paper))
        pen = QPen(QColor(0, 0, 0))
        pen.setCosmetic(True)
        p.setPen(pen)
        visible = QRectF(-self._origin / scale, QSizeF(self.width(), self.height()) / scale)
        budget = 150_000                      # au-delà, on attend le rendu complet
        current = None
        for box, path, n, color in self._chunks:
            if _hits(box, visible):
                if color != current:
                    pen.setColor(QColor(color or "#000000"))
                    p.setPen(pen)
                    current = color
                p.drawPath(path)
                budget -= n
                if budget < 0:
                    break
        p.restore()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(245, 245, 245))
        pw, ph = self._paper
        scale, ox, oy = self._scale, self._origin.x(), self._origin.y()
        sheet = QRectF(ox, oy, pw * scale, ph * scale)

        p.fillRect(sheet.translated(3, 3), QColor(215, 215, 215))
        p.fillRect(sheet, QColor(255, 255, 255))

        if self._gc is not None:
            self._draw_gcode(p)
        elif self._image is not None:
            p.save()
            p.translate(ox, oy)
            p.scale(scale, scale)
            p.setClipRect(QRectF(0, 0, pw, ph))
            # de près, on montre les vrais pixels plutôt qu'un flou
            px_size = scale * self._image_rect.width() / max(1, self._image.width())
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, px_size < 3)
            p.drawImage(self._image_rect, self._image)
            p.restore()
        elif self._chunks is not None:
            if self._cache is None:
                self._draw_thin(p)
            else:
                _, img, c_scale, c_origin = self._cache
                f = scale / c_scale
                if abs(f - 1) < 1e-9 and c_origin == self._origin:
                    p.drawImage(QPointF(0, 0), img)
                else:   # vue changée depuis le rendu : on recale l'image
                    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                    size = QSizeF(img.width(), img.height()) / img.devicePixelRatio()
                    p.drawImage(QRectF(self._origin - c_origin * f, size * f), img)

        if self._overlay is not None and self._chunks is not None:
            p.save()
            p.translate(self._origin)
            p.scale(scale, scale)
            p.drawImage(self._overlay_rect, self._overlay)
            p.restore()

        if self._travels and self._chunks is not None:
            path = QPainterPath()
            for a, b in self._travels:
                path.moveTo(*a)
                path.lineTo(*b)
            pen = QPen(QColor(220, 40, 40, 200))
            pen.setCosmetic(True)
            pen.setWidthF(1.2)
            pen.setStyle(Qt.PenStyle.DashLine)
            p.save()
            p.translate(self._origin)
            p.scale(scale, scale)
            p.setPen(pen)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.drawPath(path)
            p.restore()

        if (self._guides or self._guide_live is not None) and self._chunks is not None \
                and self._gc is None:
            p.save()
            p.translate(self._origin)
            p.scale(scale, scale)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            for k, g in enumerate([*self._guides, *([self._guide_live]
                                                    if self._guide_live is not None else [])]):
                path = QPainterPath()
                path.moveTo(*g[0])
                for q in g[1:]:
                    path.lineTo(float(q[0]), float(q[1]))
                pen = QPen(QColor(170, 40, 200, 220))
                pen.setCosmetic(True)
                pen.setWidthF(2.2)
                if g is self._guide_live:
                    pen.setStyle(Qt.PenStyle.DashLine)
                p.setPen(pen)
                p.drawPath(path)
                # flèche au bout : sens du tracé
                a, b = g[-2], g[-1]
                d = np.asarray(b) - np.asarray(a)
                n = float(np.hypot(*d))
                if n > 1e-9:
                    d = d / n * (3.0 / max(scale / 3, 0.3))
                    lft = np.asarray(b) - d + np.array([-d[1], d[0]]) * 0.5
                    rgt = np.asarray(b) - d - np.array([-d[1], d[0]]) * 0.5
                    p.drawLine(QPointF(*b), QPointF(*lft))
                    p.drawLine(QPointF(*b), QPointF(*rgt))
            p.restore()

        if (self._zones or self._zone_live is not None) and self._gc is None:
            p.save()
            p.translate(self._origin)
            p.scale(scale, scale)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            for z in [*self._zones, *([self._zone_live] if self._zone_live is not None
                                      else [])]:
                poly = QPolygonF([QPointF(float(q[0]), float(q[1])) for q in z])
                pen = QPen(QColor(240, 120, 0, 230))
                pen.setCosmetic(True)
                pen.setWidthF(2.0)
                if z is self._zone_live:
                    pen.setStyle(Qt.PenStyle.DashLine)
                p.setPen(pen)
                p.setBrush(QColor(255, 150, 0, 40))
                p.drawPolygon(poly)
            p.restore()

        if self._edit_box is not None and self._gc is None:
            # cadre du SVG en cours d'édition, avec son centre et ses poignées
            pts = [self._origin + QPointF(float(c[0]), float(c[1])) * scale
                   for c in self._edit_box]
            p.save()
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen = QPen(QColor(230, 120, 0))
            pen.setCosmetic(True)
            pen.setWidthF(1.2)
            pen.setStyle(Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPolygon(pts)
            p.setPen(QPen(QColor(230, 120, 0), 1.2))
            p.setBrush(QColor(255, 255, 255))
            for q in pts:
                p.drawRect(QRectF(q.x() - 4, q.y() - 4, 8, 8))
            c = sum(pts, QPointF()) / 4
            p.drawLine(c + QPointF(-6, 0), c + QPointF(6, 0))
            p.drawLine(c + QPointF(0, -6), c + QPointF(0, 6))
            if self._edit_label:
                fm = p.fontMetrics()
                tw = fm.horizontalAdvance(self._edit_label) + 14
                box = QRectF(c.x() - tw / 2, c.y() + 12, tw, fm.height() + 8)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(230, 120, 0))
                p.drawRoundedRect(box, 4, 4)
                p.setPen(QColor(255, 255, 255))
                p.drawText(box, Qt.AlignmentFlag.AlignCenter, self._edit_label)
            p.restore()

        if self._reach is not None and self._gc is None:
            # hors de portée du traceur : grisé, bord en tirets rouges
            x0, y0, x1, y1 = self._reach
            zone = QRectF(ox + x0 * scale, oy + y0 * scale, (x1 - x0) * scale,
                          (y1 - y0) * scale)
            p.save()
            outside = QPainterPath()
            outside.addRect(sheet)
            inner = QPainterPath()
            inner.addRect(zone.intersected(sheet))
            p.fillPath(outside.subtracted(inner), QColor(200, 60, 60, 38))
            pen = QPen(QColor(200, 40, 40))
            pen.setCosmetic(True)
            pen.setWidthF(1.2)
            pen.setStyle(Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(zone.intersected(sheet))
            p.restore()

        if self._frame:
            # cadre de la feuille : exactement le bord du format (repère, trait fin)
            pen = QPen(QColor(0, 116, 217))
            pen.setCosmetic(True)
            pen.setWidthF(1.0)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(sheet)

        if self._image is None and self._chunks is None and self._gc is None:
            p.setPen(QColor(170, 170, 170))
            p.drawText(sheet, Qt.AlignmentFlag.AlignCenter,
                       "Glissez une image ici\nou cliquez sur Open")
        # légende en bas : format + zoom, sur un bandeau pour rester lisible
        band = QRectF(0, self.height() - 22, self.width(), 22)
        p.fillRect(band, QColor(245, 245, 245, 230))
        p.setPen(QColor(130, 130, 130))
        p.drawText(band, Qt.AlignmentFlag.AlignCenter,
                   f"{self._label}   ·   stylo {self._pen_mm:g} mm   ·   "
                   f"zoom {self.zoom * 100:.0f} %   (double-clic : vue d'ensemble)")
        p.end()


# --------------------------------------------------------------------------
# Fenêtre principale
# --------------------------------------------------------------------------

_NUMBER = re.compile(r"[-+]?\d+(?:[.,]\d+)?")


def parse_number(text: str) -> float | None:
    """Premier nombre d'un texte (virgule ou point décimal), ou None."""
    m = _NUMBER.search(text.replace("\u202f", "").replace("\xa0", ""))
    return float(m.group().replace(",", ".")) if m else None


class LabeledSlider(QWidget):
    """Curseur sur une ligne : nom | curseur | valeur. `fmt` met en forme la valeur.

    Double-clic sur la valeur : on la tape au clavier (Entrée pour valider,
    Échap pour annuler). La valeur tapée est ramenée au cran le plus proche
    du curseur, dans ses limites."""

    def __init__(self, label: str, lo: int, hi: int, value: int,
                 on_change: Callable[[int], None], unit: str = "",
                 fmt: Callable[[int], str] | None = None, tip: str = ""):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.caption = QLabel(label)
        self.caption.setFixedWidth(LABEL_W)
        self.caption.setProperty("rowLabel", True)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(lo, hi)
        self.slider.setValue(value)
        self.slider.setAccessibleName(label)
        self.value = QLabel(objectName="value")
        self.value.setFixedWidth(VALUE_W)
        self.value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.value.setToolTip("Double-clic pour taper une valeur.")
        self.value.setCursor(Qt.CursorShape.IBeamCursor)
        self.value.installEventFilter(self)
        self.editor = QLineEdit(objectName="valueEdit")
        self.editor.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.editor.hide()
        self.editor.installEventFilter(self)
        self.editor.returnPressed.connect(self._commit_edit)
        self._label, self._unit = label, unit
        self._fmt = fmt or (lambda v: f"{v}{unit}")
        # la case de valeur s'adapte au texte le plus long (ex. « 5000 mm/min »)
        fm = self.value.fontMetrics()
        longest = max(fm.horizontalAdvance(self._fmt(v)) for v in (lo, hi, (lo + hi) // 2))
        self.value.setFixedWidth(max(VALUE_W, longest + 8))
        self.editor.setFixedWidth(self.value.width())
        self._update_caption(value)
        self.slider.valueChanged.connect(self._update_caption)
        self.slider.valueChanged.connect(on_change)
        if tip:
            for w in (self, self.caption, self.slider):
                w.setToolTip(tip)
        lay.addWidget(self.caption)
        lay.addWidget(self.slider, 1)
        lay.addWidget(self.value)
        lay.addWidget(self.editor)

    # ---- saisie au clavier
    def eventFilter(self, obj, event):
        t = event.type()
        if obj is self.value and t == QEvent.Type.MouseButtonDblClick and self.isEnabled():
            self.start_edit()
            return True
        if obj is self.editor:
            if t == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
                self._end_edit()
                return True
            if t == QEvent.Type.FocusOut and self.editor.isVisible():
                self._commit_edit()
        return super().eventFilter(obj, event)

    def start_edit(self):
        num = parse_number(self.value.text())
        self.editor.setText("" if num is None else f"{num:g}".replace(".", ","))
        self.value.hide()
        self.editor.show()
        self.editor.setFocus()
        self.editor.selectAll()

    def _end_edit(self):
        self.editor.hide()
        self.value.show()

    def _commit_edit(self):
        if not self.editor.isVisible():
            return
        text = self.editor.text()
        self._end_edit()
        v = self.slider_value_for(text)
        if v is not None:
            self.slider.setValue(v)

    def slider_value_for(self, text: str) -> int | None:
        """Cran du curseur dont la valeur affichée est la plus proche du
        nombre tapé (None si le texte n'est pas un nombre)."""
        x = parse_number(text)
        if x is None:
            return None
        lo, hi = self.slider.minimum(), self.slider.maximum()
        step = max(1, (hi - lo) // 20000)
        table = []
        for v in range(lo, hi + 1, step):        # l'affichage peut ne pas être linéaire
            n = parse_number(self._fmt(v))
            if n is not None:
                table.append((n, v))
        if not table:
            return None
        return min(table, key=lambda nv: (abs(nv[0] - x), nv[1]))[1]

    def _update_caption(self, v: int):
        self.value.setText(self._fmt(v))

    def set_value_silently(self, v: int):
        """Change la position sans prévenir (utilisé par Réinitialiser)."""
        self.slider.blockSignals(True)
        self.slider.setValue(v)
        self.slider.blockSignals(False)
        self._update_caption(v)


class Section(QWidget):
    """Section repliable du panneau (accordéon) : un titre cliquable et son contenu."""

    toggled = Signal(bool)

    def __init__(self, title: str, expanded: bool = True):
        super().__init__(objectName="section")
        self.title = title
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.header = QToolButton(objectName="sectionHeader")
        self.header.setText(title)
        self.header.setCheckable(True)
        self.header.setChecked(expanded)
        self.header.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.header.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.header.setAccessibleName(f"Section {title}")
        self.header.toggled.connect(self.set_expanded)
        self.body = QWidget(objectName="sectionBody")
        self.content = QVBoxLayout(self.body)
        self.content.setContentsMargins(12, 8, 12, 12)
        self.content.setSpacing(6)
        lay.addWidget(self.header)
        lay.addWidget(self.body)
        self.set_expanded(expanded)

    def set_expanded(self, on: bool):
        self.header.blockSignals(True)
        self.header.setChecked(on)
        self.header.blockSignals(False)
        self.header.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
        self.body.setVisible(on)
        self.toggled.emit(on)

    @property
    def expanded(self) -> bool:
        return self.body.isVisibleTo(self)

    def add(self, w: QWidget) -> QWidget:
        self.content.addWidget(w)
        return w

    def subtitle(self, text: str):
        lab = QLabel(text, objectName="subtitle")
        self.content.addSpacing(4)
        self.content.addWidget(lab)
        return lab


class AutoStack(QWidget):
    """Pile de pages : une seule visible, et la hauteur suit la page affichée.

    Les pages cachées ne comptent pas dans la mise en page (contrairement à un
    QStackedWidget, qui garde la hauteur de la plus grande page)."""

    currentChanged = Signal(int)

    def __init__(self):
        super().__init__()
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(0)
        self._pages: list[QWidget] = []
        self._current = -1

    def addWidget(self, w: QWidget) -> int:
        self._pages.append(w)
        self._lay.addWidget(w)
        if self._current < 0:
            self._current = 0
        w.setVisible(len(self._pages) - 1 == self._current)
        return len(self._pages) - 1

    def count(self) -> int:
        return len(self._pages)

    def widget(self, k: int) -> QWidget | None:
        return self._pages[k] if 0 <= k < len(self._pages) else None

    def currentIndex(self) -> int:
        return self._current

    def currentWidget(self) -> QWidget | None:
        return self.widget(self._current)

    def setCurrentIndex(self, k: int):
        if not 0 <= k < len(self._pages) or k == self._current:
            return
        old = self.currentWidget()
        self._current = k
        self._pages[k].setVisible(True)
        if old is not None:
            old.setVisible(False)
        self.currentChanged.emit(k)

    def _resize_to_current(self, _i=None):
        self.updateGeometry()


class Page(QWidget):
    """Groupe de contrôles (page d'un générateur), même interface que Section."""

    def __init__(self):
        super().__init__()
        self.content = QVBoxLayout(self)
        self.content.setContentsMargins(0, 0, 0, 0)
        self.content.setSpacing(6)

    def add(self, w: QWidget) -> QWidget:
        self.content.addWidget(w)
        return w

    def subtitle(self, text: str):
        self.content.addSpacing(4)
        self.content.addWidget(QLabel(text, objectName="subtitle"))


def settings() -> QSettings:
    """Réglages mémorisés de l'application (nom interne conservé depuis EATYone)."""
    return QSettings("EATYone", "AssistantArtistique")


def init_language(code: str | None = None) -> str:
    """Langue de l'interface : `code` (ligne de commande), sinon celle mémorisée,
    sinon le français."""
    i18n.install()
    if code is None:
        code = str(settings().value("lang", "fr") or "fr")
    i18n.set_lang(code)
    return i18n.lang()


class MainWindow(QMainWindow):
    def __init__(self, session: Session | None = None):
        super().__init__()
        i18n.install()
        self.session = session or Session(output_dir=GUI_OUTPUT_DIR)
        self.pool = QThreadPool.globalInstance()
        self._tasks: set[_Task] = set()
        self._shown: str | None = None      # "image", "filtered" ou un type de tracé
        self._busy_now = False
        self.setWindowTitle("AAD2027 — Assistant Artistique Digital")
        self.resize(1280, 1000)
        self.setAcceptDrops(True)
        self.setStyleSheet(STYLE)
        g = self.session.gcode
        if not (g.max_x or g.max_y):          # surface de travail du traceur, mémorisée
            st = QSettings("EATYone", "AssistantArtistique")
            try:
                g.max_x = float(st.value("work_max_x", 0) or 0)
                g.max_y = float(st.value("work_max_y", 0) or 0)
            except (TypeError, ValueError):
                pass
        self._build()
        self._build_menus()
        self._update_actions()
        self._update_project_label()
        i18n.retranslate(self)

    # ------------------------------------------------------------ layout
    def _build(self):
        p = self.session.params
        # le panneau est reconstruit à chaque projet : on oublie les anciens widgets
        self.pen_combos = {}
        self.param_sliders: dict[str, list] = {}
        self._slider_log: list = []
        self._edit_rest = False
        root = QWidget()
        outer = QHBoxLayout(root)
        outer.setContentsMargins(20, 12, 20, 20)
        outer.setSpacing(0)

        panel = QWidget(objectName="panel")
        col = QVBoxLayout(panel)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(10)

        # boutons d'action désactivés pendant un calcul
        self.buttons: list[QPushButton] = []

        def button(section: Section | QHBoxLayout, text: str, slot, tip: str = "",
                   secondary: bool = False) -> QPushButton:
            b = QPushButton(text, objectName="secondary" if secondary else "")
            b.clicked.connect(slot)
            if tip:
                b.setToolTip(tip)
            (section.add if hasattr(section, "add") else section.addWidget)(b)
            self.buttons.append(b)
            return b

        def row(section: Section) -> QHBoxLayout:
            w = QWidget()
            lay = QHBoxLayout(w)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(6)
            section.add(w)
            return lay

        def slider(section, label, lo, hi, attr, unit="", factor=1, fmt=None,
                   live=False, tip=""):
            """`factor` : valeur du paramètre = position / factor."""
            def setter(v, attr=attr):
                val = v if factor == 1 else v / factor
                if factor < 1:                  # ex. points ×100 : valeur entière
                    val = int(round(val))
                self._set_param(attr, val)
                if live:
                    self._preview_timer.start()
            start = round(getattr(p, attr) * factor)
            s = LabeledSlider(label, lo, hi, start, setter, unit, fmt, tip)
            section.add(s)
            self.param_sliders.setdefault(attr, []).append((s, factor))
            self._slider_log.append((attr, s, factor))
            return s

        # aperçu en direct des réglages d'image (regroupé toutes les 60 ms)
        self._preview_timer = QTimer(self, singleShot=True, interval=60)
        self._preview_timer.timeout.connect(self._refresh_preview)
        # réécriture des SVG regroupée : 400 ms après le dernier mouvement
        self._svg_timer = QTimer(self, singleShot=True, interval=400)
        self._svg_timer.timeout.connect(self._rewrite_svgs)

        # ===================================================== 1 · Fichiers
        files = Section("Projet")
        files.subtitle("Projet")
        self.project_label = QLabel(objectName="path")
        self.project_label.setWordWrap(True)
        files.add(self.project_label)
        r = row(files)
        self.project_save_btn = button(r, "Enregistrer", self.on_project_save,
                                       "Enregistre le projet (⌘S) : image, réglages, tracés, "
                                       "SVG édité, STL. Les SVG et GCODE sont déjà dans son "
                                       "dossier.")
        button(r, "Enregistrer sous…", self.on_project_save_as,
               "Copie le projet dans un nouveau dossier, sous un autre nom (⇧⌘S).",
               secondary=True)
        r = row(files)
        self.project_open_btn = button(r, "Ouvrir…", self.on_project_open,
                                       "Ouvre un autre projet (⇧⌘O).", secondary=True)
        button(r, "Nouveau…", self.on_project_new,
               "Crée un nouveau projet dans le dossier de votre choix (⌘N).", secondary=True)
        self.show_btn = button(r, "Afficher", self.on_show_files,
                               "Ouvre le dossier du projet dans le Finder.", secondary=True)
        self.out_label = self.project_label        # (ancien libellé du dossier de sortie)

        files.subtitle("Exporter")
        r = row(files)
        self.export_svg_btn = button(r, "Exporter les SVG…", self.on_export_svgs,
                                     "Copie tous les SVG produits (vectorisation, création, "
                                     "fusion, SVG édité, STL…) dans le dossier de votre choix.")
        self.export_gcode_btn = button(r, "Exporter les GCODE…", self.on_export_gcodes,
                                       "Génère le GCODE de tous les tracés (réglages de "
                                       "l'onglet GCODE) dans le dossier de votre choix.")
        self.save_btn = button(files, "Exporter l'aperçu sous…", self.on_save_as,
                               "Enregistre ce qui est affiché sous le nom de votre "
                               "choix (⌥⌘S) : le SVG, ou l'image.", secondary=True)

        files.subtitle("Sortie")
        fr = row(files)
        lab = QLabel("Format")
        lab.setFixedWidth(LABEL_W)
        lab.setProperty("rowLabel", True)
        fr.addWidget(lab)
        self.paper_box = QComboBox()
        for name, (w, h) in PAPER_FORMATS.items():
            self.paper_box.addItem(f"{name}  ({w:g} × {h:g} mm)", name)
        self.paper_box.setCurrentIndex(list(PAPER_FORMATS).index(p.paper))
        self.paper_box.setToolTip("Taille de la feuille. Le dessin y est agrandi au maximum, "
                                  "avec une marge de 10 mm.")
        self.paper_box.setAccessibleName("Format du papier")
        self.paper_box.currentIndexChanged.connect(
            lambda i: self.on_paper(self.paper_box.itemData(i)))
        fr.addWidget(self.paper_box, 1)
        self.orient_btns: dict[str, list[QPushButton]] = {k: [] for k in ORIENTATIONS}
        orow = row(files)
        lab = QLabel("Orientation")
        lab.setFixedWidth(LABEL_W)
        lab.setProperty("rowLabel", True)
        orow.addWidget(lab)
        self._orientation_buttons(orow)
        pen = slider(files, "Épaisseur", 1, 150, "pen_width_mm", factor=10,
                     fmt=lambda v: f"{v / 10:.1f} mm",
                     tip="Épaisseur du trait dans l'aperçu et les SVG (0,1 à 15 mm).")
        pen.slider.valueChanged.connect(self._on_pen_width)
        self.frame_check = QCheckBox("Tracer le cadre de la feuille")
        self.frame_check.setChecked(p.draw_frame)
        self.frame_check.setToolTip("Ajoute un rectangle exactement aux dimensions du format "
                                    "(A2…A5) dans tous les SVG : repère pour centrer le "
                                    "dessin dans le logiciel de GCODE (id=\"cadre\", trait "
                                    "de 0,01 mm, non destiné à être tracé).")
        self.frame_check.toggled.connect(self._on_frame)
        files.add(self.frame_check)

        files.subtitle("Surface de travail du traceur")
        hint = QLabel("Distance maximale que le traceur peut parcourir depuis son origine "
                      "(0 : sans limite). Les dessins sont placés dans cette zone ; en dehors, "
                      "la feuille est grisée et le GCODE signale les traits inaccessibles.",
                      objectName="path")
        hint.setWordWrap(True)
        files.add(hint)
        self.work_spins = {}
        for key, text, tip in (("max_x", "Largeur (X)", "Course maximale sur l'axe X."),
                               ("max_y", "Longueur (Y)", "Course maximale sur l'axe Y.")):
            r = row(files)
            lab = QLabel(text)
            lab.setFixedWidth(LABEL_W)
            lab.setProperty("rowLabel", True)
            lab.setToolTip(tip)
            r.addWidget(lab)
            sp = QDoubleSpinBox()
            sp.setRange(0, 5000)
            sp.setDecimals(0)
            sp.setSingleStep(10)
            sp.setSuffix(" mm")
            sp.setSpecialValueText("sans limite")
            sp.setKeyboardTracking(False)
            sp.setToolTip(tip)
            sp.setValue(getattr(self.session.gcode, key))
            sp.valueChanged.connect(lambda v, key=key: self.on_work_area(**{key: v}))
            r.addWidget(sp, 1)
            self.work_spins[key] = sp

        # ============================================== 2 · Image originale
        image = Section("Image")
        image.subtitle("Photo")
        r = row(image)
        self.open_btn = button(r, "Ouvrir une image…", self.on_open,
                               "Ouvrir une photo (⌘O), copiée dans le dossier du projet. "
                               "Vous pouvez aussi la glisser dans la fenêtre.")
        self.img_export_btn = button(r, "Exporter l'image…", self.on_image_export,
                                     "Enregistre l'image telle qu'elle est maintenant "
                                     "(cadrage, lumière, détourage ; filtrée si le filtre est "
                                     "affiché) en PNG ou JPEG.", secondary=True)
        self._build_framing(image, button, row)
        image.subtitle("Lumière")
        self.adjust_sliders = {
            "brightness": slider(image, "Luminosité", -100, 100, "brightness", live=True,
                                 fmt=lambda v: f"{v:+d}",
                                 tip="Éclaircit ou assombrit toute l'image."),
            "contrast": slider(image, "Contraste", -100, 100, "contrast", live=True,
                               fmt=lambda v: f"{v:+d}",
                               tip="-100 : gris uniforme · +100 : contraste ×4."),
            "exposure": slider(image, "Exposition", -30, 30, "exposure", factor=10, live=True,
                               fmt=lambda v: f"{v / 10:+.1f} IL",
                               tip="Comme un temps de pose : +1 IL = deux fois plus de lumière."),
        }
        image.subtitle("Détourage")
        fr = row(image)
        lab = QLabel("Méthode")
        lab.setFixedWidth(LABEL_W)
        lab.setProperty("rowLabel", True)
        fr.addWidget(lab)
        self.cut_method = QComboBox()
        self.cut_method.addItem("IA (sujet principal)", "ai")
        self.cut_method.addItem("GrabCut (fond uniforme)", "grabcut")
        self.cut_method.setCurrentIndex(0 if p.cutout_method == "ai" else 1)
        self.cut_method.setAccessibleName("Méthode de détourage")
        self.cut_method.setToolTip(
            "IA : reconnaît le sujet (personne, animal, objet) sur la plupart des photos.\n"
            "GrabCut : sans téléchargement ; marche bien si le fond est assez uniforme "
            "et le sujet dans le cadre.")
        fr.addWidget(self.cut_method, 1)
        self.cut_margin = slider(image, "Cadre", 0, 30, "cutout_margin", " %",
                                 tip="GrabCut : marge autour du sujet. Tout ce qui est dans "
                                     "cette marge est considéré comme du fond.")
        r = row(image)
        self.cutout_btn = button(r, "Détourer", self.on_cutout,
                                 "Repérer le sujet et mettre le fond en blanc.")
        self.cut_enable = QCheckBox("Fond blanc")
        self.cut_enable.setToolTip("Activer / désactiver le fond blanc sans recalculer.")
        self.cut_enable.toggled.connect(self._on_cut_enable)
        r.addWidget(self.cut_enable)
        self.cut_sliders = [
            slider(image, "Seuil", 5, 95, "cutout_threshold", " %", live=True,
                   tip="Plus haut : seules les zones sûres restent. Plus bas : le sujet "
                       "s'étend."),
            slider(image, "Marge sujet", -20, 20, "cutout_grow", " px", live=True,
                   fmt=lambda v: f"{v:+d} px",
                   tip="Élargit (+) ou resserre (−) le sujet, pour retirer un liseré de fond."),
            slider(image, "Adoucir bord", 0, 10, "cutout_feather", " px", live=True,
                   tip="Fondu entre le sujet et le blanc."),
        ]
        self.cut_largest = QCheckBox("Garder seulement le plus grand objet")
        self.cut_largest.setChecked(p.cutout_keep_largest)
        self.cut_holes = QCheckBox("Boucher les trous du sujet")
        self.cut_holes.setChecked(p.cutout_fill_holes)
        self.cut_holes.setToolTip("Remplit les zones de fond enfermées dans le sujet.")
        for cb, attr in ((self.cut_largest, "cutout_keep_largest"),
                         (self.cut_holes, "cutout_fill_holes")):
            cb.toggled.connect(lambda on, attr=attr: (setattr(self.session.params, attr, on),
                                                      self._preview_timer.start()))
            image.add(cb)
        self.cut_widgets = [*self.cut_sliders, self.cut_largest, self.cut_holes]

        def method_changed(i):
            self.session.params.cutout_method = self.cut_method.itemData(i)
            self.cut_margin.setEnabled(self.session.params.cutout_method == "grabcut")
        self.cut_method.currentIndexChanged.connect(method_changed)
        method_changed(self.cut_method.currentIndex())

        image.subtitle("Filtre")
        slider(image, "Postérisation", 2, 32, "posterize", tip="Nombre de niveaux de gris.")
        slider(image, "Flou", 0, 8, "blur", tip="Adoucit l'image avant la postérisation.")
        r = row(image)
        self.filter_btn = button(r, "Appliquer le filtre", self.on_filter,
                                 "Gris + flou + postérisation. La spirale et les lignes "
                                 "utiliseront cette image.")
        self.reset_btn = button(r, "Réinitialiser", self.on_reset,
                                "Revenir à l'image d'origine (filtre et lumière à zéro).",
                                secondary=True)

        # ================================================= 3 · Vectorisation
        vect = Section("Vectorisation")
        vect.subtitle("Stylo")
        self._pen_combo(vect, row, "vector", "Stylo", "les vectorisations (et leur mix)")
        self.vect_kind_box = QComboBox()
        for key, text in self.VECT_TYPES:
            self.vect_kind_box.addItem(text, key)
        self.vect_kind_box.setAccessibleName("Type de vectorisation")
        self.vect_kind_box.setToolTip("Choisissez la vectorisation à régler et à calculer. "
                                      "✓ : déjà calculée (gardée pour le Mix).")
        r = row(vect)
        lab = QLabel("Type")
        lab.setFixedWidth(LABEL_W)
        lab.setProperty("rowLabel", True)
        r.addWidget(lab)
        r.addWidget(self.vect_kind_box, 1)
        self.vect_stack = AutoStack()
        self.vect_pages: dict[str, int] = {}

        def vpage(key):
            page = Page()
            self.vect_pages[key] = self.vect_stack.addWidget(page)
            return page

        def page_hint(pg, text):
            h = QLabel(text, objectName="path")
            h.setWordWrap(True)
            pg.add(h)

        # ---- zones de détail (toutes les vectorisations sauf le mix)
        self.zone_box = zb = Page()
        zb.subtitle("Zones de détail")
        page_hint(zb, "Entourez une zone (un visage…), puis réglez le style deux fois : "
                      "« Zone de détail » (fin) et « Hors des zones » (plus grossier) — "
                      "comme une photo nette sur fond flou.")
        r = row(zb)
        self.zone_btns = {}
        for key, text, tip in (
                ("ellipse", "Ellipse", "Glissez sur l'image pour tracer une ellipse."),
                ("lasso", "Lasso", "Dessinez le contour de la zone à main levée.")):
            b = button(r, text, lambda _=False, k=key: self.on_zone_tool(k), tip,
                       secondary=True)
            b.setCheckable(True)
            self.zone_btns[key] = b
        self.zone_cutout_btn = button(
            r, "Sujet détouré", self.on_zone_cutout,
            "La zone de détail devient le sujet détouré (onglet Image, Détourage).",
            secondary=True)
        r = row(zb)
        self.zone_undo_btn = button(r, "Annuler la dernière", self.on_zone_undo,
                                    "Retire la dernière zone tracée.", secondary=True)
        self.zone_clear_btn = button(r, "Effacer les zones", self.on_zone_clear,
                                     "Plus de zones : toute l'image avec les mêmes réglages.",
                                     secondary=True)
        self.zone_label = QLabel(objectName="path")
        self.zone_label.setWordWrap(True)
        zb.add(self.zone_label)
        slider(zb, "Fondu", 0, 400, "sketch_zone_feather", "", 2,
               lambda v: f"{v / 2:g} mm",
               tip="Largeur de la transition entre la zone nette et le reste, jusqu'à "
                   "200 mm (sauf Contour : coupure nette).")
        r = row(zb)
        lab = QLabel("Réglages de")
        lab.setFixedWidth(LABEL_W)
        lab.setProperty("rowLabel", True)
        r.addWidget(lab)
        self.zone_edit_btns = {}
        for key, text, tip in (
                ("zone", "Zone de détail", "Les curseurs du style règlent l'intérieur des "
                                           "zones (et toute l'image s'il n'y a pas de zone)."),
                ("rest", "Hors des zones", "Les curseurs du style règlent l'extérieur des "
                                           "zones. Les réglages grisés sont communs.")):
            b = QPushButton(text, objectName="secondary")
            b.setCheckable(True)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, k=key: self.set_zone_edit(k == "rest"))
            r.addWidget(b, 1)
            self.zone_edit_btns[key] = b
        self.zone_edit_btns["zone"].setChecked(True)
        self.zone_edit_banner = QLabel(
            "Vous réglez HORS DES ZONES : les curseurs grisés sont communs aux deux.",
            objectName="path")
        self.zone_edit_banner.setWordWrap(True)
        self.zone_edit_banner.setStyleSheet("color: #c25e00; font-weight: 600;")
        self.zone_edit_banner.setVisible(False)
        zb.add(self.zone_edit_banner)
        vect.add(zb)
        self._vect_slider_start = len(self._slider_log)

        pg = vpage("outline")
        page_hint(pg, "Suit les bords des zones de l'image postérisée (réglages "
                      "Postérisation / Flou de l'onglet Image).")
        button(pg, "Surprise !", lambda: self.on_vect_surprise("outline"),
               "Tire au hasard des réglages pour ce style, puis calcule.", secondary=True)
        slider(pg, "Simplification", 0, 50, "simplify",
               tip="Espacement des points du contour (0 = tous les pixels).")
        slider(pg, "Adoucissement", 0, 100, "outline_smooth", " %",
               tip="Arrondit le contour simplifié, qui sinon reste fait de segments "
                   "droits : 0 % = segments, 100 % = courbes très douces.")
        slider(pg, "Flou", 0, 8, "outline_blur",
               tip="Flou ajouté avant de tracer (en plus de celui de l'onglet Image) : "
                   "moins de petits détails.")
        self.outline_btn = button(pg, "Tracer le contour", self.on_outline,
                                  "Contours des zones de l'image postérisée "
                                  "(réglages Postérisation / Flou).")
        pg = vpage("wave")
        page_hint(pg, "Un seul trait, en spirale depuis le centre ou en lignes parallèles, "
                      "qui ondule plus fort dans les zones sombres.")
        button(pg, "Surprise !", lambda: self.on_vect_surprise(
            self.vect_kind_box.currentData()), "Tire au hasard des réglages pour ce style, puis calcule.", secondary=True)
        self.lines_angle = slider(pg, "Angle (lignes)", 0, 180, "angle", "°",
               tip="Orientation des lignes : 0° horizontales, 90° verticales.")
        slider(pg, "Amplitude", 0, 20, "amplitude", tip="Hauteur des vagues dans les zones sombres.")
        slider(pg, "Écart", 5, 30, "distance", tip="Distance entre deux spires ou deux lignes.")
        slider(pg, "Largeur vagues", 1, 20, "wave_width", " ×",
               tip="Élargit les vagues (×1 = vagues d'origine, très serrées).")
        slider(pg, "Lissage", 0, 30, "smoothing", " px",
               tip="La hauteur des vagues varie en douceur le long du trait.")
        slider(pg, "Aplatissement", 0, 100, "flatten", " %",
               tip="Atténue les vagues ; 100 % = trait lisse.")
        slider(pg, "Arrondi", 0, 100, "rounding", " %",
               tip="Des dents de scie (0 %) à la sinusoïde (100 %). "
                   "Visible surtout avec des vagues larges.")
        slider(pg, "Simplification", 0, 100, "simplify2",
               tip="Rééchantillonne le trait tous les N pixels (0 = aucun).")
        slider(pg, "Flou", 0, 100, "wave_blur", "", 10, lambda v: f"{v / 10:.1f} mm",
               tip="Flou de l'image : les vagues suivent des tons plus doux.")
        r = row(pg)
        self.spiral_btn = button(r, "Spirale", self.on_spiral, "Tracer une spirale depuis le centre.")
        self.lines_btn = button(r, "Lignes", self.on_lines, "Tracer des lignes parallèles orientées.")
        pg = vpage("stipple")
        page_hint(pg, "Des points répartis selon les tons (nombreux dans le sombre), dessinés "
                      "en formes, reliés en un seul trait (TSP), ou en diagramme de Voronoï "
                      "ou de Delaunay.")

        def combo_row(label, items, current, tip):
            fr = row(pg)
            lab = QLabel(label)
            lab.setFixedWidth(LABEL_W)
            lab.setProperty("rowLabel", True)
            fr.addWidget(lab)
            box = QComboBox()
            for text, key in items:
                box.addItem(text, key)
            box.setCurrentIndex(max(0, box.findData(current)))
            box.setAccessibleName(label)
            box.setToolTip(tip)
            fr.addWidget(box, 1)
            return box, fr.parentWidget()

        button(pg, "Surprise !", lambda: self.on_vect_surprise("stipple"),
               "Tire au hasard une méthode, un rendu (formes, trait continu, Voronoï, "
               "Delaunay…) et leurs réglages, puis calcule.", secondary=True)
        pg.subtitle("Points")
        self.stipple_method_box, _w = combo_row(
            "Méthode", (("LBG (plus régulier)", "lbg"), ("Lloyd (classique)", "lloyd")),
            p.stipple_method,
            "LBG (Linde-Buzo-Gray) : chaque point porte la même quantité d'encre ; les "
            "cellules trop chargées sont coupées en deux, les trop légères supprimées. "
            "Répartition plus régulière, dégradés plus doux, sans grappes.\n"
            "Lloyd : chaque point va au centre de sa cellule.")
        self.stipple_method_box.currentIndexChanged.connect(
            lambda i: setattr(self.session.params, "stipple_method",
                              self.stipple_method_box.itemData(i)))
        slider(pg, "Points", 2, 300, "stipple_points", factor=0.01,
               fmt=lambda v: f"{v * 100:,}".replace(",", " "),
               tip="Nombre de points (environ, avec LBG). Ils se concentrent dans les zones "
                   "sombres.")
        slider(pg, "Itérations", 0, 60, "stipple_iterations",
               tip="Passes de répartition : plus il y en a, plus les points sont "
                   "régulièrement espacés. 0 = semis brut (Lloyd).")
        slider(pg, "Gamma", 30, 300, "stipple_gamma", factor=100,
               fmt=lambda v: f"{v / 100:.2f}",
               tip="Répartition des tons : > 1 vide les gris moyens, < 1 les remplit.")

        pg.subtitle("Rendu")
        self.shape_box, _w = combo_row(
            "Rendu", (("● Cercles", "circle"), ("■ Carrés", "square"),
                      ("▲ Triangles", "triangle"), ("〰 Trait continu (TSP)", "tsp"),
                      ("⬡ Voronoï (arêtes)", "voronoi"),
                      ("⬢ Cellules de Voronoï", "cells"),
                      ("△ Triangulation (Delaunay)", "delaunay")),
            p.stipple_shape,
            "Formes : une forme à chaque point (carrés et triangles inscrits dans le cercle).\n"
            "Trait continu : un seul trait passe par tous les points (problème du voyageur "
            "de commerce) — aucun lever de stylo.\n"
            "Voronoï : les frontières entre points ; cellules : chaque cellule séparée.\n"
            "Delaunay : les triangles qui relient les points voisins.")
        self.stipple_shape_widgets = shp = []
        shp.append(slider(pg, "Taille min", 1, 50, "stipple_rmin", factor=10,
                          fmt=lambda v: f"{v / 10:.1f} mm",
                          tip="Rayon (du cercle, ou du cercle qui entoure la forme) dans les "
                              "zones claires."))
        shp.append(slider(pg, "Taille max", 2, 100, "stipple_rmax", factor=10,
                          fmt=lambda v: f"{v / 10:.1f} mm",
                          tip="Rayon (du cercle, ou du cercle qui entoure la forme) dans les "
                              "zones sombres."))
        self.rotation_slider = slider(pg, "Rotation", 0, 180, "shape_rotation", "°",
                                      tip="Orientation des carrés et des triangles.")
        shp.append(self.rotation_slider)
        self.random_rot = QCheckBox("Rotation aléatoire")
        self.random_rot.setChecked(p.shape_random_rotation)
        self.random_rot.setToolTip("Chaque forme reçoit une orientation au hasard "
                                   "(toujours la même pour les mêmes réglages).")
        pg.add(self.random_rot)
        shp.append(self.random_rot)
        self.no_overlap = QCheckBox("Formes sans contact")
        self.no_overlap.setChecked(p.stipple_no_overlap)
        self.no_overlap.setToolTip("Réduit les formes trop proches pour qu'elles ne se touchent "
                                   "pas (en tenant compte de l'épaisseur du trait).")
        self.no_overlap.toggled.connect(lambda on: setattr(self.session.params,
                                                           "stipple_no_overlap", on))
        pg.add(self.no_overlap)
        shp.append(self.no_overlap)
        self.tsp_smooth = slider(pg, "Arrondi", 0, 4, "stipple_tsp_smooth",
                                 fmt=lambda v: "aucun" if not v else f"{v} passe{'s' * (v > 1)}",
                                 tip="Arrondit les angles du trait continu (coupe des coins).")
        self.cell_inset = slider(pg, "Retrait", 0, 30, "stipple_cell_inset", factor=10,
                                 fmt=lambda v: f"{v / 10:.1f} mm",
                                 tip="Espace entre deux cellules voisines.")
        self.max_edge = slider(pg, "Longueur max", 0, 300, "stipple_max_edge", factor=10,
                               fmt=lambda v: "sans limite" if not v else f"{v / 10:.1f} mm",
                               tip="Delaunay : retire les arêtes plus longues (pas de grands "
                                   "triangles dans le clair).\nCellules : ignore les cellules "
                                   "plus larges (le clair reste vide).")
        self.fill_box, self.fill_row = combo_row(
            "Remplissage", (("Vides (contour seul)", "empty"), ("Hachurés", "hatched")),
            p.stipple_fill, "Vides : le contour de la forme. Hachurés : contour + hachures, "
                            "tracés d'un seul trait.")
        self.hatch_sliders = [
            slider(pg, "Écart hachures", 1, 30, "hatch_spacing", factor=10,
                   fmt=lambda v: f"{v / 10:.1f} mm",
                   tip="Distance entre deux hachures. Proche de l'épaisseur du trait : "
                       "forme pleine."),
            slider(pg, "Angle hachures", 0, 180, "hatch_angle", "°",
                   tip="Orientation des hachures."),
        ]

        def shape_changed(*_):
            prm = self.session.params
            prm.stipple_shape = kind = self.shape_box.currentData()
            prm.shape_random_rotation = self.random_rot.isChecked()
            prm.stipple_fill = self.fill_box.currentData()
            shapes = kind in ("circle", "square", "triangle")
            for w_ in self.stipple_shape_widgets:
                w_.setVisible(shapes)
            poly = kind in ("square", "triangle")
            self.random_rot.setEnabled(poly)
            self.rotation_slider.setEnabled(poly and not prm.shape_random_rotation)
            self.tsp_smooth.setVisible(kind == "tsp")
            self.cell_inset.setVisible(kind == "cells")
            self.max_edge.setVisible(kind in ("cells", "delaunay"))
            fill = shapes
            self.fill_row.setVisible(fill)
            for sl in self.hatch_sliders:
                sl.setVisible(fill)
                sl.setEnabled(prm.stipple_fill == "hatched")
            btn = getattr(self, "stipple_btn", None)
            if btn is not None:
                btn.setText({"tsp": "Trait continu", "voronoi": "Voronoï",
                             "cells": "Cellules", "delaunay": "Triangulation"}.get(
                                 kind, "Pointillisme"))
        self.shape_box.currentIndexChanged.connect(shape_changed)
        self.random_rot.toggled.connect(shape_changed)
        self.fill_box.currentIndexChanged.connect(shape_changed)
        self._stipple_shape_changed = shape_changed
        self.stipple_btn = button(pg, "Pointillisme", self.on_stipple,
                                  "Calcule les points puis le rendu choisi.")
        shape_changed()

        pg = vpage("sketch")
        hint = QLabel("Des traits continus partent des zones les plus sombres et « effacent » "
                      "ce qu'ils couvrent, jusqu'à reproduire la densité voulue.",
                      objectName="path")
        hint.setWordWrap(True)
        pg.add(hint)
        mm = lambda v: f"{v / 10:.1f} mm"                       # noqa: E731
        self.sketch_sliders = {}

        def sk(label, lo, hi, attr, unit="", factor=1, fmt=None, tip=""):
            self.sketch_sliders[attr] = (slider(pg, label, lo, hi, attr, unit, factor, fmt,
                                                tip=tip), factor)

        r = row(pg)
        button(r, "Surprise !", self.on_sketch_surprise,
               "Tire au hasard un style (hachures, crayon libre, géométrique, griffonné…) "
               "et calcule le Sketch.", secondary=True)
        button(r, "Réinitialiser", self.on_sketch_reset,
               "Remet les réglages du Sketch à leurs valeurs par défaut.", secondary=True)
        sk("Densité", 5, 100, "sketch_density", " %",
           tip="Part de l'encre de l'image à reproduire : plus haut = plus de traits, "
               "les gris clairs finissent par être dessinés aussi.")
        sk("Vecteurs max", 0, 400, "sketch_max_segments", "", 0.002,
           lambda v: "sans limite" if not v else str(v * 500),
           tip="Limite le nombre de segments tracés (0 : sans limite). Pratique pour un "
               "tracé plus rapide, plus léger.")
        sk("Angle tests", 2, 72, "sketch_angles",
           tip="Directions essayées à chaque pas. Peu = traits anguleux, motifs "
               "(3, 4, 6 : triangles, carrés, hexagones) ; beaucoup = suit l'image de près.")
        sk("Segment min", 2, 200, "sketch_seg_min", "", 10, mm,
           tip="Longueur la plus courte d'un segment. Courts : plus de détails.")
        sk("Segment max", 2, 300, "sketch_seg_max", "", 10, mm,
           tip="Longueur la plus longue d'un segment. Longs : coups de crayon plus tendus.")
        sk("Trait max", 5, 1000, "sketch_squiggle", "", 1, lambda v: f"{v} mm",
           tip="Longueur maximale d'un trait continu (sans lever le stylo).")
        sk("Écart toléré", 0, 100, "sketch_deviation", " %",
           tip="Un trait s'arrête quand ce qu'il traverse devient plus clair que son "
               "départ de plus de ce pourcentage : bas = traits courts et fidèles.")
        sk("Effacement", 10, 255, "sketch_erase",
           tip="Éclaircissement sous chaque trait : fort = traits moins superposés, image "
               "plus claire ; faible = les zones sombres sont repassées plusieurs fois.")
        sk("Largeur effacée", 25, 400, "sketch_erase_width", " %",
           tip="Largeur éclaircie sous un trait, en % de l'épaisseur du stylo.")
        pg.subtitle("Direction et hachures")
        sk("Départ min", -180, 180, "sketch_start_min", "°",
           tip="Directions permises pour le premier segment de chaque trait "
               "(de min à max ; −180° → 180° : toutes).")
        sk("Départ max", -180, 180, "sketch_start_max", "°",
           tip="Voir Départ min. Un intervalle étroit donne des hachures dans une direction.")
        sk("Virage max", 0, 360, "sketch_delta", "°",
           tip="Changement de direction maximal d'un segment au suivant (360° : libre). "
               "Petit = coups de crayon tendus.")
        sk("Hachures", 0, 100, "sketch_shading", " %",
           tip="Dans les tons plus clairs que ce seuil, les traits deviennent des hachures "
               "parallèles (direction de départ, virage limité). 0 % : jamais.")
        sk("Virage hachures", 0, 90, "sketch_shading_delta", "°",
           tip="Virage maximal des hachures : 0° = hachures bien droites.")
        sk("Tout droit", 0, 100, "sketch_direction", " %",
           tip="Préférence pour continuer dans la même direction : traits plus fluides.")
        sk("Contours", 0, 100, "sketch_edges", " %",
           tip="Attirance des contours nets de l'image (détection de Canny) : garde "
               "plus de détails.")

        r = row(pg)
        self.sketch_btn = button(r, "Sketch", self.on_sketch,
                                 "Calcule le Sketch (quelques secondes).")
        button(r, "Nouveau tirage", self.on_sketch_reroll,
               "Autre tirage aléatoire avec les mêmes réglages.", secondary=True)

        pg = vpage("stream")
        hint = QLabel("Des lignes qui suivent les contours et les dégradés de l'image, "
                      "serrées dans le sombre, écartées dans le clair, sans jamais se toucher.",
                      objectName="path")
        hint.setWordWrap(True)
        pg.add(hint)
        button(pg, "Surprise !", lambda: self.on_vect_surprise("streamlines"),
               "Tire au hasard des réglages pour ce style, puis calcule.", secondary=True)
        slider(pg, "Écart min", 2, 100, "stream_min", "", 10, mm,
               tip="Écart entre deux lignes dans les zones les plus sombres.")
        slider(pg, "Écart max", 5, 300, "stream_max", "", 10, mm,
               tip="Écart entre deux lignes dans les zones claires.")
        slider(pg, "Contraste", 2, 40, "stream_gamma", "", 10, lambda v: f"{v / 10:.1f}",
               tip="Courbe entre l'écart min et max : au-dessus de 1, les lignes restent "
                   "serrées plus longtemps dans les gris.")
        slider(pg, "Blanc", 50, 100, "stream_white", " %",
               tip="Au-delà de cette luminosité, aucune ligne (le blanc reste blanc).")
        slider(pg, "Lissage", 2, 100, "stream_smooth", "", 10, mm,
               tip="Lissage de la direction : faible = suit chaque détail ; fort = grands "
                   "mouvements souples.")
        slider(pg, "Contours", 0, 100, "stream_edges", " %",
               tip="Influence des contours et dégradés de l'image. 0 % : toutes les lignes "
                   "suivent la direction de repli.")
        slider(pg, "Direction", 0, 179, "stream_angle", "°",
               tip="Direction des lignes dans les aplats (0° : horizontales).")
        slider(pg, "Longueur min", 0, 50, "stream_min_length", "", 1, lambda v: f"{v} mm",
               tip="Les lignes plus courtes sont supprimées.")
        slider(pg, "Longueur max", 0, 500, "stream_max_length", "", 1,
               lambda v: "sans limite" if v == 0 else f"{v} mm",
               tip="Coupe les lignes trop longues (0 : sans limite).")
        self.stream_btn = button(pg, "Lignes de flux", self.on_streamlines,
                                 "Calcule les lignes de flux (quelques secondes).")
        pg = vpage("mix")
        self._build_mix(pg, button, row)
        vect.add(self.vect_stack)
        # curseurs des pages de vectorisation (pour le réglage hors des zones)
        self._vect_sliders = self._slider_log[self._vect_slider_start:]
        self._edit_rest = False
        self._zone_tool = None
        self._update_zone_ui()
        start = s_last if (s_last := self.session.last_vector) in dict(self.VECT_TYPES) \
            else "outline"
        self.vect_kind_box.setCurrentIndex(max(0, self.vect_kind_box.findData(start)))
        self.vect_kind_box.currentIndexChanged.connect(self._on_vect_kind)
        self._on_vect_kind(self.vect_kind_box.currentIndex())


        # ================================================== 4 · Création
        self._build_art_section(button, row)

        # ================================================== 5 · Assemblage
        from .pipeline import ART_MASKS, BOOLEANS
        asm = Section("Assemblage")
        asm.subtitle("Calques à assembler")
        self.merge_opts = dict(boolean_op="zone", cut_layer="art", clearance_mm=1.0, fill_mm=3.0,
                               include_subject=True)
        prev = self.session.merge_selection[1] if self.session.merge_selection else {}
        self.merge_opts.update({k: v for k, v in prev.items() if k in self.merge_opts})
        # ordre du dessus vers le dessous ; ancienne forme : calque découpé
        self.merge_order = list(prev.get("order") or (
            ["vector", "art"] if self.merge_opts["cut_layer"] == "art" else ["art", "vector"]))
        self.layer_status: dict[str, QLabel] = {}
        self.layer_checks: dict[str, QCheckBox] = {}
        for key, tip in (
                ("vector", "La dernière vectorisation calculée (onglet Vectorisation)."),
                ("art", "La création en cours (onglet Création)."),
                ("svg", "Le SVG de l'onglet Édition SVG (un ou plusieurs fichiers, avec leurs "
                        "hachures, ombres et bordure).")):
            r = row(asm)
            cb = QCheckBox(MERGE_LAYERS[key])
            cb.setChecked(key in self.merge_order)
            cb.setToolTip(tip)
            cb.setMinimumWidth(LABEL_W + 30)
            cb.toggled.connect(lambda on, key=key: self._toggle_merge_layer(key, on))
            r.addWidget(cb)
            val = QLabel(objectName="value")
            val.setToolTip(tip)
            val.setWordWrap(True)
            r.addWidget(val, 1)
            self.layer_status[key] = val
            self.layer_checks[key] = cb
        asm.subtitle("Sans superposition (opération booléenne)")
        self._merge_timer = QTimer(self, singleShot=True, interval=300)
        self._merge_timer.timeout.connect(self._merge_live)

        def combo(label, choices, key, tip):
            r = row(asm)
            lab = QLabel(label)
            lab.setFixedWidth(LABEL_W)
            lab.setProperty("rowLabel", True)
            r.addWidget(lab)
            box = QComboBox()
            for k, text in choices.items():
                box.addItem(text, k)
            box.setCurrentIndex(box.findData(self.merge_opts[key]))
            box.setAccessibleName(label)
            box.setToolTip(tip)
            lab.setToolTip(tip)
            box.currentIndexChanged.connect(
                lambda i, box=box, key=key: self._set_merge_opt(key, box.itemData(i)))
            r.addWidget(box, 1)
            return box

        def opt_slider(label, lo, hi, key, factor, tip):
            s = LabeledSlider(label, lo, hi, round(self.merge_opts[key] * factor),
                              lambda v, key=key: self._set_merge_opt(key, v / factor), "",
                              lambda v: f"{v / factor:.1f} mm", tip)
            asm.add(s)
            return s

        self.bool_box = combo(
            "Opération", BOOLEANS, "boolean_op",
            "Soustraire la zone : la surface occupée par un calque (traits + petits espaces "
            "entre eux) est retirée des calques placés dessous — aucun chevauchement.\n"
            "Soustraire les traits : les calques du dessous s'arrêtent juste avant chaque "
            "trait, et peuvent passer entre eux.\nAucune : les calques se superposent.")
        r = row(asm)
        lab = QLabel("Ordre")
        lab.setFixedWidth(LABEL_W)
        lab.setProperty("rowLabel", True)
        r.addWidget(lab)
        self.cut_box = QComboBox()
        self.cut_box.setAccessibleName("Ordre des calques")
        tip = ("Du dessus vers le dessous : le premier calque reste entier, chacun des "
               "suivants est découpé par tous ceux qui sont au-dessus de lui. Le SVG édité a "
               "la priorité : il est toujours au-dessus.")
        self.cut_box.setToolTip(tip)
        lab.setToolTip(tip)
        self.cut_box.currentIndexChanged.connect(self._on_merge_order)
        r.addWidget(self.cut_box, 1)
        self._fill_order_box()
        self.clear_slider = opt_slider("Marge", 0, 50, "clearance_mm", 10,
                                       "Écart minimal entre les deux encres (en plus de "
                                       "l'épaisseur du stylo).")
        self.fill_slider = opt_slider("Bouchage", 0, 200, "fill_mm", 10,
                                      "Zone : les espaces entre traits plus petits que "
                                      "cette valeur sont comptés dans la zone.")
        self.subject_check = QCheckBox("Toute la silhouette du sujet détouré")
        self.subject_check.setChecked(bool(self.merge_opts["include_subject"]))
        self.subject_check.setToolTip("Zone : avec un fond détouré, tout le sujet compte "
                                      "dans la vectorisation, même ses parties blanches "
                                      "(pour les calques placés sous la vectorisation).")
        self.subject_check.toggled.connect(lambda on: self._set_merge_opt("include_subject", on))
        asm.add(self.subject_check)
        op = self.merge_opts["boolean_op"]
        self.cut_box.setEnabled(op != "none" and len(self._merge_included()) >= 2)
        self.clear_slider.setEnabled(op != "none")
        self.fill_slider.setEnabled(op == "zone")
        self.subject_check.setEnabled(op == "zone")

        asm.subtitle("Création")
        fr = row(asm)
        lab = QLabel("Masque")
        lab.setFixedWidth(LABEL_W)
        lab.setProperty("rowLabel", True)
        fr.addWidget(lab)
        self.art_mask_box = QComboBox()
        for key, label in ART_MASKS.items():
            self.art_mask_box.addItem(label, key)
        self.art_mask_box.setAccessibleName("Masque de la création")
        self.art_mask_box.setToolTip(
            "Limite la création à une zone de la photo.\n« Autour du sujet détouré » : par "
            "exemple un champ de flux en fond, qui s'arrête au bord du sujet.\nLes masques "
            "« sujet » ont besoin d'un détourage (onglet Image).")
        if self.session.merge_selection:
            self.art_mask_box.setCurrentIndex(
                max(0, self.art_mask_box.findData(self.session.merge_selection[0])))
        fr.addWidget(self.art_mask_box, 1)
        self.art_mask_box.currentIndexChanged.connect(lambda _i: self._merge_timer.start())
        asm.subtitle("Stylos")
        hint = QLabel("Un stylo (une couleur) par élément. Le SVG de la fusion a un calque "
                      "par stylo, dans sa couleur ; le GCODE trace stylo 1, puis s'arrête "
                      "pour changer de stylo avant le 2, etc.", objectName="path")
        hint.setWordWrap(True)
        asm.add(hint)
        from .pipeline import PEN_ELEMENTS
        self.pen_boxes = {}
        for elem, text in PEN_ELEMENTS.items():
            self.pen_boxes[elem] = self._pen_combo(asm, row, elem, text.replace("SVG : ", ""),
                                                   text)
        r = row(asm)
        self.merge_btn = button(r, "Fusionner les calques", self.on_merge,
                                "Réunit les calques cochés. Enregistre <nom>_fusion.svg et, "
                                "pour chaque calque découpé, <nom>_…_apres_booleen.svg dans le "
                                "dossier de l'image.")
        self.merge_reset_btn = button(r, "Reset", self.on_merge_reset,
                                      "Efface l'assemblage : la fusion et les calques découpés "
                                      "sont oubliés, les calques, l'ordre, l'opération, le "
                                      "masque et les stylos reviennent par défaut. Les fichiers "
                                      "déjà enregistrés restent dans le dossier du projet.",
                                      secondary=True)
        self._build_hatch_section(button, row)
        self._build_gcode_section(button, row)
        self._build_stl_section(button, row)
        self.image_section, self.vect_section, self.asm_section = image, vect, asm
        self.sections = [files, image, vect, self.art_section, asm, self.hatch_section,
                         self.stl_section, self.gcode_section]
        # une section par onglet : le titre devient celui de l'onglet
        for k, sec in enumerate(self.sections):
            sec.header.hide()
            sec.set_expanded(True)
            sec.setVisible(k == 0)              # seule la page de l'onglet choisi est visible
            col.addWidget(sec)
        col.addStretch(1)
        self.tabs = QTabBar(objectName="tabBar")
        self.tabs.setDrawBase(False)
        self.tabs.setExpanding(False)
        self.tabs.setUsesScrollButtons(True)
        for i, sec in enumerate(self.sections, start=1):
            k = self.tabs.addTab(sec.title)
            self.tabs.setTabToolTip(k, f"{sec.title} (⌘{i})")
        self.tabs.currentChanged.connect(self._on_tab)

        right = QWidget(objectName="canvasFrame")
        rcol = QVBoxLayout(right)
        rcol.setContentsMargins(12, 12, 12, 12)
        self.feedback = QLabel("Ouvrez une image pour commencer (ou glissez-la dans la fenêtre).",
                               objectName="feedback")
        self.feedback.setWordWrap(True)
        self.feedback.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.canvas = Canvas(self.session.page_mm, self.session.pen_width)
        self.canvas.set_frame(p.draw_frame)
        self.canvas.clicked.connect(self._on_canvas_click)
        self.canvas.editStarted.connect(self._on_edit_start)
        self.canvas.editMoved.connect(self._on_edit_move)
        self.canvas.editFinished.connect(self._on_edit_end)
        self.canvas.editHover.connect(self._on_guide_hover)
        self.canvas.editDoubleClicked.connect(lambda x, y: self._guide_finish())
        self.canvas.editKey.connect(self._on_guide_key)
        self._update_paper_label()
        self._update_output_label()
        rcol.addWidget(self.feedback)
        bar = QHBoxLayout()
        bar.setContentsMargins(0, 0, 0, 0)
        bar.addStretch(1)
        lab = QLabel("Feuille")
        lab.setProperty("rowLabel", True)
        bar.addWidget(lab)
        self._orientation_buttons(bar, compact=True)
        rcol.addLayout(bar)
        rcol.addWidget(self.canvas, 1)

        scroll = QScrollArea(objectName="panelScroll")
        scroll.setWidget(panel)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(PANEL_MIN)
        scroll.setMaximumWidth(PANEL_MAX)
        scroll.viewport().installEventFilter(self)
        self.panel_scroll = scroll

        # séparation glissable entre les outils et l'aperçu
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setObjectName("mainSplitter")
        self.splitter.setHandleWidth(12)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(scroll)
        self.splitter.addWidget(right)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.handle(1).setToolTip("Glisser pour élargir ou réduire le panneau des "
                                           "outils (double-clic : largeur par défaut).")
        self.splitter.handle(1).installEventFilter(self)
        # les listes déroulantes ne doivent pas élargir le panneau : leur texte
        # est abrégé, la liste ouverte montre les choix en entier
        for box in panel.findChildren(QComboBox):
            box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            box.setMinimumContentsLength(8)
            box.view().setMinimumWidth(box.view().sizeHintForColumn(0) + 24)
        top = QVBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(0)
        top.addWidget(self.tabs)
        line = QFrame(objectName="tabLine")
        line.setFixedHeight(3)
        top.addWidget(line)
        top.addSpacing(12)
        top.addWidget(self.splitter, 1)
        outer.addLayout(top)
        self.setCentralWidget(root)
        self._restore_panel_width()

    # ------------------------------------------------------- onglet Création : description
    # Chaque générateur décrit ses contrôles :
    #   ("sub", titre) | ("slider", attr, libellé, min, max, facteur, format, aide)
    #   ("check", attr, libellé, aide) | ("combo", attr, libellé, [(texte, valeur)], aide)
    #   ("seed", attr, libellé, aide) | ("formulas",) | ("custom",)
    ART_SPECS = {
        "radial": [
            ("sub", "Formes"),
            ("combo", "shape_source", "Forme de base",
             [("Polygone", "polygon"), ("SVG personnalisé", "custom")],
             "Polygone régulier, ou un dessin SVG de votre choix."),
            ("custom",),
            ("slider", "quantity", "Quantité", 1, 300, 1, None, "Nombre de formes empilées."),
            ("slider", "sides", "Côtés", 2, 100, 1, None,
             "3 = triangles … une valeur élevée donne presque un cercle."),
            ("combo", "curve", "Courbe", [(v, k) for k, v in art.CURVES.items()],
             "Façon de relier les sommets."),
            ("slider", "roundness", "Arrondi", -200, 200, 100, "{:+.2f}",
             "Courbe cardinale : 1 = arrondi naturel, 0 = droit, négatif = boucles."),
            ("slider", "corner_radius", "Rayon coins", 0, 100, 100, "{:.0%}",
             "Squircle : part de chaque côté occupée par l'arrondi."),
            ("slider", "corner_smoothing", "Lissage coins", 0, 100, 100, "{:.0%}",
             "Squircle : 0 = arrondi en arc de cercle, 100 % = arrondi très progressif."),
            ("slider", "start_angle", "Angle départ", 0, 360, 1, "{:g}°", "Où commence chaque forme."),
            ("slider", "arc_extent", "Étendue", 1, 360, 1, "{:g}°",
             "360° : forme fermée. Moins : arc ouvert."),
            ("formulas",),
            ("sub", "Sommets"),
            ("slider", "min_radius", "Rayon min", 0, 400, 1, None,
             "Rayon de base (unités de page, 800 = largeur)."),
            ("slider", "max_radius", "Rayon max", 0, 400, 1, None,
             "Avec « Sommets aléatoires » : chaque sommet entre rayon min et max."),
            ("check", "randomize", "Sommets aléatoires", "Déforme les formes : effet organique."),
            ("check", "vary_each", "Déformation différente pour chaque forme",
             "Décoché : la même déformation pour toutes (formes emboîtées)."),
            ("seed", "seed", "Graine", "Même graine = même hasard = même dessin."),
            ("check", "clip", "Rogner au bord de la page",
             "Coupe les traits qui sortent de la page (recommandé pour le traceur)."),
        ],
        "spiro": [
            ("sub", "Engrenages"),
            ("slider", "ring", "Anneau (R)", 3, 200, 1, None, "Rayon de l'anneau fixe."),
            ("slider", "wheel", "Roue (r)", 1, 199, 1, None,
             "Rayon de la roue qui roule. R et r décident du nombre de boucles."),
            ("slider", "pen", "Stylo (d)", 0, 200, 1, None,
             "Distance du stylo au centre de la roue : petit = doux, grand = boucles."),
            ("check", "outside", "Roue à l'extérieur de l'anneau",
             "Épitrochoïde : la roue tourne autour de l'anneau."),
            ("sub", "Répétitions"),
            ("slider", "copies", "Répétitions", 1, 40, 1, None, "Nombre de courbes superposées."),
            ("slider", "copy_rotation", "Rotation", 0, 1800, 10, "{:g}°",
             "Rotation entre deux répétitions."),
            ("slider", "copy_pen_step", "Variation d", -20, 20, 1, "{:+g}",
             "Le stylo s'éloigne (+) ou se rapproche (−) à chaque répétition."),
            ("slider", "copy_shrink", "Réduction", 0, 30, 1, "{:g} %",
             "Chaque répétition est un peu plus petite."),
            ("slider", "size", "Taille", 30, 100, 100, "{:.0%}", "Part de la page occupée."),
        ],
        "lissajous": [
            ("sub", "Fréquences"),
            ("slider", "freq_x", "Fréquence X", 1, 20, 1, None, "Oscillations horizontales."),
            ("slider", "freq_y", "Fréquence Y", 1, 20, 1, None, "Oscillations verticales."),
            ("slider", "phase", "Déphasage", 0, 360, 1, "{:g}°", "Décalage entre X et Y."),
            ("slider", "damping", "Amortissement", 0, 100, 1000, "{:.3f}",
             "La courbe s'enroule vers le centre (augmentez Périodes)."),
            ("slider", "turns", "Périodes", 1, 100, 1, None, "Nombre de passages tracés."),
            ("sub", "Répétitions"),
            ("slider", "copies", "Répétitions", 1, 60, 1, None, "Courbes superposées."),
            ("slider", "copy_phase", "Pas de phase", 0, 900, 10, "{:g}°",
             "Déphasage ajouté à chaque répétition : effet de tissage."),
            ("slider", "copy_shrink", "Réduction", 0, 20, 1, "{:g} %",
             "Chaque répétition est un peu plus petite."),
            ("check", "fill_page", "Remplir la page", "Étire la figure à la proportion de la feuille."),
            ("slider", "size", "Taille", 30, 100, 100, "{:.0%}", "Part de la page occupée."),
        ],
        "harmono": [
            ("sub", "Pendules (fréquences)"),
            ("slider", "f1", "X — pendule 1", 500, 8000, 1000, "{:.3f}",
             "Un léger désaccord (ex. 2,005 au lieu de 2) fait tourner la figure."),
            ("slider", "f2", "X — pendule 2", 500, 8000, 1000, "{:.3f}", ""),
            ("slider", "f3", "Y — pendule 1", 500, 8000, 1000, "{:.3f}", ""),
            ("slider", "f4", "Y — pendule 2", 500, 8000, 1000, "{:.3f}", ""),
            ("sub", "Phases"),
            ("slider", "p1", "Phase 1", 0, 360, 1, "{:g}°", ""),
            ("slider", "p2", "Phase 2", 0, 360, 1, "{:g}°", ""),
            ("slider", "p3", "Phase 3", 0, 360, 1, "{:g}°", ""),
            ("slider", "p4", "Phase 4", 0, 360, 1, "{:g}°", ""),
            ("sub", "Balancement"),
            ("slider", "damping", "Amortissement", 0, 200, 10000, "{:.4f}",
             "Freinage des pendules : plus fort = spirale plus courte."),
            ("slider", "duration", "Durée", 20, 600, 1, None, "Temps de balancement tracé."),
            ("slider", "size", "Taille", 30, 100, 100, "{:.0%}", "Part de la page occupée."),
        ],
        "flow": [
            ("sub", "Champ"),
            ("slider", "noise_scale", "Échelle", 2, 100, 10, "{:.1f}",
             "Taille des tourbillons : petit = grandes courbes, grand = détails serrés."),
            ("slider", "octaves", "Détails", 1, 4, 1, None, "Couches de bruit superposées."),
            ("slider", "turbulence", "Turbulence", 10, 400, 100, "{:.2f}",
             "Amplifie les changements de direction."),
            ("slider", "angle", "Orientation", -180, 180, 1, "{:g}°", "Direction générale."),
            ("seed", "seed", "Graine", "Même graine = même champ."),
            ("sub", "Lignes"),
            ("slider", "lines", "Lignes", 1, 60, 0.01, "{:.0f}",
             "Nombre de lignes à essayer (×100)."),
            ("slider", "steps", "Longueur", 5, 500, 1, None, "Longueur maximale d'une ligne (pas)."),
            ("slider", "step", "Pas", 5, 50, 10, "{:.1f}", "Longueur d'un pas."),
            ("slider", "separation", "Écart min", 0, 150, 10, "{:.1f}",
             "Distance minimale entre deux lignes (0 = elles peuvent se croiser)."),
            ("slider", "min_steps", "Longueur min", 2, 100, 1, None, "Lignes plus courtes ignorées."),
            ("combo", "seeding", "Départs", [("Au hasard", "random"), ("En grille", "grid")],
             "Où partent les lignes."),
            ("check", "both_ways", "Tracer dans les deux sens",
             "Chaque ligne part de son point de départ dans les deux directions."),
            ("slider", "margin", "Marge", 0, 20, 100, "{:.0%}", "Bordure laissée vide."),
        ],
    }

    def _build_art_section(self, button, row):
        """Section 4 : SVG artistiques génératifs (sans image)."""
        from . import generators as G
        sec = Section("Création")
        self.art_section = sec
        self._art_history: list[tuple[str, object]] = []
        self._art_pos = -1
        self._art_loading = False
        self._art_timer = QTimer(self, singleShot=True, interval=150)
        self._art_timer.timeout.connect(self._art_live)
        self.art_widgets: dict[tuple[str, str], object] = {}
        self.art_formulas: dict[str, QLineEdit] = {}

        def labeled(target, text, widget, tip=""):
            r = row(target)
            lab = QLabel(text)
            lab.setFixedWidth(LABEL_W)
            lab.setProperty("rowLabel", True)
            r.addWidget(lab)
            r.addWidget(widget, 1)
            if tip:
                lab.setToolTip(tip)
                widget.setToolTip(tip)
            return widget

        self.art_kind_box = QComboBox()
        for key, g in G.GENERATORS.items():
            self.art_kind_box.addItem(g.label, key)
        self.art_kind_box.setAccessibleName("Générateur")
        labeled(sec, "Générateur", self.art_kind_box, "Famille de dessins génératifs.")
        self.art_preset = QComboBox()
        self.art_preset.currentIndexChanged.connect(self._on_art_preset)
        labeled(sec, "Modèle", self.art_preset, "Partir d'un exemple, puis tout modifier.")
        r = row(sec)
        self.art_prev = button(r, "◀", lambda: self._art_step(-1), "Dessin précédent", secondary=True)
        self.art_surprise = button(r, "Surprise !", self._on_art_surprise,
                                   "Un dessin au hasard avec ce générateur.", secondary=True)
        self.art_next = button(r, "▶", lambda: self._art_step(+1), "Dessin suivant", secondary=True)
        self.art_prev.setFixedWidth(36)
        self.art_next.setFixedWidth(36)

        self.art_stack = AutoStack()
        self.art_pages: dict[str, int] = {}
        for kind, spec in self.ART_SPECS.items():
            page = Page()
            for item in spec:
                self._build_art_item(page, kind, item, labeled, button, row)
            self.art_pages[kind] = self.art_stack.addWidget(page)
        self.art_stack._resize_to_current()
        sec.add(self.art_stack)

        r = row(sec)
        self.art_btn = button(r, "Générer", self.on_art, "Dessiner la création (sans image).")
        self.art_load_btn = button(r, "Réglages d'un SVG…", self.on_art_load,
                                   "Retrouver les réglages d'une création enregistrée.",
                                   secondary=True)
        start = max(0, self.art_kind_box.findData(self.session.art_kind))
        self.art_kind_box.setCurrentIndex(start)
        self.art_kind_box.currentIndexChanged.connect(self._on_art_kind)
        self._on_art_kind(start, regenerate=False)
        self._build_art_place(sec, button, row)

    # ---- placement de la création (taille, place, rotations X / Y / Z)
    def _build_art_place(self, sec, button, row):
        sec.subtitle("Placement")
        hint = QLabel("La création générée est sélectionnée (cadre orange) : choisissez un "
                      "outil puis glissez dans l'aperçu, ou tapez les valeurs. « Incliner » "
                      "la fait basculer en 3D (axes X et Y).", objectName="path")
        hint.setWordWrap(True)
        sec.add(hint)
        r = row(sec)
        self._art_tool = "select"
        self.art_tools = {}
        for mode, text, tip in (
                ("move", "Déplacer", "Glisser pour déplacer la création (⇧ : à l'horizontale "
                                     "ou à la verticale)."),
                ("scale", "Taille", "Glisser en s'éloignant / se rapprochant du centre."),
                ("rotate", "Rotation", "Glisser autour du centre : rotation dans le plan "
                                       "(axe Z ; ⇧ : pas de 15°)."),
                ("orbit", "Incliner", "Glisser : horizontalement, rotation autour de l'axe "
                                      "Y ; verticalement, autour de l'axe X (3D).")):
            b = QPushButton(text, objectName="secondary")
            b.setCheckable(True)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, m=mode: self._set_art_tool(
                m if self._art_tool != m else "select"))
            r.addWidget(b)
            self.art_tools[mode] = b

        def spin(lo, hi, suffix, step, tip, dec=0):
            sp = QDoubleSpinBox()
            sp.setRange(lo, hi)
            sp.setDecimals(dec)
            sp.setSingleStep(step)
            sp.setSuffix(suffix)
            sp.setKeyboardTracking(False)
            sp.setToolTip(tip)
            return sp

        def labeled(text, w):
            rr = row(sec)
            lab = QLabel(text)
            lab.setFixedWidth(LABEL_W)
            lab.setProperty("rowLabel", True)
            lab.setToolTip(w.toolTip())
            rr.addWidget(lab)
            rr.addWidget(w, 1)
        self.art_scale = spin(1, 1000, " %", 5, "Taille (100 % : ajustée à la feuille).")
        self.art_scale.valueChanged.connect(lambda v: self._art_set(scale=v / 100))
        labeled("Taille", self.art_scale)
        self.art_rot = {}
        for ax, text, tip in (("rx", "Rotation X", "Bascule vers l'avant / l'arrière (3D)."),
                              ("ry", "Rotation Y", "Pivote à gauche / à droite (3D)."),
                              ("rz", "Rotation Z", "Rotation dans le plan de la feuille.")):
            sp = spin(-180, 180, "°", 5, tip)
            sp.setWrapping(True)
            sp.valueChanged.connect(lambda v, ax=ax: self._art_set(**{ax: v}))
            labeled(text, sp)
            self.art_rot[ax] = sp
        self.art_persp = LabeledSlider("Perspective", 0, 100,
                                       round(self.session.art_place.perspective),
                                       lambda v: self._art_set(perspective=float(v)), "",
                                       lambda v: "aucune" if v == 0 else f"{v} %",
                                       "Avec une rotation X ou Y : 0 = vue lointaine (lignes "
                                       "parallèles), 100 = vue très proche (fuyantes marquées).")
        sec.add(self.art_persp)
        r = row(sec)
        self.art_center_btn = button(r, "Centrer", lambda: self._art_set(offset=(0.0, 0.0)),
                                     "Remet la création au centre.", secondary=True)
        self.art_place_reset_btn = button(r, "Réinitialiser", lambda: self._art_set(reset=True),
                                          "Taille 100 %, sans rotation, centrée.",
                                          secondary=True)
        sec.subtitle("Stylo")
        self._pen_combo(sec, row, "art", "Stylo", "la création")
        self.art_place_widgets = [*self.art_tools.values(), self.art_scale,
                                  *self.art_rot.values(), self.art_persp, self.art_center_btn,
                                  self.art_place_reset_btn]

    def _set_art_tool(self, mode):
        self._art_tool = mode
        for m, b in self.art_tools.items():
            b.setChecked(m == mode)
        if mode != "select" and self._shown != "art" and "art" in self.session.results:
            self._show_result("Création", self.session.results["art"])
        self._sync_edit_mode()

    def _art_update_fields(self):
        s = self.session
        ok = "art" in s.results and not self._busy_now
        for w in self.art_place_widgets:
            w.setEnabled(ok)
        pl = s.art_place
        for w, v in ((self.art_scale, pl.scale * 100), (self.art_rot["rx"], pl.rx),
                     (self.art_rot["ry"], pl.ry), (self.art_rot["rz"], pl.rz)):
            v = ((v + 180) % 360) - 180 if w is not self.art_scale else v
            if not w.hasFocus() and abs(w.value() - v) > 1e-6:
                w.blockSignals(True)
                w.setValue(v)
                w.blockSignals(False)
        if self.art_persp.slider.value() != round(pl.perspective):
            self.art_persp.set_value_silently(round(pl.perspective))

    def _art_set(self, **kw):
        s = self.session
        if "art" not in s.results or self._busy_now:
            if "reset" not in kw:
                s.art_place = replace(s.art_place, **kw)
            return
        self._run("Placement de la création", lambda: s.set_art_place(**kw),
                  lambda r: self._show_result("Création", r), need_image=False, quiet=True)

    def _art_box(self):
        r = self.session.results.get("art")
        if r is None or not r.drawing_mm:
            return None
        pts = np.vstack([p for p in r.drawing_mm if len(p)])
        (x0, y0), (x1, y1) = pts.min(axis=0), pts.max(axis=0)
        return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]

    def _art_edit_start(self, x, y):
        s = self.session
        if s._art_raw is None:
            try:
                s.make_art()
            except Exception as exc:  # noqa: BLE001
                self.say(str(exc))
                return
        lay = s.art_layout()
        w, h = s._art_raw[1]
        c = np.array([lay.left_mm + w * lay.scale / 2, lay.top_mm + h * lay.scale / 2]) \
            + np.asarray(s.art_place.offset)
        self._edit = dict(ctx="art", mode=self.canvas.edit_mode, start=(x, y), pos=(x, y),
                          c=c, v0=np.array([x, y]) - c, place0=s.art_place)

    def _art_edit_place(self):
        e = self._edit
        p0 = e["place0"]
        p = np.array(e["pos"])
        d = p - np.array(e["start"])
        mode = e["mode"]
        if mode == "move":
            if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier:
                d[np.argmin(np.abs(d))] = 0.0
            return replace(p0, offset=(p0.offset[0] + d[0], p0.offset[1] + d[1]))
        if mode == "orbit":
            return replace(p0, ry=self._signed_angle(p0.ry + d[0] * 0.6),
                           rx=self._signed_angle(p0.rx - d[1] * 0.6))
        v = p - e["c"]
        n0 = float(np.hypot(*e["v0"]))
        if mode == "scale":
            f = max(float(np.hypot(*v)) / n0, 0.02) if n0 > 1e-6 else 1.0
            return replace(p0, scale=max(p0.scale * f, 0.01))
        a0 = math.degrees(math.atan2(e["v0"][1], e["v0"][0]))
        a = math.degrees(math.atan2(v[1], v[0]))
        rz = p0.rz + a - a0
        if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier:
            rz = round(rz / 15) * 15
        return replace(p0, rz=self._signed_angle(rz))

    def _art_edit_preview(self):
        s = self.session
        pl = self._art_edit_place()
        lay = s.art_layout()
        d = lay.to_mm(s.art_placed(pl))
        self.canvas.show_drawing(d)
        pts = np.vstack([q for q in d if len(q)])
        (x0, y0), (x1, y1) = pts.min(axis=0), pts.max(axis=0)
        label = {"move": f"{pl.offset[0]:+.1f} / {pl.offset[1]:+.1f} mm",
                 "scale": f"{pl.scale * 100:.0f} %", "rotate": f"Z {pl.rz:.0f}°",
                 "orbit": f"X {pl.rx:.0f}° · Y {pl.ry:.0f}°"}[self._edit["mode"]]
        self.canvas.set_edit_box([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], label)

    def _art_edit_end(self):
        pl = self._art_edit_place()
        self._edit = None
        self.session.art_place = pl
        self._art_set()

    def _build_art_item(self, page, kind, item, labeled, button, row):
        def params():
            return self.session.art if kind == "radial" else self.session.gen[kind]

        def changed():
            if not self._art_loading:
                self._art_timer.start()
                self._update_art_enabled()

        t = item[0]
        if t == "sub":
            page.subtitle(item[1])
        elif t == "slider":
            _, attr, label, lo, hi, factor, fmt, tip = item
            fmt_fn = (lambda v, f=fmt, k=factor: f.format(v / k)) if fmt else \
                (lambda v, k=factor: f"{v / k:g}")

            def setter(v, attr=attr, factor=factor):
                val = v / factor
                if factor <= 1:
                    val = int(round(val))
                setattr(params(), attr, val)
                changed()
            s = LabeledSlider(label, lo, hi, round(getattr(params(), attr) * factor),
                              setter, "", fmt_fn, tip)
            s._factor = factor
            page.add(s)
            self.art_widgets[(kind, attr)] = s
        elif t == "check":
            _, attr, label, tip = item
            cb = QCheckBox(label)
            cb.setChecked(bool(getattr(params(), attr)))
            cb.setToolTip(tip)
            cb.toggled.connect(lambda on, attr=attr: (setattr(params(), attr, on), changed()))
            page.add(cb)
            self.art_widgets[(kind, attr)] = cb
        elif t == "combo":
            _, attr, label, choices, tip = item
            box = QComboBox()
            for text, val in choices:
                box.addItem(text, val)
            box.setAccessibleName(label)
            box.currentIndexChanged.connect(
                lambda i, box=box, attr=attr: (setattr(params(), attr, box.itemData(i)), changed()))
            labeled(page, label, box, tip)
            self.art_widgets[(kind, attr)] = box
        elif t == "seed":
            _, attr, label, tip = item
            sp = QSpinBox()
            sp.setRange(0, 99999)
            sp.setValue(int(getattr(params(), attr)))
            sp.valueChanged.connect(lambda v, attr=attr: (setattr(params(), attr, v), changed()))
            labeled(page, label, sp, tip)
            self.art_widgets[(kind, attr)] = sp
        elif t == "formulas":
            page.subtitle("Formules (pour chaque forme n° i)")
            help_lab = QLabel("i = 0…n−1 · n = quantité · t = i/(n−1) · w × h = page · "
                              "sin cos sqrt log pow abs random noise… · ^ = puissance · "
                              "7i = 7×i", objectName="path")
            help_lab.setWordWrap(True)
            page.add(help_lab)
            for attr, label, tip in (
                    ("scale", "Échelle", "Taille de la forme n° i (ajoutée au rayon min)."),
                    ("rotation", "Rotation (°)", "Rotation de la forme n° i, en degrés."),
                    ("x", "Position X", "Centre de la forme n° i (w/2 = milieu de la page)."),
                    ("y", "Position Y", "Centre de la forme n° i (h/2 = milieu de la page).")):
                ed = QLineEdit(getattr(self.session.art, attr))
                ed.setAccessibleName(label)
                ed.textChanged.connect(lambda txt, attr=attr: self._on_art_formula(attr, txt))
                labeled(page, label, ed, tip)
                self.art_formulas[attr] = ed
        elif t == "custom":
            r = row(page)
            self.art_custom_btn = button(r, "Charger un SVG…", self.on_art_custom,
                                         "Le dessin choisi remplace le polygone : il est "
                                         "agrandi, tourné et déplacé par les formules.",
                                         secondary=True)
            self.art_custom_label = QLabel(objectName="path")
            self.art_custom_label.setWordWrap(True)
            page.add(self.art_custom_label)

    def _update_art_enabled(self):
        """Grise les réglages sans effet (ex. coins du squircle avec une autre courbe)."""
        a = self.session.art
        custom = a.shape_source == "custom"
        w = self.art_widgets
        for attr in ("sides", "curve", "start_angle", "arc_extent", "randomize", "vary_each",
                     "max_radius"):
            w[("radial", attr)].setEnabled(not custom)
        w[("radial", "roundness")].setEnabled(not custom and a.curve == "cardinal")
        for attr in ("corner_radius", "corner_smoothing"):
            w[("radial", attr)].setEnabled(not custom and a.curve == "squircle")
        w[("radial", "vary_each")].setEnabled(not custom and a.randomize)
        self.art_custom_btn.setVisible(custom)
        self.art_custom_label.setVisible(custom)
        self.art_custom_label.setText(
            f"Forme : {a.custom_name} ({len(art.custom_shape(a.custom_path))} tracé(s))"
            if a.custom_path else "Aucune forme chargée.")

    # ------------------------------------------------------- onglet Édition SVG
    # ------------------------------------------------------- cadrage de l'image
    def _build_framing(self, sec, button, row):
        sec.subtitle("Cadrage")
        r = row(sec)
        self.img_tools = {}
        for mode, text, tip in (
                ("move", "Déplacer", "Glisser l'image pour la déplacer sur la feuille."),
                ("scale", "Taille", "Glisser en s'éloignant / se rapprochant du centre pour "
                                    "agrandir / réduire l'image sur la feuille."),
                ("rotate", "Rotation", "Glisser autour de l'image pour la faire tourner "
                                       "(⇧ : pas de 15°)."),
                ("crop", "Recadrer", "Tracer le rectangle à garder.")):
            b = QPushButton(text, objectName="secondary")
            b.setCheckable(True)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, m=mode: self._set_img_tool(m))
            r.addWidget(b)
            self.img_tools[mode] = b
        self._img_tool = None

        def spin(lo, hi, suffix, decimals, step, tip):
            sp = QDoubleSpinBox()
            sp.setRange(lo, hi)
            sp.setDecimals(decimals)
            sp.setSingleStep(step)
            sp.setSuffix(suffix)
            sp.setKeyboardTracking(False)
            sp.setToolTip(tip)
            return sp

        def labeled(text, w, tip):
            rr = row(sec)
            lab = QLabel(text)
            lab.setFixedWidth(LABEL_W)
            lab.setProperty("rowLabel", True)
            lab.setToolTip(tip)
            rr.addWidget(lab)
            rr.addWidget(w, 1)
            return rr

        self.img_zoom = spin(5, 2000, " %", 0, 5, "Taille de l'image sur la feuille : 100 % = "
                                                  "ajustée à la feuille (marges comprises).")
        self.img_zoom.valueChanged.connect(lambda v: self._img_frame(zoom=v / 100))
        labeled("Taille", self.img_zoom, self.img_zoom.toolTip())
        self.img_rot = spin(-360, 360, "°", 1, 1, "Rotation de l'image, sens horaire.")
        self.img_rot.setWrapping(True)
        self.img_rot.valueChanged.connect(lambda v: self._img_frame(rotation=v))
        rr = labeled("Rotation", self.img_rot, self.img_rot.toolTip())
        self.img_rot_btns = []
        for text, d in (("↺ 90°", -90), ("↻ 90°", 90)):
            b = QPushButton(text, objectName="secondary")
            b.clicked.connect(lambda _=False, d=d: self._img_frame(
                rotation=self.session.image_rotation + d))
            rr.addWidget(b)
            self.img_rot_btns.append(b)
        r = row(sec)
        self.img_center_btn = button(r, "Centrer", lambda: self._img_frame(offset=(0.0, 0.0)),
                                     "Remet l'image au centre de la feuille.", secondary=True)
        self.img_uncrop_btn = button(r, "Sans recadrage", lambda: self._img_frame(crop=None),
                                     "Retrouve l'image entière.", secondary=True)
        self.img_reset_btn = button(r, "Tout annuler", self.on_img_reset,
                                    "Image entière, sans rotation, ajustée et centrée sur la "
                                    "feuille.", secondary=True)
        hint = QLabel("La rotation et le recadrage changent l'image : le filtre, le détourage "
                      "et les vectorisations sont à refaire. La taille et la position ne "
                      "font que replacer les tracés.", objectName="path")
        hint.setWordWrap(True)
        sec.add(hint)
        self.img_frame_widgets = [*self.img_tools.values(), self.img_zoom, self.img_rot,
                                  *self.img_rot_btns, self.img_center_btn, self.img_uncrop_btn,
                                  self.img_reset_btn]

    def _set_img_tool(self, mode: str | None):
        self._img_tool = None if mode == self._img_tool else mode   # 2e clic : désactivé
        for m, b in self.img_tools.items():
            b.setChecked(m == self._img_tool)
        if self._img_tool and self._shown not in ("image", "filtered") and \
                self.session.image is not None:
            self._show_current_image()
        self._sync_edit_mode()
        if self._img_tool:
            self.say({"move": "Glissez l'image pour la déplacer.",
                      "scale": "Glissez pour agrandir ou réduire l'image.",
                      "rotate": "Glissez autour de l'image pour la tourner (⇧ : pas de 15°).",
                      "crop": "Tracez le rectangle de l'image à garder."}[self._img_tool])

    def _show_current_image(self):
        s = self.session
        if s.filtered is not None and self._shown == "filtered":
            self._show_image(s.filtered, "filtered")
        else:
            self._show_image(s.adjusted_image(), "image")

    def _img_update_fields(self):
        s = self.session
        has = s.image is not None
        free = not self._busy_now
        for w in self.img_frame_widgets:
            w.setEnabled(has and free)
        if not has:
            return
        for sp, v in ((self.img_zoom, s.image_zoom * 100),
                      (self.img_rot, self._signed_angle(s.image_rotation))):
            if not sp.hasFocus():
                sp.blockSignals(True)
                sp.setValue(v)
                sp.blockSignals(False)
        self.img_uncrop_btn.setEnabled(has and free and s.image_crop is not None)

    def _img_frame(self, **kw):
        """Applique un cadrage (en arrière-plan) puis réaffiche."""
        s = self.session
        if s.image is None or self._busy_now:
            return
        pixels = ("rotation" in kw and kw["rotation"] % 360 != s.image_rotation % 360) or \
            ("crop" in kw and kw["crop"] != s.image_crop)
        had = [k for k in VECTOR_KINDS if k in s.results]
        shown = self._shown

        def done(res):
            if pixels:
                self._show_image(s.adjusted_image(), "image")
                if had:
                    self.say("Image recadrée / tournée : refaites le filtre, le détourage et "
                             "la vectorisation.")
            elif shown in s.results:
                self._show_result("Cadrage", s.results[shown])
            else:
                self._show_current_image()
            self._sync_edit_mode()
        if "rect" in kw:
            work = lambda: s.crop_image_mm(kw["rect"])  # noqa: E731
        else:
            work = lambda: s.frame_image(**kw)  # noqa: E731
        self._run("Cadrage de l'image", work, done, need_image=False)

    def on_img_reset(self):
        self._img_frame(rotation=0.0, crop=None, zoom=1.0, offset=(0.0, 0.0))

    # ---- glissés de souris sur l'image
    def _img_edit_start(self, x, y):
        s = self.session
        rect = s.layout().image_rect_mm
        c = np.array([rect[0] + rect[2] / 2, rect[1] + rect[3] / 2])
        self._edit = dict(ctx="image", mode=self.canvas.edit_mode, start=(x, y), pos=(x, y),
                          rect=rect, c=c, v0=np.array([x, y]) - c, rot0=s.image_rotation,
                          zoom0=s.image_zoom, off0=tuple(s.image_offset),
                          img=self.canvas_image())

    def canvas_image(self):
        s = self.session
        return s.filtered if (self._shown == "filtered" and s.filtered is not None) \
            else s.adjusted_image()

    def _img_edit_values(self):
        e = self._edit
        p = np.array(e["pos"])
        if e["mode"] == "move":
            d = p - np.array(e["start"])
            if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier:
                d[np.argmin(np.abs(d))] = 0.0
            return dict(offset=(e["off0"][0] + d[0], e["off0"][1] + d[1]), d=d)
        if e["mode"] == "scale":
            n0 = float(np.hypot(*e["v0"]))
            f = max(float(np.hypot(*(p - e["c"]))) / n0, 0.02) if n0 > 1e-6 else 1.0
            return dict(zoom=e["zoom0"] * f, f=f)
        if e["mode"] == "rotate":
            v, v0 = p - e["c"], e["v0"]
            d = math.degrees(math.atan2(v[1], v[0]) - math.atan2(v0[1], v0[0]))
            rot = e["rot0"] + d
            if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier:
                rot = round(rot / 15.0) * 15.0
            return dict(rotation=rot % 360.0)
        (x0, y0), (x1, y1) = e["start"], e["pos"]
        return dict(rect=(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)))

    def _img_edit_preview(self):
        e = self._edit
        val = self._img_edit_values()
        lx, ly, lw, lh = e["rect"]
        if "d" in val:
            rect = (lx + val["d"][0], ly + val["d"][1], lw, lh)
            self.canvas.show_image(e["img"], rect)
            label = f"X {val['offset'][0]:+.1f}  Y {val['offset'][1]:+.1f} mm"
        elif "f" in val:
            f = val["f"]
            rect = (e["c"][0] - lw * f / 2, e["c"][1] - lh * f / 2, lw * f, lh * f)
            self.canvas.show_image(e["img"], rect)
            label = f"{val['zoom'] * 100:.0f} %"
        elif "rotation" in val:
            img, rect = self.session.framing_preview(val["rotation"])
            self.canvas.show_image(img, rect)
            label = f"{self._signed_angle(val['rotation']):.1f}°"
        else:
            x0, y0, x1, y1 = val["rect"]
            self.canvas.set_edit_box([(x0, y0), (x1, y0), (x1, y1), (x0, y1)],
                                     f"{x1 - x0:.0f} × {y1 - y0:.0f} mm")
            return
        rx, ry, rw, rh = rect
        self.canvas.set_edit_box([(rx, ry), (rx + rw, ry), (rx + rw, ry + rh), (rx, ry + rh)],
                                 label)

    def _img_edit_end(self):
        val = self._img_edit_values()
        e = self._edit
        self._edit = None
        if "d" in val:
            if np.hypot(*val["d"]) < 0.2:
                return self._sync_edit_mode()
            self._img_frame(offset=val["offset"])
        elif "f" in val:
            self._img_frame(zoom=val["zoom"])
        elif "rotation" in val:
            if abs(self._signed_angle(val["rotation"] - e["rot0"])) < 0.05:
                self._show_current_image()
                return self._sync_edit_mode()
            self._img_frame(rotation=val["rotation"])
        else:
            x0, y0, x1, y1 = val["rect"]
            if x1 - x0 < 2 or y1 - y0 < 2:
                self.say("Rectangle trop petit : tracez la zone à garder.")
                return self._sync_edit_mode()
            self._img_frame(rect=val["rect"])

    # ------------------------------------------------------- onglet 3D
    def _build_stl_section(self, button, row):
        from . import stl3d
        sec = Section("3D")
        self.stl_section = sec
        s = self.session
        self._stl_box = None
        self._stl_tool = "orbit"
        sec.subtitle("Fichier")
        self.stl_open_btn = button(sec, "Ouvrir un STL…", self.on_stl_open,
                                   "Un objet 3D (fichier .stl), copié dans le dossier du "
                                   "projet. Vous pouvez aussi le glisser dans la fenêtre.")
        self.stl_svg_btn = button(sec, "Importer un SVG à extruder…", self.on_stl_svg_open,
                                  "Un dessin SVG transformé en objet 3D : ses formes fermées "
                                  "deviennent des volumes (les trous restent des trous), ses "
                                  "tracés ouverts des parois. Il se manipule ensuite comme un "
                                  "STL.", secondary=True)
        self.stl_info = QLabel("Aucun objet.", objectName="path")
        self.stl_info.setWordWrap(True)
        sec.add(self.stl_info)

        self.ext_title = sec.subtitle("Extrusion du SVG")
        self.ext_depth = QDoubleSpinBox()
        self.ext_depth.setRange(0.1, 2000)
        self.ext_depth.setDecimals(1)
        self.ext_depth.setSingleStep(1)
        self.ext_depth.setSuffix(" mm")
        self.ext_depth.setKeyboardTracking(False)
        self.ext_depth.setValue(s.stl_extrude.depth_mm)
        self.ext_depth.setToolTip("Épaisseur de l'extrusion, à l'échelle du SVG (en mm).")
        self.ext_depth.valueChanged.connect(lambda v: self._ext_set(depth_mm=v))
        self.ext_bevel = QDoubleSpinBox()
        self.ext_bevel.setRange(0, 500)
        self.ext_bevel.setDecimals(1)
        self.ext_bevel.setSingleStep(0.5)
        self.ext_bevel.setSuffix(" mm")
        self.ext_bevel.setKeyboardTracking(False)
        self.ext_bevel.setValue(s.stl_extrude.bevel_mm)
        self.ext_bevel.setToolTip("Chanfrein du bord supérieur : le dessus est rétréci de "
                                  "cette distance et relié au bas par une pente. 0 : bords "
                                  "droits. Ignoré là où la forme est trop fine.")
        self.ext_bevel.valueChanged.connect(lambda v: self._ext_set(bevel_mm=v))
        self.ext_labels = []
        for text, w in (("Épaisseur", self.ext_depth), ("Chanfrein", self.ext_bevel)):
            rr = row(sec)
            lab = QLabel(text)
            lab.setFixedWidth(LABEL_W)
            lab.setProperty("rowLabel", True)
            lab.setToolTip(w.toolTip())
            rr.addWidget(lab)
            rr.addWidget(w, 1)
            self.ext_labels.append(rr.parentWidget())
        self.ext_solid = QCheckBox("Formes fermées pleines")
        self.ext_solid.setChecked(s.stl_extrude.solid)
        self.ext_solid.setToolTip("Décoché : seules les parois sont extrudées (comme des "
                                  "rubans), sans dessus ni dessous.")
        self.ext_solid.toggled.connect(lambda v: self._ext_set(solid=bool(v)))
        sec.add(self.ext_solid)
        self.ext_stl_btn = QPushButton("Exporter en STL…", objectName="secondary")
        self.ext_stl_btn.setToolTip("Enregistre l'objet extrudé en fichier STL (en mm), pour "
                                    "l'imprimer en 3D ou l'ouvrir dans un autre logiciel.")
        self.ext_stl_btn.clicked.connect(self.on_ext_export_stl)
        sec.add(self.ext_stl_btn)
        self.ext_widgets = [self.ext_depth, self.ext_bevel, self.ext_solid, self.ext_stl_btn]
        self.ext_labels += [self.ext_solid, self.ext_stl_btn]

        sec.subtitle("Outil de la souris")
        r = row(sec)
        self.stl_tools = {}
        for mode, text, tip in (
                ("orbit", "Orienter", "Glisser pour faire tourner l'objet (horizontalement : "
                                      "autour de la verticale ; verticalement : il bascule)."),
                ("move", "Déplacer", "Glisser pour déplacer le dessin sur la feuille."),
                ("scale", "Taille", "Glisser en s'éloignant / se rapprochant du centre pour "
                                    "agrandir / réduire.")):
            b = QPushButton(text, objectName="secondary")
            b.setCheckable(True)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, m=mode: self._set_stl_tool(m))
            r.addWidget(b)
            self.stl_tools[mode] = b
        self.stl_tools["orbit"].setChecked(True)
        hint = QLabel("Pendant le glissé, toutes les arêtes sont montrées ; au relâchement, "
                      "les lignes cachées sont retirées.", objectName="path")
        hint.setWordWrap(True)
        sec.add(hint)

        sec.subtitle("Orientation")
        r = row(sec)
        self.stl_view_btns = []
        for name in stl3d.VIEWS:
            b = QPushButton(name, objectName="secondary")
            b.setToolTip({"Face": "Vue de face (l'axe Z du STL vers le haut).",
                          "Dessus": "Vue de dessus.", "Droite": "Vue de droite.",
                          "Iso": "Vue de trois quarts, de haut."}[name])
            b.clicked.connect(lambda _=False, n=name: self._stl_set(view=n))
            r.addWidget(b)
            self.stl_view_btns.append(b)

        def spin(lo, hi, suffix, decimals, step, tip):
            sp = QDoubleSpinBox()
            sp.setRange(lo, hi)
            sp.setDecimals(decimals)
            sp.setSingleStep(step)
            sp.setSuffix(suffix)
            sp.setKeyboardTracking(False)
            sp.setToolTip(tip)
            return sp

        def labeled(text, w, tip):
            rr = row(sec)
            lab = QLabel(text)
            lab.setFixedWidth(LABEL_W)
            lab.setProperty("rowLabel", True)
            lab.setToolTip(tip)
            rr.addWidget(lab)
            rr.addWidget(w, 1)
            return rr
        self.stl_rot = {}
        for ax, tip in (("rz", "Rotation autour de l'axe vertical de l'objet (Z du STL)."),
                        ("ry", "Rotation autour de l'axe Y."),
                        ("rx", "Bascule vers l'avant / l'arrière (-90° : vue de face).")):
            sp = spin(-180, 180, "°", 1, 5, tip)
            sp.setWrapping(True)
            sp.valueChanged.connect(lambda v, ax=ax: self._stl_set(**{ax: v}))
            labeled({"rx": "Rotation X", "ry": "Rotation Y", "rz": "Rotation Z"}[ax], sp, tip)
            self.stl_rot[ax] = sp

        sec.subtitle("Taille et place")
        self.stl_width = spin(1, 5000, " mm", 1, 5, "Largeur du dessin sur la feuille.")
        self.stl_width.valueChanged.connect(lambda v: self._stl_set(width_mm=v))
        labeled("Largeur", self.stl_width, self.stl_width.toolTip())
        r = row(sec)
        self.stl_fit_btn = button(r, "Ajuster", lambda: self._stl_set(width_mm=None,
                                                                     offset=(0.0, 0.0)),
                                  "Remplit la feuille (marges comprises), centré.",
                                  secondary=True)
        self.stl_center_btn = button(r, "Centrer", lambda: self._stl_set(offset=(0.0, 0.0)),
                                     "Remet le dessin au centre de la feuille.", secondary=True)

        sec.subtitle("Lignes")

        def set_crease(v):
            if s.stl_path is not None:
                self._stl_set(crease=float(v))
            else:
                s.stl_view.crease = float(v)
        self.stl_crease = LabeledSlider(
            "Arêtes vives", 0, 90, round(s.stl_view.crease), set_crease, "",
            lambda v: "toutes" if v == 0 else f"> {v}°",
            "Les arêtes entre deux facettes qui font un angle plus grand que ceci sont "
            "dessinées (en plus du contour apparent). 0 : toutes les arêtes des facettes "
            "visibles (fil de fer sans lignes cachées).")
        sec.add(self.stl_crease)

        sec.subtitle("Remplissage des faces")
        f = s.stl_fill
        self.stl_fill_check = QCheckBox("Remplir les faces visibles")
        self.stl_fill_check.setChecked(f.enabled)
        self.stl_fill_check.setToolTip("Traits orientés dans les faces visibles de l'objet, "
                                       "à espacement aléatoire (rendu « code-barre »).")
        self.stl_fill_check.toggled.connect(lambda on: self._stl_fill_set(enabled=bool(on)))
        sec.add(self.stl_fill_check)
        r = row(sec)
        lab = QLabel("Faces")
        lab.setFixedWidth(LABEL_W)
        lab.setProperty("rowLabel", True)
        r.addWidget(lab)
        self.stl_fill_faces = QComboBox()
        for k, text in stl3d.STL_FILL_FACES.items():
            self.stl_fill_faces.addItem(text, k)
        self.stl_fill_faces.setCurrentIndex(max(0, self.stl_fill_faces.findData(f.faces)))
        self.stl_fill_faces.setToolTip("Dessus : les faces tournées vers le haut de l'objet "
                                       "(le dessus d'une extrusion). Côtés : toutes les autres. "
                                       "Toutes : chaque face visible.")
        self.stl_fill_faces.currentIndexChanged.connect(
            lambda i: self._stl_fill_set(faces=self.stl_fill_faces.itemData(i)))
        r.addWidget(self.stl_fill_faces, 1)
        self.stl_fill_angle = LabeledSlider("Angle", 0, 180, round(f.angle),
                                            lambda v: self._stl_fill_set(angle=float(v)), "°",
                                            tip="Orientation des traits sur la feuille "
                                                "(0° : horizontaux, 90° : verticaux).")
        self.stl_fill_spacing = LabeledSlider(
            "Densité", 3, 100, round(f.spacing * 10),
            lambda v: self._stl_fill_set(spacing=v / 10), "", lambda v: f"{v / 10:.1f} mm",
            "Écart moyen entre deux traits : plus petit = plus dense.")
        self.stl_fill_random = LabeledSlider(
            "Aléa", 0, 100, round(f.randomness), lambda v: self._stl_fill_set(randomness=float(v)),
            " %", tip="0 % : écart régulier. Plus haut : des traits se serrent, d'autres "
                      "s'écartent, comme un code-barre.")
        for w in (self.stl_fill_angle, self.stl_fill_spacing, self.stl_fill_random):
            sec.add(w)
        self.stl_fill_seed_btn = button(sec, "Nouveau tirage",
                                        lambda: self._stl_fill_set(seed=s.stl_fill.seed + 1),
                                        "Autre répartition aléatoire des traits.",
                                        secondary=True)
        sec.subtitle("Ombre")
        sh = s.stl_shadow
        self.stl_shadow_check = QCheckBox("Ombre portée")
        self.stl_shadow_check.setChecked(sh.enabled)
        self.stl_shadow_check.setToolTip("La silhouette de l'objet, décalée sur la feuille, "
                                         "dessinée derrière lui (comme l'ombre de l'Édition "
                                         "SVG). Elle n'est pas dans le fichier STL exporté.")
        self.stl_shadow_check.toggled.connect(lambda on: self._stl_shadow_set(enabled=bool(on)))
        sec.add(self.stl_shadow_check)
        self.stl_shadow_dist = LabeledSlider(
            "Distance", 1, 400, round(sh.distance * 10),
            lambda v: self._stl_shadow_set(distance=v / 10), "", lambda v: f"{v / 10:.1f} mm",
            "Décalage de l'ombre.")
        self.stl_shadow_angle = LabeledSlider(
            "Direction", 0, 359, round(sh.angle) % 360,
            lambda v: self._stl_shadow_set(angle=float(v)), "°",
            tip="0° : vers la droite, 90° : vers le bas, 180° : vers la gauche, 270° : vers "
                "le haut.")
        self.stl_shadow_hatch = QCheckBox("Hachurer l'ombre")
        self.stl_shadow_hatch.setChecked(sh.hatch)
        self.stl_shadow_hatch.toggled.connect(lambda on: self._stl_shadow_set(hatch=bool(on)))
        self.stl_shadow_hspacing = LabeledSlider(
            "Écart", 3, 100, round(sh.hatch_spacing * 10),
            lambda v: self._stl_shadow_set(hatch_spacing=v / 10), "",
            lambda v: f"{v / 10:.1f} mm", "Écart entre les hachures de l'ombre.")
        self.stl_shadow_hangle = LabeledSlider(
            "Angle", 0, 180, round(sh.hatch_angle),
            lambda v: self._stl_shadow_set(hatch_angle=float(v)), "°",
            tip="Angle des hachures de l'ombre (0° : horizontales).")
        for w in (self.stl_shadow_dist, self.stl_shadow_angle, self.stl_shadow_hatch,
                  self.stl_shadow_hspacing, self.stl_shadow_hangle):
            sec.add(w)
        self.stl_shadow_widgets = [self.stl_shadow_dist, self.stl_shadow_angle,
                                   self.stl_shadow_hatch]
        self.stl_shadow_hwidgets = [self.stl_shadow_hspacing, self.stl_shadow_hangle]

        sec.subtitle("Stylos")
        self._pen_combo(sec, row, "stl", "Objet", "l'objet 3D (lignes et remplissage)")
        self._pen_combo(sec, row, "stl_shadow", "Ombre", "l'ombre de l'objet 3D")
        self.stl_fill_widgets = [self.stl_fill_faces, self.stl_fill_angle,
                                 self.stl_fill_spacing, self.stl_fill_random,
                                 self.stl_fill_seed_btn]
        self.stl_export_btn = button(sec, "Exporter en SVG", self.on_stl_export,
                                     "Enregistre <projet>_stl.svg avec les seuls contours "
                                     "visibles, tel que l'objet est orienté et placé ; il peut "
                                     "ensuite être converti en GCODE ou repris dans l'Édition "
                                     "SVG.")
        self.stl_to_edit_btn = button(sec, "Envoyer vers l'Édition SVG", self.on_stl_to_edit,
                                      "Exporte les contours visibles en SVG et les ouvre "
                                      "dans l'onglet Édition SVG (ombres, hachures, union…).",
                                      secondary=True)
        self.stl_widgets = [*self.stl_tools.values(), *self.stl_view_btns,
                            *self.stl_rot.values(), self.stl_width, self.stl_fit_btn,
                            self.stl_center_btn, self.stl_crease, self.stl_export_btn,
                            self.stl_to_edit_btn]
        self._stl_timer = QTimer(self, singleShot=True, interval=150)
        self._stl_timer.timeout.connect(self._stl_render)
        self._stl_pending = False

    def on_stl_svg_open(self):
        path, _ = QFileDialog.getOpenFileName(self, "SVG à extruder", "", "Dessin SVG (*.svg)")
        if path:
            self.open_svg_extrude(path)

    def open_svg_extrude(self, path):
        self.tabs.setCurrentIndex(self.sections.index(self.stl_section))
        s = self.session
        kw = dict(depth_mm=self.ext_depth.value(), bevel_mm=self.ext_bevel.value(),
                  solid=self.ext_solid.isChecked())

        def done(m):
            self.say(f"{Path(s.stl_svg).name} extrudé sur {s.stl_extrude.depth_mm:g} mm : "
                     f"{m.n_faces} facettes. Glissez l'objet pour l'orienter, puis "
                     "« Exporter en SVG ».")
            self._stl_render()
        self._run("Extrusion du SVG", lambda: s.open_svg_extrude(path, **kw), done,
                  need_image=False)

    def on_ext_export_stl(self):
        s = self.session
        if s.stl_svg is None:
            return
        default = s.project_dir / f"{s.project_name}_{Path(s.stl_svg).stem}_extrusion.stl"
        path, _ = QFileDialog.getSaveFileName(self, "Exporter l'extrusion en STL", str(default),
                                              "Fichier STL (*.stl)")
        if path:
            self.export_extrusion_stl(path)

    def export_extrusion_stl(self, path):
        self._run("Export STL", lambda: self.session.export_extrusion_stl(path),
                  lambda p: self.say(f"Extrusion enregistrée en STL : {p}"), need_image=False)

    def _ext_set(self, **kw):
        s = self.session
        if s.stl_svg is None:
            s.stl_extrude = replace(s.stl_extrude, **kw)
            return
        if self._busy_now:
            return

        def done(m):
            e = s.stl_extrude
            self.say(f"Extrusion : {e.depth_mm:g} mm"
                     + (f", chanfrein {e.bevel_mm:g} mm" if e.bevel_mm else "")
                     + ("" if e.solid else ", parois seules") + f" · {m.n_faces} facettes.")
            self._stl_render()
        self._run("Extrusion du SVG", lambda: s.set_extrude(**kw), done, need_image=False)

    def _stl_shadow_set(self, **kw):
        s = self.session
        s.set_stl_shadow(**kw)
        if s.stl_path is not None:
            self._stl_timer.start()
        self._update_actions()

    def _stl_fill_set(self, **kw):
        s = self.session
        s.set_stl_fill(**kw)
        if s.stl_path is not None:
            self._stl_timer.start()
        self._update_actions()

    def _set_stl_tool(self, mode: str):
        self._stl_tool = mode
        for m, b in self.stl_tools.items():
            b.setChecked(m == mode)
        self._sync_edit_mode()

    def _stl_update_fields(self):
        s = self.session
        has = s.stl_path is not None
        free = not self._busy_now
        self.stl_open_btn.setEnabled(free)
        self.stl_svg_btn.setEnabled(free)
        self.stl_fill_check.setEnabled(has and free)
        for w in self.stl_fill_widgets:
            w.setEnabled(has and free and s.stl_fill.enabled)
        self.stl_shadow_check.setEnabled(has and free)
        for w in self.stl_shadow_widgets:
            w.setEnabled(has and free and s.stl_shadow.enabled)
        for w in self.stl_shadow_hwidgets:
            w.setEnabled(has and free and s.stl_shadow.enabled and s.stl_shadow.hatch)
        for w in self.stl_widgets:
            w.setEnabled(has and free)
        ext = s.stl_svg is not None
        for w in self.ext_widgets:
            w.setEnabled(free)
        self.ext_title.setVisible(ext)
        for lab in self.ext_labels:
            lab.setVisible(ext)
        if ext:
            e = s.stl_extrude
            for w, v in ((self.ext_depth, e.depth_mm), (self.ext_bevel, e.bevel_mm)):
                if not w.hasFocus() and w.value() != v:
                    w.blockSignals(True)
                    w.setValue(v)
                    w.blockSignals(False)
            if self.ext_solid.isChecked() != e.solid:
                self.ext_solid.blockSignals(True)
                self.ext_solid.setChecked(e.solid)
                self.ext_solid.blockSignals(False)
        if not has:
            return
        v = s.stl_view
        for ax, sp in self.stl_rot.items():
            if not sp.hasFocus():
                sp.blockSignals(True)
                sp.setValue(((getattr(v, ax) + 180) % 360) - 180)
                sp.blockSignals(False)
        if not self.stl_width.hasFocus() and self._stl_box is not None:
            b = np.asarray(self._stl_box)
            self.stl_width.blockSignals(True)
            self.stl_width.setValue(float(b[:, 0].max() - b[:, 0].min()))
            self.stl_width.blockSignals(False)
        m = s.stl_mesh
        if m is not None:
            src = f"{Path(s.stl_svg).name} extrudé" if ext else Path(s.stl_path).name
            self.stl_info.setText(f"{src} · {m.n_faces} facettes"
                                  + (f" · exporté : {s.results['stl'].svg_path.name}"
                                     if "stl" in s.results else ""))

    def on_stl_open(self):
        path, _ = QFileDialog.getOpenFileName(self, "Objet 3D", "", "Fichier STL (*.stl)")
        if path:
            self.open_stl_file(path)

    def open_stl_file(self, path):
        self.tabs.setCurrentIndex(self.sections.index(self.stl_section))

        def done(m):
            self.stl_crease.set_value_silently(round(self.session.stl_view.crease))
            self.say(f"{Path(self.session.stl_path).name} : {m.n_faces} facettes, copié dans "
                     "le projet. Glissez l'objet pour l'orienter, puis « Exporter en SVG ».")
            self._stl_render()
        self._run("Lecture du STL", lambda: self.session.open_stl(path), done, need_image=False)

    def _stl_set(self, **kw):
        s = self.session
        if s.stl_path is None:
            return
        try:
            s.set_stl_view(**kw)
        except ValueError as exc:
            self.say(str(exc))
            return
        self._stl_render()

    def _stl_quick(self, view=None):
        """Aperçu immédiat (toutes les arêtes, sans lignes cachées)."""
        from . import stl3d
        s = self.session
        v = view or s.stl_view
        pr = s.stl_projection(v)
        lines = stl3d.quick_lines(pr, v.crease)
        lo, hi = pr.xy.min(axis=0), pr.xy.max(axis=0)
        box = [(lo[0], lo[1]), (hi[0], lo[1]), (hi[0], hi[1]), (lo[0], hi[1])]
        return lines, box

    def _stl_render(self):
        """Lignes visibles de la vue courante, calculées en arrière-plan."""
        s = self.session
        if s.stl_path is None:
            return
        if self._busy_now:
            self._stl_pending = True
            self._stl_timer.start()
            return
        view = s.stl_view

        def work():
            pr = s.stl_projection(view)
            return s.stl_parts(view), pr

        def done(res):
            (obj, shadow), pr = res
            lo, hi = pr.xy.min(axis=0), pr.xy.max(axis=0)
            self._stl_box = [(lo[0], lo[1]), (hi[0], lo[1]), (hi[0], hi[1]), (lo[0], hi[1])]
            self._show_stl_lines(obj + shadow, len(obj))
            if s.stl_view != view:                 # changé pendant le calcul : on refait
                self._stl_timer.start()
        self._run("Lignes visibles", work, done, need_image=False, quiet=True)

    def _show_stl_lines(self, lines, n_obj=None):
        if hasattr(self, "_gc_timer"):
            self._gc_stop()
        self._shown = "stl_preview"
        self._update_paper_label()
        from .pipeline import pen_color
        s = self.session
        n_obj = len(lines) if n_obj is None else n_obj
        a, b = pen_color(s.pen_of("stl")), pen_color(s.pen_of("stl_shadow"))
        self.canvas.show_drawing(lines, [a] * n_obj + [b] * (len(lines) - n_obj))
        self._update_actions()

    def on_stl_to_edit(self):
        if self.session.hatcher is not None and not self._no_confirm_flag() and \
                QMessageBox.question(
                    self, "Édition SVG",
                    "L'Édition SVG contient déjà un document. Le remplacer par l'objet 3D ?\n"
                    "(Pour l'ajouter au document existant, utilisez « Ajouter des SVG… » "
                    "avec le fichier <projet>_stl.svg.)") != QMessageBox.StandardButton.Yes:
            return

        def done(r):
            self.tabs.setCurrentIndex(self.sections.index(self.hatch_section))
            self._svg_show(r)
            self.say("Objet 3D envoyé dans l'Édition SVG : ses faces sont des formes "
                     "(modes Union / Ombre) et des surfaces (mode Hachures).")
        self._run("Envoi vers l'Édition SVG", self.session.stl_to_svg_edit, done,
                  need_image=False)

    def _no_confirm_flag(self) -> bool:
        return bool(getattr(self, "_no_confirm", False))

    def on_stl_export(self):
        self._run("Export du STL en SVG", self.session.export_stl,
                  lambda r: self._show_result("3D", r), need_image=False)

    # ---- glissés de souris sur l'objet
    def _stl_edit_start(self, x, y):
        s = self.session
        b = np.asarray(self._stl_box if self._stl_box is not None else self._stl_quick()[1])
        c = b.mean(axis=0)
        self._edit = dict(ctx="stl", mode=self.canvas.edit_mode, start=(x, y), pos=(x, y),
                          c=c, v0=np.array([x, y]) - c, view0=s.stl_view,
                          w0=float(b[:, 0].max() - b[:, 0].min()))

    def _stl_edit_view(self):
        from dataclasses import replace as dc_replace
        e = self._edit
        s = self.session
        p = np.array(e["pos"])
        d = p - np.array(e["start"])
        v0 = e["view0"]
        if e["mode"] == "orbit":
            return s.stl_orbit(d[0] * 0.6, -d[1] * 0.6, v0)
        if e["mode"] == "move":
            if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier:
                d[np.argmin(np.abs(d))] = 0.0
            return dc_replace(v0, offset=(v0.offset[0] + d[0], v0.offset[1] + d[1]))
        n0 = float(np.hypot(*e["v0"]))
        f = max(float(np.hypot(*(p - e["c"]))) / n0, 0.02) if n0 > 1e-6 else 1.0
        return dc_replace(v0, width_mm=e["w0"] * f)

    def _stl_edit_preview(self):
        view = self._stl_edit_view()
        lines, box = self._stl_quick(view)
        self.canvas.show_drawing(lines)
        b = np.asarray(box)
        label = (f"{view.rx:.0f}° / {view.ry:.0f}° / {view.rz:.0f}°"
                 if self._edit["mode"] == "orbit" else
                 f"{b[:, 0].max() - b[:, 0].min():.1f} × {b[:, 1].max() - b[:, 1].min():.1f} mm")
        self.canvas.set_edit_box(box, label)

    def _stl_edit_end(self):
        view = self._stl_edit_view()
        self._edit = None
        self.session.stl_view = view
        self._stl_render()

    def _build_hatch_section(self, button, row):
        from . import svgedit as SE
        sec = Section("Édition SVG")
        self.hatch_section = sec
        s = self.session
        hp = s.hatch

        def labeled(text, widget, tip=""):
            r = row(sec)
            lab = QLabel(text)
            lab.setFixedWidth(LABEL_W)
            lab.setProperty("rowLabel", True)
            r.addWidget(lab)
            r.addWidget(widget, 1)
            lab.setToolTip(tip)
            widget.setToolTip(tip)
            return widget

        def hslider(label, lo, hi, attr, factor, fmt, tip, target=None, on_change=None):
            target = target or hp

            def setter(v, attr=attr):
                setattr(target, attr, v / factor if factor != 1 else v)
                if on_change:
                    on_change()
            sl = LabeledSlider(label, lo, hi, round(getattr(target, attr) * factor), setter, "",
                               fmt, tip)
            sec.add(sl)
            return sl

        sec.subtitle("Fichiers SVG")
        r = row(sec)
        self.svg_open_btn = button(r, "Ouvrir un SVG…", self.on_svg_open,
                                   "Nouveau document : ouvre un dessin SVG, recentré sur la "
                                   "feuille.")
        self.svg_add_btn = button(r, "Ajouter des SVG…", self.on_svg_add,
                                  "Ajoute un ou plusieurs SVG au document ouvert, sur la même "
                                  "feuille. Tous sont enregistrés ensemble dans un seul SVG.",
                                  secondary=True)
        r = row(sec)
        lab = QLabel("Reprendre")
        lab.setToolTip("Ajoute au document la vectorisation, la création ou la fusion déjà "
                       "calculées, à leur place sur la feuille, pour les modifier ici.")
        r.addWidget(lab)
        self.svg_take_btns = {}
        for key, text in Session.EDITABLE.items():
            b = QPushButton(text, objectName="secondary")
            b.setToolTip(f"Ajoute la {text.lower()} au document de l'Édition SVG, à sa place "
                         "sur la feuille : on peut ensuite la déplacer, l'unir, la hachurer, "
                         "lui donner une ombre ou une bordure.")
            b.clicked.connect(lambda _=False, k=key: self.on_svg_take(k))
            r.addWidget(b, 1)
            self.svg_take_btns[key] = b
        self.svg_list = QListWidget()
        self.svg_list.setToolTip("SVG du document. Celui qui est choisi (objet actif) est "
                                 "déplacé, tourné ou redimensionné ; un clic avec les outils "
                                 "Déplacer, Rotation ou Taille le choisit aussi.")
        self.svg_list.setMaximumHeight(96)
        self.svg_list.setMinimumWidth(10)
        self.svg_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.svg_list.currentRowChanged.connect(self._on_svg_list)
        sec.add(self.svg_list)
        r = row(sec)
        self.svg_remove_btn = button(r, "Retirer ce SVG", self.on_svg_remove,
                                     "Enlève l'objet actif du document.", secondary=True)
        self.svg_save_btn = button(r, "Enregistrer sous…", self.on_svg_save_as,
                                   "Enregistre l'ensemble (tous les SVG, hachures, ombres, "
                                   "bordure) dans un nouveau fichier SVG.", secondary=True)
        sec.subtitle("Stylos")
        for elem, text in (("svg_contours", "Contours"), ("svg_hatch", "Hachures formes"),
                           ("svg_shadow", "Ombres"), ("svg_shadow_hatch", "Hachures ombres")):
            self._pen_combo(sec, row, elem, text, {
                "svg_contours": "les contours des SVG (et la bordure)",
                "svg_hatch": "les hachures des formes et surfaces",
                "svg_shadow": "les contours des ombres",
                "svg_shadow_hatch": "les hachures des ombres"}[elem])
        self.svg_reset_btn = button(sec, "Reset", self.on_svg_reset,
                                    "Vide l'Édition SVG : SVG ouverts, sélections, hachures, "
                                    "ombres, guides, bordure et historique. Les fichiers déjà "
                                    "enregistrés dans le projet ne sont pas effacés.",
                                    secondary=True)
        self.svg_info = QLabel("Aucun SVG ouvert.", objectName="path")
        self.svg_info.setWordWrap(True)
        sec.add(self.svg_info)

        sec.subtitle("Outil de la souris")
        r = row(sec)
        self.svg_tools = {}
        for mode, text, tip in (
                ("select", "Sélection", "Clic : sélectionner / désélectionner une surface. "
                                        "Glisser : déplacer la vue."),
                ("move", "Déplacer", "Glisser un SVG pour le déplacer sur la feuille "
                                     "(⇧ : horizontalement ou verticalement)."),
                ("rotate", "Rotation", "Glisser autour du dessin pour le faire tourner "
                                       "(⇧ : par pas de 15°)."),
                ("scale", "Taille", "Glisser en s'éloignant / se rapprochant du centre pour "
                                    "agrandir / réduire (proportions selon le verrou).")):
            b = QPushButton(text, objectName="secondary")
            b.setCheckable(True)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, m=mode: self._set_svg_tool(m))
            r.addWidget(b)
            self.svg_tools[mode] = b
        self._svg_tool = "select"
        self.svg_tools["select"].setChecked(True)
        hint = QLabel("Avec Déplacer, Rotation ou Taille, le bouton du milieu, le touchpad et la "
                      "molette déplacent / zooment toujours la vue.", objectName="path")
        hint.setWordWrap(True)
        sec.add(hint)

        sec.subtitle("Dimensions et rotation")

        def spin(lo, hi, suffix, decimals, step, tip):
            sp = QDoubleSpinBox()
            sp.setRange(lo, hi)
            sp.setDecimals(decimals)
            sp.setSingleStep(step)
            sp.setSuffix(suffix)
            sp.setKeyboardTracking(False)      # appliqué après la saisie (Entrée / Tab)
            sp.setToolTip(tip)
            return sp

        self.svg_w = spin(1, 5000, " mm", 1, 1, "Largeur du dessin (avant rotation).")
        self.svg_h = spin(1, 5000, " mm", 1, 1, "Hauteur du dessin (avant rotation).")
        self.svg_w.valueChanged.connect(lambda v: self._svg_dims(width=v))
        self.svg_h.valueChanged.connect(lambda v: self._svg_dims(height=v))
        labeled("Largeur", self.svg_w, "Largeur du dessin (avant rotation).")
        labeled("Hauteur", self.svg_h, "Hauteur du dessin (avant rotation).")
        self.svg_lock = QCheckBox("Conserver les proportions")
        self.svg_lock.setChecked(True)
        self.svg_lock.setToolTip("Changer la largeur change aussi la hauteur (et inversement), "
                                 "à la souris comme au clavier.")
        sec.add(self.svg_lock)
        self.svg_rot = spin(-360, 360, "°", 1, 1, "Rotation du dessin, sens horaire.")
        self.svg_rot.setWrapping(True)
        self.svg_rot.valueChanged.connect(lambda v: self._svg_transform(rotation=v))
        rr = row(sec)
        lab = QLabel("Rotation")
        lab.setFixedWidth(LABEL_W)
        lab.setProperty("rowLabel", True)
        rr.addWidget(lab)
        rr.addWidget(self.svg_rot, 1)
        rr = row(sec)
        rr.addSpacing(LABEL_W)
        self.svg_rot_btns = []
        for text, d, tip in (("↺ 90°", -90, "Quart de tour à gauche."),
                             ("↻ 90°", 90, "Quart de tour à droite.")):
            b = QPushButton(text, objectName="secondary")
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, d=d: self._svg_transform(
                rotation=self.session.svg_rotation + d))
            rr.addWidget(b)
            self.svg_rot_btns.append(b)
        self.svg_x = spin(-2000, 2000, " mm", 1, 1, "Position du centre du SVG, depuis le "
                                                     "bord gauche de la feuille.")
        self.svg_y = spin(-2000, 2000, " mm", 1, 1, "Position du centre du SVG, depuis le "
                                                     "haut de la feuille.")
        self.svg_x.valueChanged.connect(lambda v: self._svg_position(x=v))
        self.svg_y.valueChanged.connect(lambda v: self._svg_position(y=v))
        labeled("Position X", self.svg_x, "Position du centre du SVG, depuis le bord gauche "
                                          "de la feuille.")
        labeled("Position Y", self.svg_y, "Position du centre du SVG, depuis le haut de la "
                                          "feuille.")
        self.svg_center_btn = QPushButton("Centrer", objectName="secondary")
        self.svg_center_btn.setToolTip("Remet le SVG au centre de la feuille.")
        self.svg_center_btn.clicked.connect(lambda: self._svg_transform(placement="center"))
        r = row(sec)
        self.svg_fit_btn = QPushButton("Ajuster", objectName="secondary")
        self.svg_fit_btn.setToolTip("Agrandit / réduit le SVG actif (tourné) pour remplir la "
                                    "feuille, marges comprises, et le recentre. Reste ajusté "
                                    "si on le tourne.")
        self.svg_fit_btn.clicked.connect(lambda: self._svg_transform(placement="fit"))
        self.svg_orig_btn = QPushButton("Taille d'origine", objectName="secondary")
        self.svg_orig_btn.setMinimumWidth(10)
        self.svg_orig_btn.setToolTip("Dimensions indiquées dans le fichier SVG.")
        self.svg_orig_btn.clicked.connect(lambda: self._svg_transform(placement="original"))
        r.addWidget(self.svg_fit_btn)
        r.addWidget(self.svg_orig_btn)
        r.addWidget(self.svg_center_btn)
        self.svg_edit_widgets = [*[b for m, b in self.svg_tools.items()
                                   if m not in ("guide", "drip")],
                                 self.svg_w, self.svg_h, self.svg_lock,
                                 self.svg_rot, *self.svg_rot_btns, self.svg_fit_btn,
                                 self.svg_orig_btn, self.svg_x, self.svg_y,
                                 self.svg_center_btn, self.svg_add_btn, self.svg_list,
                                 self.svg_save_btn]
        # aperçu pendant un glissé : regroupé (~30 images / s)
        self._edit = None
        self._edit_timer = QTimer(self, singleShot=True, interval=30)
        self._edit_timer.timeout.connect(self._edit_preview)

        # ---- modes d'édition : hachures, union, ombre
        sec.subtitle("Mode d'édition")
        self.svg_modes = {}
        for k, (mode, tip) in enumerate((
                ("hatch", "Choisir des surfaces et les remplir de hachures."),
                ("union", "Choisir des formes fermées et les unir : les contours "
                          "qui se croisent à l'intérieur disparaissent."),
                ("shadow", "Choisir des formes fermées et leur ajouter une ombre "
                           "portée (un contour décalé)."),
                ("drips", "Faire couler des gouttes d'eau des contours des formes choisies."),
                ("border", "Ajouter une bordure tout autour du dessin."))):
            if k % 3 == 0:
                r = row(sec)
            b = QPushButton(SE.EDIT_MODES[mode], objectName="secondary")
            b.setCheckable(True)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, m=mode: self._set_svg_mode(m))
            r.addWidget(b)
            self.svg_modes[mode] = b
        self._svg_mode = "hatch"
        self.svg_modes["hatch"].setChecked(True)
        self.svg_pages = {m: Page() for m in self.svg_modes}
        for m, pg in self.svg_pages.items():
            pg.setVisible(m == "hatch")
            sec.add(pg)

        def pslider(page, label, lo, hi, attr, factor, fmt, tip, target, on_change=None):
            def setter(v, attr=attr):
                setattr(target, attr, v / factor if factor != 1 else v)
                if on_change:
                    on_change()
            sl = LabeledSlider(label, lo, hi, round(getattr(target, attr) * factor), setter, "",
                               fmt, tip)
            page.add(sl)
            return sl

        # -- hachures
        pg = self.svg_pages["hatch"]
        pg.subtitle("Surfaces")
        self._svg_gap_timer = QTimer(self, singleShot=True, interval=350)
        self._svg_gap_timer.timeout.connect(lambda: self._svg_replace())
        pslider(pg, "Interstices", 0, 30, "svg_gap_mm", 10, lambda v: f"{v / 10:.1f} mm",
                "Ferme les petits espaces entre deux traits qui ne se touchent pas tout à "
                "fait, pour que la surface soit bien fermée.", s,
                on_change=self._svg_gap_timer.start)
        hint = QLabel("Outil Sélection : cliquez sur une surface dans l'aperçu pour la "
                      "sélectionner (bleu) ; cliquez à nouveau pour la retirer.",
                      objectName="path")
        hint.setWordWrap(True)
        pg.add(hint)
        r = row(pg)
        self.svg_sel_label = QLabel("0 surface sélectionnée")
        r.addWidget(self.svg_sel_label, 1)
        self.svg_clear_btn = button(r, "Tout désélectionner", self.on_svg_clear,
                                    "Vider la sélection.", secondary=True)

        pg.subtitle("Hachures")
        pslider(pg, "Écart", 2, 100, "spacing", 10, lambda v: f"{v / 10:.1f} mm",
                "Distance entre deux hachures. Proche de l'épaisseur du trait : aplat.", hp)
        pslider(pg, "Angle", 0, 180, "angle", 1, lambda v: f"{v}°",
                "Orientation des hachures.", hp)
        pslider(pg, "Marge au bord", 0, 30, "inset", 10, lambda v: f"{v / 10:.1f} mm",
                "Espace laissé entre les hachures et les traits de la surface.", hp)
        for attr, text, tip in (("cross", "Croisillons", "Second passage à +90°."),
                                ("connect", "Relier les hachures (zigzag)",
                                 "Les hachures sont tracées en zigzag quand le raccord reste "
                                 "dans la surface.")):
            cb = QCheckBox(text)
            cb.setChecked(getattr(hp, attr))
            cb.setToolTip(tip)
            cb.toggled.connect(lambda on, attr=attr: setattr(hp, attr, on))
            pg.add(cb)
        r = row(pg)
        self.svg_hatch_btn = button(r, "Hachurer la sélection", self.on_svg_hatch,
                                    "Remplit les surfaces sélectionnées avec ces réglages "
                                    "(remplace leur ancien remplissage).")
        self.svg_unhatch_btn = button(r, "Retirer", self.on_svg_unhatch,
                                      "Enlève les hachures des surfaces sélectionnées.",
                                      secondary=True)

        pg.subtitle("Hachures en flux (guides)")
        hint = QLabel("Choisissez l'outil Guide, puis tracez dans les surfaces une ou plusieurs "
                      "courbes directrices : par clics successifs (segments ; double-clic ou "
                      "Entrée pour finir, Échap pour annuler) ou à main levée en glissant. "
                      "Chaque guide est lissé en spline et recentré au milieu de la forme "
                      "(en violet). "
                      "« Remplir en flux » trace dans les surfaces sélectionnées des hachures "
                      "qui suivent ces guides, avec l'écart et la marge ci-dessus.",
                      objectName="path")
        hint.setWordWrap(True)
        pg.add(hint)
        r = row(pg)
        gb = QPushButton("Guide", objectName="secondary")
        gb.setCheckable(True)
        gb.setToolTip("Outil Guide : glisser dans l'aperçu pour tracer une courbe directrice.")
        gb.clicked.connect(lambda _=False: self._set_svg_tool(
            "guide" if self._svg_tool != "guide" else "select"))
        r.addWidget(gb)
        self.svg_tools["guide"] = gb
        self.svg_guide_undo_btn = button(r, "Annuler le dernier", self.on_svg_guide_undo,
                                         "Retire le dernier guide tracé.", secondary=True)
        self.svg_guide_clear_btn = button(r, "Effacer", self.on_svg_guides_clear,
                                          "Retire tous les guides en attente.", secondary=True)
        self._guide_poly = []
        r = row(pg)
        self.svg_guide_end_btn = button(r, "Terminer le guide", self._guide_finish,
                                        "Termine le guide en segments en cours (comme un "
                                        "double-clic ou Entrée).", secondary=True)
        self.svg_guide_center = QCheckBox("Centrer dans la forme")
        self.svg_guide_center.setChecked(True)
        self.svg_guide_center.setToolTip("Le guide est placé au milieu, entre les deux bords "
                                         "de la surface qu'il traverse (ligne médiane).")
        r.addWidget(self.svg_guide_center)
        self.svg_flow_dir = QComboBox()
        self.svg_flow_dir.addItems(["En travers des guides", "Le long des guides"])
        self.svg_flow_dir.setCurrentIndex(0 if s.flow_perpendicular else 1)
        self.svg_flow_dir.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.svg_flow_dir.setToolTip("En travers : chaque hachure coupe les guides à angle "
                                     "droit. Le long : les hachures suivent les guides.")
        self.svg_flow_dir.currentIndexChanged.connect(
            lambda i: setattr(s, "flow_perpendicular", i == 0))
        rr = row(pg)
        lab = QLabel("Direction")
        lab.setFixedWidth(LABEL_W)
        lab.setProperty("rowLabel", True)
        rr.addWidget(lab)
        rr.addWidget(self.svg_flow_dir, 1)
        self.svg_guides_label = QLabel("0 guide en attente", objectName="path")
        pg.add(self.svg_guides_label)
        self.svg_flow_btn = button(pg, "Remplir en flux", self.on_svg_flow,
                                   "Hachures qui suivent les guides dans les surfaces "
                                   "sélectionnées (remplace leur ancien remplissage). « Retirer » "
                                   "les enlève.")

        # -- union
        pg = self.svg_pages["union"]
        pg.subtitle("Union de formes")
        hint = QLabel("Outil Sélection : cliquez dans des formes fermées pour les choisir "
                      "(orange), cliquez à nouveau pour les retirer. Les contours à "
                      "l'intérieur d'une forme sont ses trous : ils ne sont pas choisis avec "
                      "elle (un clic dans un trou le choisit seul). « Unir » fusionne les "
                      "formes : les morceaux de contour qui se croisent à l'intérieur sont "
                      "supprimés.", objectName="path")
        hint.setWordWrap(True)
        pg.add(hint)
        r = row(pg)
        self.svg_poly_label_u = QLabel("0 forme sélectionnée")
        r.addWidget(self.svg_poly_label_u, 1)
        self.svg_pall_btn_u = button(r, "Tout", self.on_svg_poly_all,
                                     "Choisir toutes les formes pleines (sans leurs trous).",
                                     secondary=True)
        self.svg_pclear_btn_u = button(r, "Aucune", self.on_svg_poly_clear,
                                       "Vider la sélection.", secondary=True)
        self.svg_union_btn = button(pg, "Unir la sélection", self.on_svg_union,
                                    "Fusionne les formes choisies (au moins deux, ou une forme "
                                    "dont le contour se croise lui-même).")

        # -- ombre
        pg = self.svg_pages["shadow"]
        pg.subtitle("Ombre portée")
        hint = QLabel("Outil Sélection : cliquez dans des formes pour les choisir (orange), "
                      "à nouveau pour les retirer ; les trous d'une forme ne sont pas choisis "
                      "avec elle. Une forme est un tracé fermé, ou une surface entièrement "
                      "entourée de traits (dessin au trait, export STL). L'ombre est le contour de la forme décalé, sans "
                      "la partie cachée par la forme ; on peut la hachurer (plus bas).",
                      objectName="path")
        hint.setWordWrap(True)
        pg.add(hint)
        r = row(pg)
        self.svg_poly_label_s = QLabel("0 forme sélectionnée")
        r.addWidget(self.svg_poly_label_s, 1)
        self.svg_pall_btn_s = button(r, "Tout", self.on_svg_poly_all,
                                     "Choisir toutes les formes pleines (sans leurs trous).",
                                     secondary=True)
        self.svg_pclear_btn_s = button(r, "Aucune", self.on_svg_poly_clear,
                                       "Vider la sélection.", secondary=True)
        self._shadow_timer = QTimer(self, singleShot=True, interval=250)
        self._shadow_timer.timeout.connect(self._shadow_live)
        self.shadow_dist = pslider(
            pg, "Distance", 1, 300, "distance", 10, lambda v: f"{v / 10:.1f} mm",
            "Décalage de l'ombre sur la feuille. Les formes choisies qui ont déjà une ombre "
            "sont mises à jour en direct.", s.shadow, on_change=self._shadow_timer.start)
        self.shadow_angle = pslider(
            pg, "Orientation", 0, 359, "angle", 1, lambda v: f"{v}°",
            "Direction de l'ombre : 0° vers la droite, 90° vers le bas, 180° vers la gauche, "
            "270° vers le haut. Elle reste la même si on tourne le dessin.", s.shadow,
            on_change=self._shadow_timer.start)
        r = row(pg)
        self.svg_shadow_btn = button(r, "Ajouter l'ombre", self.on_svg_shadow,
                                     "Ombre des formes choisies (remplace leur ombre).")
        self.svg_unshadow_btn = button(r, "Retirer l'ombre", self.on_svg_unshadow,
                                       "Enlève l'ombre des formes choisies.", secondary=True)
        pg.subtitle("Hachures de l'ombre")
        hint = QLabel("Remplit l'ombre des formes choisies avec les réglages de hachures du "
                      "mode Hachures (écart, angle, marge, croisillons). Elles suivent l'ombre "
                      "quand on change sa distance ou son orientation.", objectName="path")
        hint.setWordWrap(True)
        pg.add(hint)
        r = row(pg)
        self.svg_shadow_hatch_btn = button(r, "Hachurer l'ombre",
                                           lambda: self.on_svg_shadow_hatch(True),
                                           "Hachure (ou rehachure avec les réglages actuels) "
                                           "l'ombre des formes choisies.")
        self.svg_shadow_unhatch_btn = button(r, "Vider", lambda: self.on_svg_shadow_hatch(False),
                                             "Enlève les hachures de l'ombre des formes "
                                             "choisies.", secondary=True)

        pg.subtitle("Hachures des formes")
        hint = QLabel("Remplit l'intérieur des formes choisies avec les réglages de hachures "
                      "du mode Hachures.", objectName="path")
        hint.setWordWrap(True)
        pg.add(hint)
        r = row(pg)
        self.svg_poly_hatch_btn = button(r, "Hachurer les formes",
                                         lambda: self.on_svg_poly_hatch(False),
                                         "Remplit les formes choisies (remplace leur ancien "
                                         "remplissage).")
        self.svg_poly_unhatch_btn = button(r, "Vider", lambda: self.on_svg_poly_hatch(True),
                                           "Enlève les hachures des formes choisies.",
                                           secondary=True)

        # -- bordure
        # -- gouttes d'eau
        pg = self.svg_pages["drips"]
        pg.subtitle("Gouttes d'eau")
        hint = QLabel("Outil Sélection : choisissez des formes (orange), puis « Ajouter les "
                      "gouttes » : elles coulent des contours, placées au hasard. L'outil "
                      "« Déplacer les gouttes » les fait glisser le long de leur contour.",
                      objectName="path")
        hint.setWordWrap(True)
        pg.add(hint)
        r = row(pg)
        self.svg_poly_label_d = QLabel("0 forme sélectionnée")
        r.addWidget(self.svg_poly_label_d, 1)
        button(r, "Tout", self.on_svg_poly_all, "Choisir toutes les formes pleines.",
               secondary=True)
        button(r, "Aucune", self.on_svg_poly_clear, "Vider la sélection.", secondary=True)
        dp = s.drip
        r = row(pg)
        lab = QLabel("Nombre")
        lab.setFixedWidth(LABEL_W)
        lab.setProperty("rowLabel", True)
        r.addWidget(lab)
        self.drip_count = QSpinBox()
        self.drip_count.setRange(1, 50)
        self.drip_count.setValue(dp.count)
        self.drip_count.setSuffix(" par forme")
        self.drip_count.setToolTip("Nombre de gouttes sur chaque forme choisie.")
        self.drip_count.valueChanged.connect(lambda v: setattr(s.drip, "count", int(v)))
        r.addWidget(self.drip_count, 1)
        self.drip_min = pslider(pg, "Longueur min", 10, 1000, "length_min", 10,
                                lambda v: f"{v / 10:.1f} mm",
                                "Longueur la plus courte (du contour au bas de la goutte).",
                                s.drip)
        self.drip_max = pslider(pg, "Longueur max", 10, 1000, "length_max", 10,
                                lambda v: f"{v / 10:.1f} mm",
                                "Longueur la plus longue : chaque goutte est tirée au hasard "
                                "entre les deux.", s.drip)
        self.drip_width = pslider(pg, "Taille", 5, 300, "width", 10,
                                  lambda v: f"{v / 10:.1f} mm",
                                  "Diamètre des gouttes (± 20 % au hasard).", s.drip)
        r = row(pg)
        lab = QLabel("Côté")
        lab.setFixedWidth(LABEL_W)
        lab.setProperty("rowLabel", True)
        r.addWidget(lab)
        self.drip_side = QComboBox()
        self.drip_side.addItem("À l'extérieur", False)
        self.drip_side.addItem("À l'intérieur", True)
        self.drip_side.setCurrentIndex(1 if dp.inside else 0)
        self.drip_side.setToolTip("Extérieur : les gouttes pendent sous les bords du bas. "
                                  "Intérieur : elles coulent dans la forme depuis les bords "
                                  "du haut.")
        self.drip_side.currentIndexChanged.connect(
            lambda i: setattr(s.drip, "inside", bool(self.drip_side.itemData(i))))
        r.addWidget(self.drip_side, 1)
        r = row(pg)
        self.svg_drip_btn = button(r, "Ajouter les gouttes", self.on_svg_drips,
                                   "Place des gouttes au hasard sur les formes choisies "
                                   "(remplace leurs gouttes).")
        self.svg_drip_seed_btn = button(r, "Nouveau tirage", self.on_svg_drips_reroll,
                                        "Autres positions et longueurs au hasard.",
                                        secondary=True)
        r = row(pg)
        db = QPushButton("Déplacer les gouttes", objectName="secondary")
        db.setCheckable(True)
        db.setToolTip("Outil : glisser une goutte pour la faire couler ailleurs le long de "
                      "son contour.")
        db.clicked.connect(lambda _=False: self._set_svg_tool(
            "drip" if self._svg_tool != "drip" else "select"))
        r.addWidget(db)
        self.svg_tools["drip"] = db
        self.svg_undrip_btn = button(r, "Retirer", self.on_svg_undrip,
                                     "Enlève les gouttes des formes choisies.", secondary=True)

        pg = self.svg_pages["border"]
        pg.subtitle("Bordure autour du dessin")
        hint = QLabel("Ajoute un contour tout autour du dessin, à la distance choisie (d'axe "
                      "à axe). L'espace entre le dessin et la bordure est une surface : on "
                      "peut le hachurer (mode Hachures).", objectName="path")
        hint.setWordWrap(True)
        pg.add(hint)
        bp = s.border
        self.border_shape = QComboBox()
        for k, text in SE.BORDER_SHAPES.items():
            self.border_shape.addItem(text, k)
        self.border_shape.setCurrentIndex(max(0, self.border_shape.findData(bp.shape)))
        self.border_shape.setToolTip("Rectangle : cadre droit autour du dessin. Contour du "
                                     "dessin : suit la silhouette, à distance constante.")
        self._border_timer = QTimer(self, singleShot=True, interval=250)
        self._border_timer.timeout.connect(self._border_live)

        def on_shape(i):
            bp.shape = self.border_shape.itemData(i)
            self.border_radius.setEnabled(bp.shape == "round")
            self._border_timer.start()
        self.border_shape.currentIndexChanged.connect(on_shape)
        r = row(pg)
        lab = QLabel("Forme")
        lab.setFixedWidth(LABEL_W)
        lab.setProperty("rowLabel", True)
        r.addWidget(lab)
        r.addWidget(self.border_shape, 1)
        self.border_dist = pslider(
            pg, "Distance", 0, 1000, "distance", 10, lambda v: f"{v / 10:.1f} mm",
            "Écart entre le dessin et la bordure, de 0 à 100 mm. Une bordure déjà en place "
            "est mise à jour en direct. Avec « Ajuster », le SVG est réduit "
            "pour que la bordure tienne dans les marges.", bp,
            on_change=self._border_timer.start)
        self.border_radius = pslider(
            pg, "Rayon des coins", 0, 500, "radius", 10, lambda v: f"{v / 10:.1f} mm",
            "Arrondi des coins du rectangle arrondi.", bp, on_change=self._border_timer.start)
        self.border_radius.setEnabled(bp.shape == "round")
        r = row(pg)
        self.svg_border_btn = button(r, "Ajouter la bordure", self.on_svg_border,
                                     "Ajoute la bordure (ou la remplace).")
        self.svg_unborder_btn = button(r, "Retirer", self.on_svg_unborder,
                                       "Enlève la bordure.", secondary=True)

        r = row(sec)
        r.addStretch(1)
        self.svg_undo_btn = button(r, "Annuler", self.on_svg_undo,
                                   "Annule la dernière modification du SVG : union, ombre, "
                                   "hachures (⌘Z).", secondary=True)

    def _svg_update_info(self):
        h = self.session.hatcher
        has = h is not None
        free = not self._busy_now
        for b in (self.svg_clear_btn, self.svg_hatch_btn, self.svg_unhatch_btn,
                  self.svg_pclear_btn_u, self.svg_pclear_btn_s, self.svg_union_btn,
                  self.svg_pall_btn_u, self.svg_pall_btn_s, self.svg_shadow_hatch_btn,
                  self.svg_shadow_unhatch_btn, self.svg_poly_hatch_btn, self.svg_poly_unhatch_btn,
                  self.svg_tools["guide"], self.svg_flow_dir, self.svg_guide_undo_btn,
                  self.svg_guide_end_btn, self.svg_guide_center,
                  self.svg_drip_btn, self.svg_drip_seed_btn, self.svg_undrip_btn,
                  self.svg_tools["drip"],
                  self.svg_guide_clear_btn, self.svg_flow_btn, self.svg_reset_btn,
                  self.svg_shadow_btn, self.svg_unshadow_btn, self.svg_undo_btn,
                  self.svg_border_btn, self.svg_unborder_btn,
                  *self.svg_modes.values(), *self.svg_edit_widgets):
            b.setEnabled(has and free)
        if not has:
            return
        polys = h.selected_polygons()
        n = len(polys)
        text = f"{n} forme{'s' if n > 1 else ''} sélectionnée{'s' if n > 1 else ''}"
        self.svg_poly_label_u.setText(text)
        self.svg_poly_label_s.setText(text + (f" · {len(h.shadowed(polys))} avec ombre"
                                              if h.shadowed(polys) else ""))
        self.svg_union_btn.setEnabled(free and n > 0)
        self.svg_shadow_btn.setEnabled(free and n > 0)
        self.svg_unshadow_btn.setEnabled(free and bool(h.shadowed(polys)))
        self.svg_shadow_hatch_btn.setEnabled(free and bool(h.shadowed(polys)))
        self.svg_shadow_unhatch_btn.setEnabled(
            free and any(sh.hatch for sh in h.shadows if set(sh.owners) & set(polys)))
        self.svg_poly_hatch_btn.setEnabled(free and n > 0)
        self.svg_poly_label_d.setText(self.svg_poly_label_u.text())
        self.svg_drip_btn.setEnabled(free and n > 0)
        self.svg_drip_seed_btn.setEnabled(free and n > 0)
        self.svg_undrip_btn.setEnabled(free and any(d.owner in polys for d in h.drips))
        self.svg_tools["drip"].setEnabled(free and bool(h.drips))
        ng = len(h.guides)
        self.svg_guides_label.setText(
            f"{ng} guide{'s' if ng > 1 else ''} en attente"
            + (f" · {len(h.flow_labels())} surface(s) en flux" if h.flow_labels() else ""))
        self.svg_guide_undo_btn.setEnabled(free and ng > 0)
        self.svg_guide_end_btn.setEnabled(free and len(self._guide_poly) >= 2)
        self.svg_guide_clear_btn.setEnabled(free and ng > 0)
        self.svg_flow_btn.setEnabled(free and ng > 0 and bool(h.selected_labels()))
        self.svg_poly_unhatch_btn.setEnabled(free and n > 0 and bool(h.fills))
        self.svg_undo_btn.setEnabled(free and h.can_undo)
        self.svg_border_btn.setText("Mettre à jour" if h.border else "Ajouter la bordure")
        self.svg_unborder_btn.setEnabled(free and h.border is not None)
        self.svg_remove_btn.setEnabled(free and len(h.objects) > 1)
        self._fill_svg_list()
        dw, dh = h.dims_mm
        cx, cy = h.page_center
        for sp, v in ((self.svg_w, dw), (self.svg_h, dh),
                      (self.svg_rot, self._signed_angle(self.session.svg_rotation)),
                      (self.svg_x, cx), (self.svg_y, cy)):
            if not sp.hasFocus() or self._edit is not None:
                sp.blockSignals(True)
                sp.setValue(v)
                sp.blockSignals(False)
        w, hh = h.size_mm
        sel, filled = h.selected_labels(), h.filled_labels()
        nsh = len(h.shadowed())
        outside = h.outside_page()
        names = (h.path.name if len(h.objects) == 1 else
                 f"{len(h.objects)} SVG → {self.session.results['svgfill'].svg_path.name}"
                 if "svgfill" in self.session.results else f"{len(h.objects)} SVG")
        self.svg_info.setText(f"{names} · {w:.0f} × {hh:.0f} mm sur {self.session.params.paper}"
                              f" · {len(h.polygon_ids())} formes · {h.n_regions - 1} "
                              f"surfaces · {len(filled)} hachurée(s)"
                              + (f" · {nsh} forme(s) avec ombre" if nsh else "")
                              + (" · bordure" if h.border else "")
                              + (" · ⚠ la bordure dépasse de la feuille"
                                 if h.border_outside() else "")
                              + (f" · ⚠ dépasse de la feuille : {', '.join(outside)}"
                                 if outside else ""))
        n = len(sel)
        self.svg_sel_label.setText(f"{n} surface{'s' if n > 1 else ''} sélectionnée"
                                   f"{'s' if n > 1 else ''}")
        self.svg_hatch_btn.setEnabled(n > 0 and free)
        self.svg_unhatch_btn.setEnabled(bool(sel & filled) and not self._busy_now)

    def _svg_show_selection(self):
        h = self.session.hatcher
        if h is None or self._shown != "svgfill":
            return
        if self._svg_mode == "hatch":
            self.canvas.set_overlay(h.regions_mask(h.selected_labels()), h.res)
        elif self._svg_mode == "border":
            self.canvas.set_overlay(None)
        else:
            self.canvas.set_overlay(h.polygons_mask(h.selected_polygons()), h.res,
                                    (230, 120, 0, 90))
        self._svg_update_info()

    def _svg_show(self, r):
        self._show_result("SVG édité", r)
        self._svg_show_selection()
        self._svg_show_guides()
        self._sync_edit_mode()

    def _svg_show_guides(self):
        h = self.session.hatcher
        if h is None or self._shown != "svgfill" or self._svg_mode != "hatch":
            self.canvas.set_guides(None)
            return
        self.canvas.set_guides(h.guide_lines())

    # ---- tracé des guides : à main levée (glisser) ou en segments (clics)
    _guide_poly: list = []

    def _guide_redraw(self, pts, hover=None):
        h = self.session.hatcher
        live = list(pts) + ([hover] if hover is not None and pts else [])
        self.canvas.set_guides(h.guide_lines() if h else [], live if len(live) > 1 else None)

    def _on_guide_hover(self, x, y):
        if self._guide_poly and self._edit is None:
            self._guide_redraw(self._guide_poly, (x, y))

    def _on_guide_key(self, k):
        if k == "enter":
            self._guide_finish()
        elif k == "escape":
            self._guide_cancel()
        elif k == "backspace" and self._guide_poly:
            self._guide_poly.pop()
            self._guide_redraw(self._guide_poly)
            self._svg_update_info()

    def _guide_finish(self):
        pts, self._guide_poly = list(self._guide_poly), []
        if len(pts) >= 2:
            self._guide_commit(pts)
        else:
            self._svg_show_guides()
            self._svg_update_info()

    def _guide_cancel(self):
        self._guide_poly = []
        self._svg_show_guides()
        self._svg_update_info()

    def _guide_commit(self, pts):
        try:
            ok = self.session.add_guide(pts, center=self.svg_guide_center.isChecked())
        except Exception as exc:  # noqa: BLE001
            self.say(str(exc))
            ok = False
        if not ok:
            self.say("Guide trop court : il doit mesurer au moins quelques millimètres.")
        else:
            self.say("Guide ajouté" + (" et recentré dans la forme" if
                                       self.svg_guide_center.isChecked() else "") + ".")
        self._svg_show_guides()
        self._svg_update_info()

    def on_svg_guide_undo(self):
        h = self.session.hatcher
        if h is not None and h.guides:
            h.push_history()
            h.undo_guide()
            self._svg_show_guides()
            self._svg_update_info()

    def on_svg_guides_clear(self):
        if self.session.clear_guides():
            self._svg_show_guides()
            self._svg_update_info()

    def on_svg_flow(self):
        self._run("Hachures en flux", self.session.flow_selection, self._svg_show,
                  need_image=False)

    # ---- rotation / dimensions
    @staticmethod
    def _signed_angle(a: float) -> float:
        a = a % 360.0
        return a - 360.0 if a > 180.0 else a

    def _set_svg_tool(self, mode: str):
        if mode != "guide" and getattr(self, "_guide_poly", None):
            self._guide_finish()
        self._svg_tool = mode
        for m, b in self.svg_tools.items():
            b.setChecked(m == mode)
        self._sync_edit_mode()
        if mode == "guide":
            if self._svg_mode != "hatch":
                self._set_svg_mode("hatch")
            self.say("Tracez un guide à main levée dans une surface (glisser). Recommencez "
                     "pour en ajouter d'autres, puis sélectionnez les surfaces (outil "
                     "Sélection) et « Remplir en flux ».")
        elif mode == "drip":
            if self._svg_mode != "drips":
                self._set_svg_mode("drips")
            self.say("Glissez une goutte le long de son contour.")
        elif mode != "select":
            self.say("Glissez un SVG dans l'aperçu pour " + {
                "move": "le déplacer (⇧ : horizontalement ou verticalement).",
                "rotate": "le faire tourner (⇧ : pas de 15°).",
                "scale": "changer sa taille."}[mode])

    def _edit_ctx(self) -> str | None:
        """Ce que les outils de la souris modifient : le SVG édité, l'image ou
        l'objet STL, selon l'onglet et ce qui est affiché."""
        if not hasattr(self, "tabs") or not hasattr(self, "stl_section"):
            return None
        sec = self.sections[self.tabs.currentIndex()]
        s = self.session
        if sec is self.hatch_section and s.hatcher is not None and self._shown == "svgfill":
            return "svg"
        if sec is self.image_section and s.image is not None and \
                self._shown in ("image", "filtered"):
            return "image"
        if sec is self.stl_section and s.stl_path is not None and \
                self._shown in ("stl_preview", "stl"):
            return "stl"
        if sec is getattr(self, "art_section", None) and "art" in s.results and \
                self._shown == "art":
            return "art"
        if getattr(self, "_zone_tool", None) and s.image is not None and self._zone_page_on():
            return "zone"
        if self._mosaic_edit_on():
            return "mosaic"
        return None

    def _edit_active(self) -> bool:
        return self._edit_ctx() == "svg"

    def _sync_edit_mode(self):
        """Les outils de la souris n'agissent que dans leur onglet, sur ce qui y
        est affiché (SVG édité, image, objet STL)."""
        if not hasattr(self, "canvas") or not hasattr(self, "tabs"):
            return
        ctx = None if self._busy_now else self._edit_ctx()
        tool = {"svg": getattr(self, "_svg_tool", None), "image": getattr(self, "_img_tool", None),
                "stl": getattr(self, "_stl_tool", None),
                "art": getattr(self, "_art_tool", None),
                "zone": "zone", "mosaic": "mosaic"}.get(ctx)
        mode = tool if tool not in (None, "select") else None
        self.canvas.set_edit_mode(mode)
        box = None
        if mode and ctx == "svg" and mode not in ("guide", "drip"):
            box = self.session.hatcher.corners()
        elif mode and ctx == "image" and mode != "crop":
            x, y, w, h = self.session.layout().image_rect_mm
            box = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
        elif mode and ctx == "stl" and self._stl_box is not None:
            box = self._stl_box
        elif mode and ctx == "art":
            box = self._art_box()
        self.canvas.set_edit_box(box)

    def _svg_transform(self, **kw):
        if self.session.hatcher is None or self._busy_now:
            return
        self._run("Transformation du SVG",
                  lambda: self.session.transform_svg(keep_ratio=self.svg_lock.isChecked(), **kw),
                  self._svg_show, need_image=False)

    def _svg_dims(self, width=None, height=None):
        self._svg_transform(width_mm=width, height_mm=height)

    def _on_edit_start(self, x: float, y: float):
        if self._busy_now:
            return
        ctx = self._edit_ctx()
        if ctx == "zone":
            return self._zone_edit_start(x, y)
        if ctx == "mosaic":
            return self._mosaic_edit_start(x, y)
        if ctx == "image":
            return self._img_edit_start(x, y)
        if ctx == "stl":
            return self._stl_edit_start(x, y)
        if ctx == "art":
            return self._art_edit_start(x, y)
        h = self.session.hatcher
        if h is None or ctx != "svg":
            return
        if self.canvas.edit_mode == "guide":
            self._edit = dict(ctx="guide", pts=[(x, y)], pos=(x, y), start=(x, y))
            return
        if self.canvas.edit_mode == "drip":
            i = h.drip_at(x, y, tol=max(3.0, 12 / max(self.canvas._scale, 1e-6)))
            if i is None:
                self.say("Aucune goutte ici : cliquez sur une goutte ou près de son départ.")
                return
            h.push_history()
            self._edit = dict(ctx="drip", i=i, pos=(x, y), start=(x, y), t0=h.drips[i].t)
            return
        oid = h.object_at(x, y)                     # le SVG sous la souris devient l'actif
        if oid and oid != h.active:
            h.set_active(oid)
            self._svg_update_info()
        cx, cy = np.mean(h.corners(), axis=0)
        v = np.array([x - cx, y - cy])
        self._edit = dict(mode=self.canvas.edit_mode, c=np.array([cx, cy]), v0=v,
                          rot0=self.session.svg_rotation, sx0=h.sx, sy0=h.sy,
                          rot=self.session.svg_rotation, scale=None, pos=(x, y),
                          start=(x, y), move=None)
        self.canvas.set_overlay(None)

    def _on_edit_move(self, x: float, y: float):
        if self._edit is None:
            return
        self._edit["pos"] = (x, y)
        if self._edit.get("ctx") in ("guide", "zone"):
            self._edit["pts"].append((x, y))
        if self._edit.get("ctx") == "zone":
            return self._zone_edit_move()
        if self._edit.get("ctx") == "mosaic":
            return self._mosaic_edit_move()
        if not self._edit_timer.isActive():
            self._edit_timer.start()

    def _edit_values(self):
        """Rotation / échelles correspondant à la position courante de la souris."""
        e, h = self._edit, self.session.hatcher
        v = np.array(e["pos"]) - e["c"]
        v0 = e["v0"]
        if e["mode"] == "move":
            d = np.array(e["pos"]) - np.array(e["start"])
            if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier:
                d[np.argmin(np.abs(d))] = 0.0              # horizontal ou vertical
            return e["rot0"], None, (float(d[0]), float(d[1]))
        if e["mode"] == "rotate":
            d = math.degrees(math.atan2(v[1], v[0]) - math.atan2(v0[1], v0[0]))
            rot = e["rot0"] + d
            if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier:
                rot = round(rot / 15.0) * 15.0
            return rot % 360.0, None, None
        n0 = float(np.hypot(*v0))
        if n0 < 1e-6:
            return e["rot0"], None, None
        if self.svg_lock.isChecked():
            f = max(float(np.hypot(*v)) / n0, 0.01)
            fx = fy = f
        else:
            # échelles dans le repère du dessin (tourné)
            t = math.radians(-e["rot0"])
            R = np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])
            a, a0 = R @ v, R @ v0
            fx = abs(a[0]) / abs(a0[0]) if abs(a0[0]) > 2 else 1.0
            fy = abs(a[1]) / abs(a0[1]) if abs(a0[1]) > 2 else 1.0
            fx, fy = max(fx, 0.01), max(fy, 0.01)
        return e["rot0"], (e["sx0"] * fx, e["sy0"] * fy), None

    def _edit_preview(self):
        e, h = self._edit, self.session.hatcher
        if e is None:
            return
        if e.get("ctx") == "image":
            return self._img_edit_preview()
        if e.get("ctx") == "stl":
            return self._stl_edit_preview()
        if e.get("ctx") == "art":
            return self._art_edit_preview()
        if e.get("ctx") == "drip":
            h = self.session.hatcher
            h.drips[e["i"]].t = h.drip_t_at(e["i"], *e["pos"])
            from .pipeline import pen_color
            self.canvas.show_drawing(h.preview_lines(),
                                     pen_color(self.session.pen_of("svg_contours")))
            return
        if e.get("ctx") == "guide":
            self._guide_redraw(e["pts"] if not self._guide_poly else
                               [*self._guide_poly, *e["pts"]])
            return
        if h is None:
            return
        rot, scale, move = self._edit_values()
        e["rot"], e["scale"] = rot, scale
        if move is not None:
            lines, corners = h.preview(translate=move)
        else:
            lines, corners = h.preview(rotation=rot, scale=scale)
        self.canvas.show_drawing(lines)
        # valeur affichée sur l'aperçu (pas dans le bandeau : sa hauteur changerait
        # et la feuille bougerait sous la souris)
        if move is not None:
            c = np.mean(corners, axis=0)
            label = f"X {c[0]:.1f}  Y {c[1]:.1f} mm"
        elif scale is None:
            label = f"{self._signed_angle(rot):.1f}°"
        else:
            w0, h0 = h.source_size
            label = f"{w0 * scale[0]:.1f} × {h0 * scale[1]:.1f} mm"
        self.canvas.set_edit_box(corners, label)

    def _on_edit_end(self, x: float, y: float):
        e = self._edit
        if e is None:
            return
        e["pos"] = (x, y)
        self._edit_timer.stop()
        if e.get("ctx") == "zone":
            return self._zone_edit_end()
        if e.get("ctx") == "mosaic":
            return self._mosaic_edit_end()
        if e.get("ctx") == "image":
            return self._img_edit_end()
        if e.get("ctx") == "stl":
            return self._stl_edit_end()
        if e.get("ctx") == "art":
            return self._art_edit_end()
        if e.get("ctx") == "drip":
            self._edit = None
            s = self.session
            h = s.hatcher
            h.drips[e["i"]].t = h.drip_t_at(e["i"], x, y)

            def work():
                h.refresh()
                return s._save_svgfill()
            self._run("Goutte déplacée", work, self._svg_show, need_image=False, quiet=True)
            return
        if e.get("ctx") == "guide":
            self._edit = None
            pts = e["pts"] + [(x, y)]
            moved_px = float(np.hypot(*(np.array((x, y)) - e["start"]))) * self.canvas._scale
            if moved_px < 6:
                # un clic : un sommet de plus pour le guide en segments
                self._guide_poly.append((x, y))
                self._guide_redraw(self._guide_poly)
                n = len(self._guide_poly)
                self.say(f"Guide en segments : {n} point{'s' if n > 1 else ''}. Cliquez les "
                         "points suivants ; double-clic ou Entrée pour terminer, Échap pour "
                         "annuler, ⌫ pour retirer le dernier point.")
                self._svg_update_info()
                return
            if self._guide_poly:                  # un glissé continue le guide en cours
                self._guide_poly += pts
                self._guide_redraw(self._guide_poly)
                return
            self._guide_commit(pts)
            return
        rot, scale, move = self._edit_values()
        self._edit = None
        h = self.session.hatcher
        if move is not None:
            if np.hypot(*move) < 1e-6:
                self._svg_show_selection()
                self._sync_edit_mode()
                return
            self._svg_transform(translate=move)
        elif scale is None:
            if abs(self._signed_angle(rot - e["rot0"])) < 1e-6:
                return
            self._svg_transform(rotation=rot)
        else:
            w0, h0 = h.source_size
            self._run("Transformation du SVG",
                      lambda: self.session.transform_svg(width_mm=w0 * scale[0],
                                                         height_mm=h0 * scale[1],
                                                         keep_ratio=False),
                      self._svg_show, need_image=False)

    def on_svg_open(self):
        path, _ = QFileDialog.getOpenFileName(self, "SVG à éditer", "", "Dessin SVG (*.svg)")
        if path:
            self.open_svg_file(path)

    def open_svg_file(self, path):
        self._run("Ouverture du SVG", lambda: self.session.open_svg(path), self._svg_show,
                  need_image=False)

    def on_svg_add(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "SVG à ajouter", "", "Dessin SVG (*.svg)")
        if paths:
            self.add_svg_files(paths)

    def add_svg_files(self, paths):
        paths = [str(p) for p in paths]

        def work():
            r = None
            for p in paths:
                r = self.session.add_svg(p)
            return r
        self._run("Ajout de SVG", work, self._svg_show, need_image=False)

    def on_svg_take(self, which: str):
        self.tabs.setCurrentIndex(self.sections.index(self.hatch_section))
        self._run(f"Reprise : {Session.EDITABLE[which].lower()}",
                  lambda: self.session.edit_result(which), self._svg_show, need_image=False)

    def on_svg_remove(self):
        h = self.session.hatcher
        if h is None or len(h.objects) < 2:
            return
        self._run("Retrait du SVG", self.session.remove_svg, self._svg_show, need_image=False)

    def on_svg_save_as(self):
        s = self.session
        if "svgfill" not in s.results:
            return
        r = s.results["svgfill"]
        path, _ = QFileDialog.getSaveFileName(self, "Enregistrer le SVG", str(r.svg_path),
                                              "Dessin SVG (*.svg)")
        if path:
            try:
                out = s.save_as("svgfill", path)
            except Exception as exc:  # noqa: BLE001
                self.say(f"Enregistrement impossible : {exc}")
                return
            self.say(f"SVG enregistré : {out}")

    def _fill_svg_list(self):
        h = self.session.hatcher
        self.svg_list.blockSignals(True)
        self.svg_list.clear()
        if h is not None:
            for o in h.objects:
                w, hh = o.dims_mm
                self.svg_list.addItem(f"{o.path.name}  ·  {w:.0f} × {hh:.0f} mm")
            self.svg_list.setCurrentRow([o.oid for o in h.objects].index(h.obj.oid))
        self.svg_list.blockSignals(False)

    def _on_svg_list(self, row: int):
        h = self.session.hatcher
        if h is None or not (0 <= row < len(h.objects)) or self._busy_now:
            return
        h.set_active(h.objects[row].oid)
        self._svg_update_info()
        self._sync_edit_mode()

    def _svg_position(self, x=None, y=None):
        h = self.session.hatcher
        if h is None:
            return
        cx, cy = h.page_center
        self._svg_transform(position=(cx if x is None else x, cy if y is None else y))

    def _svg_replace(self, attr=None, value=None):
        if attr is not None:
            setattr(self.session, attr, value)
        if self.session.hatcher is not None:
            self._run("Placement du SVG", self.session.place_svg, self._svg_show, need_image=False)

    def _on_canvas_click(self, x: float, y: float):
        h = self.session.hatcher
        if h is None or self._shown != "svgfill" or self._busy_now:
            return
        if self._svg_mode == "hatch":
            if h.toggle(x, y):
                self._svg_show_selection()
            else:
                self.say("Clic sur un trait ou hors de la feuille : aucune surface ici.")
            return
        if self._svg_mode == "border":
            return
        pid = h.toggle_polygon(x, y)
        if not pid:
            self.say("Aucune forme fermée ici (seuls les contours fermés sont des formes).")
            return
        if self._svg_mode == "shadow" and pid in h.poly_selection:
            sp = h.shadow_of(pid)                 # reprend les réglages de son ombre
            if sp is not None:
                self.session.shadow.distance, self.session.shadow.angle = sp.distance, sp.angle
                self.shadow_dist.set_value_silently(round(sp.distance * 10))
                self.shadow_angle.set_value_silently(round(sp.angle))
        self._svg_show_selection()

    # ---- modes d'édition
    def _set_svg_mode(self, mode: str):
        self._svg_mode = mode
        for m, b in self.svg_modes.items():
            b.setChecked(m == mode)
        for m, pg in self.svg_pages.items():
            pg.setVisible(m == mode)
        if mode != "hatch" and getattr(self, "_svg_tool", None) == "guide":
            self._set_svg_tool("select")
        if mode != "drips" and getattr(self, "_svg_tool", None) == "drip":
            self._set_svg_tool("select")
        self._svg_show_selection()
        if hasattr(self, "svg_guides_label"):
            self._svg_show_guides()

    def on_svg_drips(self):
        self._run("Gouttes d'eau", self.session.drip_selection, self._svg_show,
                  need_image=False)

    def on_svg_drips_reroll(self):
        self.session.drip.seed += 1
        self.on_svg_drips()

    def on_svg_undrip(self):
        self._run("Gouttes retirées", self.session.undrip_selection, self._svg_show,
                  need_image=False)

    def on_svg_poly_all(self):
        if self.session.hatcher is not None and not self._busy_now:
            self.session.hatcher.select_all_polygons()
            self._svg_show_selection()

    def on_svg_shadow_hatch(self, on: bool):
        self._run("Hachures de l'ombre" if on else "Ombre vidée",
                  lambda: self.session.hatch_shadows(on), self._svg_show, need_image=False)

    def on_svg_poly_clear(self):
        if self.session.hatcher is not None:
            self.session.hatcher.clear_poly_selection()
            self._svg_show_selection()

    def on_svg_union(self):
        self._run("Union des formes", self.session.union_selection, self._svg_show,
                  need_image=False)

    def on_svg_shadow(self):
        self._run("Ombre portée", self.session.shadow_selection, self._svg_show,
                  need_image=False)

    def on_svg_unshadow(self):
        self._run("Retrait de l'ombre", self.session.unshadow_selection, self._svg_show,
                  need_image=False)

    def _shadow_live(self):
        """Curseurs de l'ombre : mise à jour directe des formes choisies qui en ont une."""
        h = self.session.hatcher
        if h is None or self._svg_mode != "shadow":
            return
        if self._busy_now:
            self._shadow_timer.start()
            return
        polys = h.selected_polygons()
        if not h.shadowed(polys):
            return
        tag = ("ombre", tuple(sorted(polys)))         # un seul « Annuler » par réglage
        self._run("Ombre portée", lambda: self.session.shadow_selection(tag), self._svg_show,
                  need_image=False)

    def on_svg_border(self):
        self._run("Bordure", self.session.border_svg, self._svg_show, need_image=False)

    def on_svg_unborder(self):
        self._run("Retrait de la bordure", self.session.unborder_svg, self._svg_show,
                  need_image=False)

    def _border_live(self):
        """Réglages de la bordure : mise à jour directe si elle est déjà en place."""
        h = self.session.hatcher
        if h is None or h.border is None:
            return
        if self._busy_now:
            self._border_timer.start()
            return
        self._run("Bordure", lambda: self.session.border_svg(tag="bordure"), self._svg_show,
                  need_image=False)

    def on_svg_undo(self):
        h = self.session.hatcher
        if h is None or not h.can_undo or self._busy_now:
            return
        self._run("Annulation", self.session.undo_svg, self._svg_show, need_image=False)

    def on_svg_clear(self):
        if self.session.hatcher is not None:
            self.session.hatcher.clear_selection()
            self._svg_show_selection()

    def on_svg_reset(self):
        if self.session.hatcher is None or self._busy_now:
            return
        if not self._no_confirm_flag() and QMessageBox.question(
                self, "Reset de l'Édition SVG",
                "Effacer tout le contenu de l'Édition SVG (SVG ouverts, hachures, ombres, "
                "guides, bordure, historique) ?\nLes fichiers déjà enregistrés dans le "
                "projet sont conservés.") != QMessageBox.StandardButton.Yes:
            return
        self.session.reset_svg()
        self._edit = None
        self.canvas.set_overlay(None)
        self.canvas.set_guides(None)
        if self._shown == "svgfill":
            self._show_any()
        self._svg_update_info()
        self._update_actions()
        self.say("Édition SVG vidée.")

    def on_svg_poly_hatch(self, remove: bool):
        self._run("Retrait des hachures" if remove else "Hachures",
                  lambda: self.session.hatch_polygons(remove), self._svg_show, need_image=False)

    def on_svg_hatch(self):
        self._run("Hachures", self.session.hatch_selection, self._svg_show, need_image=False)

    def on_svg_unhatch(self):
        self._run("Retrait des hachures", self.session.unhatch_selection, self._svg_show,
                  need_image=False)

    # ------------------------------------------------------- onglet GCODE
    def _build_gcode_section(self, button, row):
        from . import gcode as GC
        sec = Section("GCODE")
        self.gcode_section = sec
        if not getattr(self, "_keep_gcode_settings", False):
            self._load_gcode_settings()
        g = self.session.gcode

        def changed():
            self._save_gcode_settings()
            if self.session.gcode_stats:
                self.gcode_report.setText("Réglages modifiés : regénérez le GCODE.")

        def gslider(label, lo, hi, attr, fmt, tip, factor=1, step=1):
            def setter(v, attr=attr):
                setattr(g, attr, v / factor if factor != 1 else v)
                changed()
            s = LabeledSlider(label, lo, hi, round(getattr(g, attr) * factor), setter, "",
                              fmt, tip)
            s.slider.setSingleStep(step)
            s.slider.setPageStep(step * 5)
            sec.add(s)
            return s

        def labeled(text, widget, tip=""):
            r = row(sec)
            lab = QLabel(text)
            lab.setFixedWidth(LABEL_W)
            lab.setProperty("rowLabel", True)
            r.addWidget(lab)
            r.addWidget(widget, 1)
            lab.setToolTip(tip)
            widget.setToolTip(tip)
            return widget

        sec.subtitle("Machine (GRBL Servo)")
        gslider("Vitesse tracé", 500, 5000, "draw_speed", lambda v: f"{v} mm/min",
                "Vitesse stylo baissé (F).", step=50)
        gslider("Vitesse à vide", 500, 5000, "travel_speed", lambda v: f"{v} mm/min",
                "Vitesse des déplacements stylo levé.", step=50)
        gslider("Pause stylo", 0, 1000, "pen_delay_ms", lambda v: f"{v} ms",
                "Temps laissé au servo pour baisser / lever le stylo (G4).", step=10)
        for attr, label, tip in (("pen_down", "Stylo baissé", "Commande qui baisse le stylo."),
                                 ("pen_up", "Stylo levé", "Commande qui lève le stylo.")):
            ed = QLineEdit(getattr(g, attr))
            ed.textChanged.connect(lambda t, attr=attr: (setattr(g, attr, t.strip() or
                                                                 getattr(GC.GcodeParams(), attr)),
                                                         changed()))
            labeled(label, ed, tip)
        box = QComboBox()
        for k, text in GC.ORIGINS.items():
            box.addItem(text, k)
        box.setCurrentIndex(max(0, box.findData(g.origin)))
        box.currentIndexChanged.connect(lambda i: (setattr(g, "origin", box.itemData(i)), changed()))
        labeled("Origine", box, "Où se trouve le zéro de la machine par rapport à la feuille.")
        for attr, label in (("offset_x", "Décalage X"), ("offset_y", "Décalage Y")):
            sp = QDoubleSpinBox()
            sp.setRange(-500, 500)
            sp.setDecimals(1)
            sp.setSuffix(" mm")
            sp.setValue(getattr(g, attr))
            sp.valueChanged.connect(lambda v, attr=attr: (setattr(g, attr, v), changed()))
            labeled(label, sp, "Position de la feuille par rapport à l'origine de la machine.")

        sec.subtitle("Optimisation du parcours")
        obox = QComboBox()
        for k, text in GC.OPTIMIZE.items():
            obox.addItem(text, k)
        obox.setCurrentIndex(max(0, obox.findData(g.optimize)))
        obox.currentIndexChanged.connect(lambda i: (setattr(g, "optimize", obox.itemData(i)),
                                                    changed()))
        labeled("Ordre", obox, "Réduit les déplacements stylo levé.")
        gslider("Simplification", 0, 20, "simplify", lambda v: f"{v / 100:.2f} mm",
                "Retire les points inutiles (écart maximal toléré).", factor=100)
        join = QCheckBox("Enchaîner les traits qui se touchent")
        join.setChecked(g.join_tolerance > 0)
        join.setToolTip("Pas de lever de stylo entre deux traits bout à bout.")
        join.toggled.connect(lambda on: (setattr(g, "join_tolerance", 0.05 if on else 0.0),
                                         changed()))
        sec.add(join)
        home = QCheckBox("Retour à l'origine à la fin")
        home.setChecked(g.return_home)
        home.toggled.connect(lambda on: (setattr(g, "return_home", on), changed()))
        sec.add(home)

        sec.subtitle("Changement de stylo (SVG hachuré)")
        pc = QCheckBox("Hachures d'abord, puis pause pour changer de stylo")
        pc.setChecked(g.pen_change)
        pc.setToolTip("Le SVG hachuré est tracé en deux passes : toutes les hachures (1er "
                      "stylo), une pause, puis tous les contours (2e stylo).")
        sec.add(pc)
        park = QComboBox()
        park.addItem("Tête ramenée à l'origine", "origin")
        park.addItem("Tête laissée sur place", "here")
        park.setCurrentIndex(max(0, park.findData(g.pen_change_park)))
        park.currentIndexChanged.connect(lambda i: (setattr(g, "pen_change_park",
                                                            park.itemData(i)), changed()))
        labeled("Position", park, "Où attend la tête pendant le changement de stylo.")
        pcmd = QLineEdit(g.pen_change_cmd)
        pcmd.textChanged.connect(lambda t: (setattr(g, "pen_change_cmd", t.strip() or "M0"),
                                            changed()))
        labeled("Pause", pcmd, "Commande de pause. M0 (GRBL) : la machine s'arrête jusqu'à "
                               "« Cycle Start » ou la commande ~ du logiciel d'envoi.")

        def pc_toggled(on):
            g.pen_change = on
            park.setEnabled(on)
            pcmd.setEnabled(on)
            changed()
        pc.toggled.connect(pc_toggled)
        park.setEnabled(g.pen_change)
        pcmd.setEnabled(g.pen_change)

        sec.subtitle("Fichiers à convertir")
        self.gcode_checks: dict[str, QCheckBox] = {}
        for key, label in self.session.GCODE_LABELS.items():
            cb = QCheckBox(label)
            cb.setChecked(True)
            cb.toggled.connect(lambda _on: self._update_actions())
            sec.add(cb)
            self.gcode_checks[key] = cb
        r = row(sec)
        self.gcode_btn = button(r, "Générer le GCODE", self.on_gcode,
                                "Écrit un .gcode à côté de chaque SVG coché, dans le dossier "
                                "de l'image.")
        self.gcode_svg_btn = button(r, "Depuis un SVG…", self.on_gcode_svg,
                                    "Convertir n'importe quel fichier SVG.", secondary=True)
        self.gcode_report = QLabel(objectName="path")
        self.gcode_report.setWordWrap(True)
        self.gcode_report.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        sec.add(self.gcode_report)

        sec.subtitle("Prévisualisation du GCODE")
        self.gc_files = QComboBox()
        self.gc_files.setAccessibleName("Fichier GCODE à prévisualiser")
        self.gc_files.currentIndexChanged.connect(self._on_gc_file)
        labeled("Fichier", self.gc_files, "Fichier GCODE affiché : il est relu tel que la "
                                          "machine l'exécutera.")
        r = row(sec)
        self.gc_open_btn = button(r, "Ouvrir un GCODE…", self.on_gcode_open,
                                  "Prévisualiser n'importe quel fichier GCODE.", secondary=True)
        self.gc_play = button(r, "▶ Lecture", self._gc_toggle_play,
                              "Simuler le tracé du début à la fin.")
        self.gc_speed = QComboBox()
        for f in (10, 50, 100, 300, 1000):
            self.gc_speed.addItem(f"× {f}", f)
        self.gc_speed.setCurrentIndex(2)
        labeled("Vitesse simul.", self.gc_speed, "Vitesse de la simulation par rapport à la "
                                                 "durée réelle estimée.")
        self.gc_slider = QSlider(Qt.Orientation.Horizontal)
        self.gc_slider.setRange(0, 1000)
        self.gc_slider.setValue(1000)
        self.gc_slider.setAccessibleName("Progression du tracé")
        self.gc_slider.valueChanged.connect(self._on_gc_progress)
        labeled("Progression", self.gc_slider, "Avancement du tracé (en temps).")
        self.gc_time = QLabel(objectName="path")
        sec.add(self.gc_time)
        self.travel_check = QCheckBox("Afficher les déplacements à vide (en rouge)")
        self.travel_check.setChecked(True)
        self.travel_check.toggled.connect(self._on_travel_check)
        sec.add(self.travel_check)
        self._gc_preview = None
        self._gc_timer = QTimer(self, interval=40)
        self._gc_timer.timeout.connect(self._gc_tick)
        self._gc_widgets = [self.gc_play, self.gc_slider, self.gc_speed]
        for w in self._gc_widgets:
            w.setEnabled(False)

    def _gcode_kind(self, kind: str) -> str:
        from .pipeline import VECTOR_KINDS
        return "vector" if kind in VECTOR_KINDS else kind

    def _load_gcode_settings(self):
        import dataclasses
        import json
        from . import gcode as GC
        raw = self._settings().value("gcode", "")
        if raw:
            try:
                data = json.loads(raw)
                names = {f.name for f in dataclasses.fields(GC.GcodeParams)}
                self.session.gcode = GC.GcodeParams(**{k: v for k, v in data.items()
                                                       if k in names})
            except (ValueError, TypeError):
                pass

    def _save_gcode_settings(self):
        import dataclasses
        import json
        self._settings().setValue("gcode", json.dumps(dataclasses.asdict(self.session.gcode)))

    # ---- prévisualisation du GCODE
    def _on_travel_check(self, on: bool):
        self.canvas.set_gcode_travel(on)
        self._show_travels()

    def _set_gc_files(self, paths, select=None):
        self.gc_files.blockSignals(True)
        known = {self.gc_files.itemData(i) for i in range(self.gc_files.count())}
        for path in paths:
            if str(path) not in known:
                self.gc_files.addItem(Path(path).name, str(path))
        self.gc_files.blockSignals(False)
        if select is not None:
            i = self.gc_files.findData(str(select))
            if i == self.gc_files.currentIndex():
                self._on_gc_file(i)
            else:
                self.gc_files.setCurrentIndex(i)

    def _on_gc_file(self, i: int):
        path = self.gc_files.itemData(i)
        if path:
            self.preview_gcode(path)

    def preview_gcode(self, path):
        """Relit un fichier GCODE et l'affiche dans l'aperçu."""
        from . import gcode as GC
        from .layout import paper_size
        try:
            pv = GC.read_preview(path, self.session.gcode, self.session.page_mm)
        except OSError as exc:
            self.say(f"Impossible de lire {path} : {exc}")
            return
        if not len(pv):
            self.say(f"{Path(path).name} : aucun mouvement trouvé.")
            return
        self._gc_stop()
        self._gc_preview = pv
        # l'aperçu du GCODE ne s'affiche que dans son onglet (le calcul a pu finir
        # alors qu'on était passé à un autre onglet) ; il y sera retrouvé
        if self.sections[self.tabs.currentIndex()] is self.gcode_section:
            if self._shown != "gcode":
                self._before_gc = self._shown     # à réafficher en quittant l'onglet GCODE
            self._shown = "gcode"
            if tuple(pv.page_mm) != tuple(self.canvas._paper):
                self.canvas.set_paper(tuple(pv.page_mm), f"GCODE — {pv.page_mm[0]:g} × "
                                                         f"{pv.page_mm[1]:g} mm")
            self.canvas.show_gcode(pv, self.travel_check.isChecked())
        self._update_actions()
        for w in self._gc_widgets:
            w.setEnabled(True)
        self.gc_slider.blockSignals(True)
        self.gc_slider.setValue(1000)
        self.gc_slider.blockSignals(False)
        self._update_gc_time(len(pv))
        m, sec = divmod(int(pv.seconds), 60)
        extra = f" · {pv.unknown} ligne(s) ignorée(s)" if pv.unknown else ""
        if pv.pauses:
            extra += f" · {len(pv.pauses)} changement(s) de stylo"
        self.say(f"GCODE {Path(path).name} : {pv.lines} lignes, {len(pv)} mouvements, "
                 f"{pv.pen_lifts} levers de stylo · tracé {pv.draw_mm / 1000:.1f} m · "
                 f"à vide {pv.travel_mm / 1000:.2f} m · {m} min {sec:02d} s{extra}")

    def _fmt_time(self, t: float) -> str:
        m, sec = divmod(int(round(t)), 60)
        h, m = divmod(m, 60)
        return f"{h}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"

    def _update_gc_time(self, k: int):
        pv = self._gc_preview
        if pv is None or not len(pv):
            self.gc_time.setText("")
            return
        t = float(pv.t_end[k - 1]) if k > 0 else 0.0
        text = (f"{self._fmt_time(t)} / {self._fmt_time(pv.seconds)} · "
                f"{k} / {len(pv)} mouvements")
        for n, (idx, tp) in enumerate(pv.pauses, start=1):
            state = "faite" if k > idx else "à venir"
            text += f"\nChangement de stylo n° {n} à {self._fmt_time(tp)} ({state})"
        if pv.pauses:
            text += "\nCouleurs : bleu = 1er stylo (hachures), noir = 2e stylo (contours)"
        self.gc_time.setText(text)

    def _on_gc_progress(self, v: int):
        pv = self._gc_preview
        if pv is None or not len(pv) or not self.canvas.gcode_active:
            return
        k = int(np.searchsorted(pv.t_end, v / 1000 * pv.seconds, side="right"))
        if v >= 1000:
            k = len(pv)
        self.canvas.set_gcode_progress(k)
        self._update_gc_time(k)

    def _gc_toggle_play(self):
        if self._gc_timer.isActive():
            self._gc_stop()
            return
        if self._gc_preview is None:
            return
        if not self.canvas.gcode_active:
            self._redisplay_gcode()
        if self.gc_slider.value() >= 1000:
            self.gc_slider.setValue(0)
        self._gc_pos = float(self.gc_slider.value())     # reprend là où est le curseur
        self._gc_clock = time.monotonic()
        self._gc_timer.start()
        self.gc_play.setText("⏸ Pause")

    def _gc_stop(self):
        self._gc_timer.stop()
        self.gc_play.setText("▶ Lecture")

    def _gc_tick(self):
        pv = self._gc_preview
        if pv is None or not self.canvas.gcode_active or pv.seconds <= 0:
            self._gc_stop()
            return
        now = time.monotonic()
        dt, self._gc_clock = now - self._gc_clock, now
        step = dt * self.gc_speed.currentData() / pv.seconds * 1000
        self._gc_pos = min(1000.0, self._gc_pos + step)
        self.gc_slider.setValue(int(self._gc_pos))
        if self._gc_pos >= 1000:
            self._gc_stop()

    def on_gcode_open(self):
        path, _ = QFileDialog.getOpenFileName(self, "Fichier GCODE à prévisualiser",
                                              str(self.session.output_dir),
                                              "GCODE (*.gcode *.nc *.ngc *.gc *.tap);;Tous (*)")
        if path:
            self._set_gc_files([path], select=path)

    def _show_travels(self):
        # les trajets du GCODE ne sont montrés que dans l'onglet GCODE
        on_tab = hasattr(self, "gcode_section") and \
            self.sections[self.tabs.currentIndex()] is self.gcode_section
        st = self.session.gcode_stats.get(self._shown) if self._shown and on_tab else None
        self.canvas.set_travels(st.travels if st and self.travel_check.isChecked() else None)

    def on_gcode(self):
        s = self.session
        kinds = [k for k in s.gcode_candidates()
                 if self.gcode_checks[self._gcode_kind(k)].isChecked()]

        def done(results):
            lines = []
            for k, path, st in results:
                lines.append(f"• {path.name} : {st.summary()}")
            skipped = set(kinds) - {k for k, _, _ in results}
            for k in skipped:
                lines.append(f"• {s.GCODE_LABELS[self._gcode_kind(k)]} : rien à tracer.")
            self.gcode_report.setText("\n".join(lines))
            if results:
                kinds_done = [k for k, _, _ in results]
                pick = self._shown if self._shown in kinds_done else \
                    ("merge" if "merge" in kinds_done else kinds_done[0])
                self._set_gc_files([p for _, p, _ in results],
                                   select=dict((k, p) for k, p, _ in results)[pick])
        self._run("Génération du GCODE", lambda: s.make_gcode(kinds), done, need_image=False)

    def on_gcode_svg(self):
        path, _ = QFileDialog.getOpenFileName(self, "SVG à convertir en GCODE",
                                              str(self.session.output_dir), "Dessin SVG (*.svg)")
        if not path:
            return

        def done(res):
            out, st = res
            self.gcode_report.setText(f"• {out.name} : {st.summary()}")
            self._set_gc_files([out], select=out)
        self._run("Génération du GCODE", lambda: self.session.gcode_from_svg(path), done,
                  need_image=False)

    # ------------------------------------------------------- largeur du panneau
    def _settings(self):
        from PySide6.QtCore import QSettings
        return QSettings("EATYone", "AssistantArtistique")

    def set_panel_width(self, width: int):
        width = int(min(max(width, PANEL_MIN), PANEL_MAX))
        total = max(self.splitter.width(), width + 450)
        self.splitter.setSizes([width, total - width])

    def _restore_panel_width(self):
        try:
            width = int(self._settings().value("panel_width", PANEL_W))
        except (TypeError, ValueError):
            width = PANEL_W
        self.set_panel_width(width)

    def _fit_row_labels(self):
        """Les libellés des réglages s'élargissent avec le panneau (noms longs lisibles)."""
        width = int(min(max(LABEL_W, self.panel_scroll.viewport().width() * 0.36), LABEL_MAX))
        if getattr(self, "_label_w", None) == width:
            return
        self._label_w = width
        for lab in self.panel_scroll.widget().findChildren(QLabel):
            if lab.property("rowLabel"):
                lab.setFixedWidth(width)

    def eventFilter(self, obj, event):
        try:
            return self._event_filter(obj, event)
        except RuntimeError:            # widget déjà détruit (fermeture, nouveau projet)
            return False

    def _event_filter(self, obj, event):
        if obj is self.panel_scroll.viewport() and event.type() == QEvent.Type.Resize:
            self._fit_row_labels()
        elif (obj is self.splitter.handle(1)
              and event.type() == QEvent.Type.MouseButtonDblClick):
            self.set_panel_width(PANEL_W)
            return True
        return super().eventFilter(obj, event)

    def closeEvent(self, event):
        if not self._confirm_discard():
            event.ignore()
            return
        self._settings().setValue("panel_width", self.splitter.sizes()[0])
        super().closeEvent(event)

    def _build_menus(self):
        """Barre de menus (en haut de l'écran sur Mac)."""
        def act(menu, text, slot, keys=None):
            a = QAction(text, self)
            if keys is not None:
                a.setShortcut(keys)
            a.triggered.connect(slot)
            menu.addAction(a)
            return a

        m = self.menuBar().addMenu("Fichier")
        act(m, "Nouveau projet", self.on_project_new, QKeySequence.StandardKey.New)
        act(m, "Ouvrir une image…", self.on_open, QKeySequence.StandardKey.Open)
        act(m, "Ouvrir un projet…", self.on_project_open, QKeySequence("Ctrl+Shift+O"))
        m.addSeparator()
        act(m, "Enregistrer le projet", self.on_project_save, QKeySequence.StandardKey.Save)
        act(m, "Enregistrer le projet sous…", self.on_project_save_as,
            QKeySequence.StandardKey.SaveAs)
        m.addSeparator()
        act(m, "Exporter les SVG…", self.on_export_svgs)
        act(m, "Exporter les GCODE…", self.on_export_gcodes)
        self.save_action = act(m, "Exporter l'aperçu sous…", self.on_save_as,
                               QKeySequence("Ctrl+Alt+S"))
        m.addSeparator()
        act(m, "Afficher les fichiers", self.on_show_files)
        m.addSeparator()
        quit_action = act(m, "Quitter", self.close, QKeySequence.StandardKey.Quit)
        quit_action.setMenuRole(QAction.MenuRole.QuitRole)

        e = self.menuBar().addMenu("Édition")
        act(e, "Annuler la dernière modification du SVG", self.on_svg_undo,
            QKeySequence.StandardKey.Undo)
        v = self.menuBar().addMenu("Affichage")
        act(v, "Basculer portrait / paysage", self.on_toggle_orientation, QKeySequence("Ctrl+L"))
        v.addSeparator()
        act(v, "Zoom avant", lambda: self.canvas.zoom_by(1.25), QKeySequence.StandardKey.ZoomIn)
        act(v, "Zoom arrière", lambda: self.canvas.zoom_by(0.8), QKeySequence.StandardKey.ZoomOut)
        act(v, "Vue d'ensemble", self.canvas.fit, QKeySequence("Ctrl+0"))
        act(v, "Largeur du panneau par défaut", lambda: self.set_panel_width(PANEL_W))
        QShortcut(QKeySequence("Ctrl+="), self, activated=lambda: self.canvas.zoom_by(1.25))
        v.addSeparator()
        for i, sec in enumerate(self.sections, start=1):
            act(v, f"Onglet {sec.title}", lambda _=False, i=i: self.tabs.setCurrentIndex(i - 1),
                QKeySequence(f"Ctrl+{i}"))
        v.addSeparator()
        lm = v.addMenu("Langue")
        self.lang_actions = {}
        group = QActionGroup(self)
        for code, name in i18n.LANGS.items():
            a = QAction(name, self, checkable=True)
            a.setProperty("_i18n_src", name)            # « Français » / « English » : jamais traduits
            a.setChecked(code == i18n.lang())
            a.triggered.connect(lambda _=False, c=code: self.set_language(c))
            group.addAction(a)
            lm.addAction(a)
            self.lang_actions[code] = a

    def set_language(self, code: str):
        """Change la langue de l'interface tout de suite, et la mémorise."""
        i18n.set_lang(code)
        settings().setValue("lang", i18n.lang())
        for c, a in getattr(self, "lang_actions", {}).items():
            a.setChecked(c == i18n.lang())
        i18n.retranslate(self)
        self._update_actions()
        self._update_project_label()
        self.say("Interface en français." if i18n.lang() == "fr" else "Interface in English.")

    # ------------------------------------------------------------ helpers
    def say(self, text: str):
        print(text)
        self.feedback.setText(text)

    def _busy(self, busy: bool):
        self._busy_now = busy
        self._update_actions()
        if busy:
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        else:
            QApplication.restoreOverrideCursor()

    def _run(self, label: str, fn: Callable[[], object], on_done: Callable[[object], None],
             need_image: bool = True, quiet: bool = False):
        if need_image and self.session.image is None and not self.session.results:
            self.say("Chargez d'abord une image.")
            return
        if not quiet:
            self.say(f"{label}…")
        self._busy(True)
        task = _Task(fn)
        self._tasks.add(task)

        def finished(result):
            self._tasks.discard(task)
            self._busy(False)
            on_done(result)

        def failed(msg):
            self._tasks.discard(task)
            self._busy(False)
            self.say(f"Erreur : {msg}")

        task.signals.done.connect(finished)
        task.signals.failed.connect(failed)
        self.pool.start(task)

    def _update_actions(self):
        """Active seulement les boutons utilisables maintenant."""
        s = self.session
        self._mark_vect_types()
        free = not self._busy_now
        has_img = s.image is not None
        for b in self.buttons:
            b.setEnabled(free)
        if hasattr(self, "zone_label") and free:
            self._update_zone_ui()
        self.open_btn.setEnabled(free)
        if hasattr(self, "_art_history"):
            self._update_art_nav()
        for b in (self.filter_btn, self.reset_btn, self.outline_btn,
                  self.spiral_btn, self.lines_btn, self.stipple_btn, self.cutout_btn,
                  self.sketch_btn, self.stream_btn):
            b.setEnabled(free and has_img)
        has_mask = s.cutout_raw is not None
        self.cut_enable.setEnabled(free and has_mask)
        self.cut_enable.blockSignals(True)
        self.cut_enable.setChecked(has_mask and s.params.cutout_enabled)
        self.cut_enable.blockSignals(False)
        for w in self.cut_widgets:
            w.setEnabled(has_mask)
        from . import generators as G
        from .pipeline import LAYER_LABELS
        vec = s.last_vector
        self.layer_status["vector"].setText(f"✓ {LAYER_LABELS[vec]}" if vec else
                                            "— aucune (onglet Vectorisation)")
        if "art" in s.results:
            self.layer_status["art"].setText(f"✓ {G.GENERATORS[s.art_kind].label}")
        else:
            self.layer_status["art"].setText("— aucune (onglet Création)")
        h = s.hatcher
        if "svgfill" in s.results and h is not None:
            n = len(h.objects)
            self.layer_status["svg"].setText(f"✓ {h.path.name}" if n == 1 else f"✓ {n} SVG")
        else:
            self.layer_status["svg"].setText("— aucun (onglet Édition SVG)")
        avail = set(s.merge_available())
        for k, cb in self.layer_checks.items():
            cb.setEnabled(free)
        ready = [k for k in self._merge_included() if k in avail]
        self.merge_btn.setEnabled(free and len(ready) >= 2
                                  and len(ready) == len(self._merge_included()))
        available = {self._gcode_kind(k) for k in s.gcode_candidates()}
        n_gc = 0
        for key, cb in self.gcode_checks.items():
            cb.setEnabled(free and key in available)
            n_gc += key in available and cb.isChecked()
        self.gcode_btn.setEnabled(free and n_gc > 0)
        self.gcode_svg_btn.setEnabled(free)
        if hasattr(self, "img_frame_widgets"):
            self._img_update_fields()
        if hasattr(self, "stl_widgets"):
            self._stl_update_fields()
        if hasattr(self, "mix_list"):
            self._mix_update()
        self._sync_pen_combos()
        if hasattr(self, "art_place_widgets"):
            self._art_update_fields()
        if hasattr(self, "img_export_btn"):
            self.img_export_btn.setEnabled(not self._busy_now and self.session.image is not None)
        if hasattr(self, "svg_take_btns"):
            can = set(s.editable_results())
            for k, b in self.svg_take_btns.items():
                b.setEnabled(free and k in can)
        if hasattr(self, "svg_info"):
            self._svg_update_info()
        can_save = free and ((has_img and self._shown in ("image", "filtered"))
                             or self._shown in s.results)
        self.save_btn.setEnabled(can_save)
        if hasattr(self, "save_action"):
            self.save_action.setEnabled(can_save)
        self.paper_box.setEnabled(free)
        for bs in getattr(self, "orient_btns", {}).values():
            for b in bs:
                b.setEnabled(free)
        if hasattr(self, "export_svg_btn"):
            self.export_svg_btn.setEnabled(free and bool(s.results))
            self.export_gcode_btn.setEnabled(free and bool(s.gcode_candidates()))
            self.project_save_btn.setEnabled(free)
        self._sync_edit_mode()

    def _update_output_label(self):
        self._update_project_label()

    def _update_paper_label(self):
        p = self.session.params
        w, h = self.session.page_mm
        text = f"{p.paper} {i18n.tr(ORIENTATIONS[p.orientation]).lower()} — {w:g} × {h:g} mm"
        shown = self.session.results.get(self._shown) if self._shown else None
        lay = shown.layout if shown is not None else \
            (self.session.layout() if self.session.image is not None else None)
        if lay is not None and (lay.width_mm, lay.height_mm) == (w, h) and self._shown not in ("merge", "svgfill"):
            _, _, iw, ih = lay.image_rect_mm
            text += i18n.tr(f"   (dessin {iw:.0f} × {ih:.0f} mm)")
        self.canvas.set_paper((w, h), text)
        self.canvas.set_reach(self.session.work_area())

    def _show_image(self, img: np.ndarray, which: str):
        if hasattr(self, "_gc_timer"):
            self._gc_stop()
        self._shown = which
        self._update_actions()
        self._update_paper_label()
        self.canvas.show_image(img, self.session.layout().image_rect_mm)

    def _show_result(self, what: str, r: Result):
        if hasattr(self, "_gc_timer"):
            self._gc_stop()
        self._shown = r.kind
        self._update_actions()
        self._update_paper_label()
        from .pipeline import pen_color
        layers = self.session.pen_layers(r.kind, r.drawing_mm)
        if len(layers) > 1:
            drawing = [p for _n, d in layers for p in d]
            colors = [pen_color(n) for n, d in layers for _p in d]
            self.canvas.show_drawing(drawing, colors)
        else:
            self.canvas.show_drawing(r.drawing_mm, pen_color(layers[0][0]) if layers else None)
        self._show_travels()
        self._sync_edit_mode()
        msg = (f"{what} ({r.layout.paper} {ORIENTATIONS[r.layout.orientation].lower()}) : "
               f"{len(r.drawing)} tracés, "
               f"{point_count(r.drawing)} points\n→ {r.svg_path}")
        cut = self.session.results.get("art_cut")
        if r.kind == "merge" and cut is not None:
            msg += f"\n→ {cut.svg_path}"
        self.say(msg)

    # ------------------------------------------------------------ actions
    def open_path(self, path: str | Path):
        """Ouvre un fichier selon son type : projet, SVG à éditer ou image."""
        ext = Path(path).suffix.lower()
        if ext in PROJECT_EXTS:
            self.open_project(path)
        elif ext == ".stl":
            self.open_stl_file(path)
        elif ext == ".svg" and self.sections[self.tabs.currentIndex()] is self.stl_section:
            self.open_svg_extrude(path)             # dans l'onglet 3D : extrusion
        elif ext == ".svg":
            on_tab = self.sections[self.tabs.currentIndex()] is self.hatch_section
            self.tabs.setCurrentIndex(self.sections.index(self.hatch_section))
            if on_tab and self.session.hatcher is not None:
                self.add_svg_files([path])          # document ouvert : on ajoute
            else:
                self.open_svg_file(str(path))
        else:
            self.load(path)

    def load(self, path: str | Path):
        try:
            img = self.session.open_image(path)
        except Exception as exc:  # noqa: BLE001
            self.say(f"Impossible d'ouvrir {path} : {exc}")
            return
        self.canvas.fit()
        self._update_output_label()
        self.tabs.setCurrentIndex(self.sections.index(self.image_section))
        self._show_image(self.session.adjusted_image(), "image")
        self.say(f"{path} chargée ({img.shape[1]}×{img.shape[0]})")

    def on_open(self):
        path, _ = QFileDialog.getOpenFileName(self, "Ouvrir une image", "", IMAGE_FILTER)
        if not path:
            return
        self.load(path)

    def on_save_as(self):
        """Enregistre ce qui est affiché : un tracé (SVG) ou l'image."""
        s = self.session
        if self._shown in s.results:
            default = s.svg_path_for(self._shown)
            path, _ = QFileDialog.getSaveFileName(
                self, "Enregistrer le tracé sous", str(default), "Dessin SVG (*.svg)")
            if not path:
                return
            self.say(f"Enregistré : {s.save_as(self._shown, path)}")
        elif s.image is not None:
            suffix = "filtre" if self._shown == "filtered" else "image"
            default = s.project_dir / f"{s.project_name}_{suffix}.png"
            path, _ = QFileDialog.getSaveFileName(
                self, "Enregistrer l'image sous", str(default), "Image PNG (*.png);;JPEG (*.jpg)")
            if not path:
                return
            saved = s.save_image_as(path, filtered=self._shown == "filtered")
            self.say(f"Image enregistrée : {saved}")

    def on_choose_output(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier de sortie", str(self.session.output_dir))
        if d:
            self.session.output_dir = Path(d)
            self._update_output_label()
            self.say(f"Les fichiers seront enregistrés dans {d}")

    def _orientation_buttons(self, lay: QHBoxLayout, compact: bool = False):
        """Boutons Portrait / Paysage (onglet Fichiers et barre de l'aperçu,
        synchronisés)."""
        for key, text in ORIENTATIONS.items():
            b = QPushButton(("▯ " if key == "portrait" else "▭ ") + text, objectName="secondary")
            b.setCheckable(True)
            b.setChecked(self.session.params.orientation == key)
            b.setToolTip(f"Feuille en {text.lower()} (⌘L pour basculer). Toutes les sorties "
                         "suivent : vectorisation, création, assemblage, SVG édité, GCODE.")
            if compact:
                b.setFixedWidth(110)
            b.clicked.connect(lambda _=False, k=key: self.on_orientation(k))
            lay.addWidget(b, 0 if compact else 1)
            self.orient_btns[key].append(b)

    def _sync_orientation_buttons(self):
        cur = self.session.params.orientation
        for key, bs in self.orient_btns.items():
            for b in bs:
                b.setChecked(key == cur)

    def on_toggle_orientation(self):
        cur = self.session.params.orientation
        self.on_orientation("landscape" if cur == "portrait" else "portrait")

    def on_orientation(self, orientation: str):
        s = self.session
        if self._busy_now or orientation == s.params.orientation:
            self._sync_orientation_buttons()
            return
        if hasattr(self, "_gc_timer"):
            self._gc_stop()
        shown = self._shown
        label = ORIENTATIONS[orientation].lower()

        def refresh(results):
            self._sync_orientation_buttons()
            self.canvas.fit()
            by_kind = {r.kind: r for r in results}
            if shown == "image" and s.image is not None:
                self._show_image(s.adjusted_image(), "image")
            elif shown == "filtered" and s.filtered is not None:
                self._show_image(s.filtered, "filtered")
            elif shown == "svgfill" and "svgfill" in by_kind:
                self._svg_show(by_kind["svgfill"])
            elif shown in by_kind:
                self._show_result(f"Feuille en {label}", by_kind[shown])
            else:
                self._update_paper_label()
            if results:
                self.say(f"Feuille en {label} : {len(results)} fichier(s) réécrit(s).")

        if not s.results:
            s.set_orientation(orientation)        # rien à recalculer : immédiat
            refresh([])
            return
        self._sync_orientation_buttons()
        self._run(f"Passage en {label}", lambda: s.set_orientation(orientation), refresh,
                  need_image=False)

    def on_paper(self, paper: str):
        s = self.session
        if not paper:
            return
        s.params.paper = paper
        if s.image is None and not s.results:
            self._update_paper_label()
            return
        if s.image is None:
            pass
        elif self._shown == "image":
            self._show_image(s.adjusted_image(), "image")
        elif self._shown == "filtered" and s.filtered is not None:
            self._show_image(s.filtered, "filtered")
        if not s.results:
            return
        shown = self._shown

        def done(results):
            by_kind = {r.kind: r for r in results}
            if shown in by_kind:
                self._show_result("Format changé", by_kind[shown])
            else:
                self._update_paper_label()
                self.say(f"Fichiers réécrits au format {paper}.")

        self._run(f"Réécriture des fichiers en {paper}", s.reexport, done)

    def on_work_area(self, **kw):
        s = self.session
        for k, v in kw.items():
            QSettings("EATYone", "AssistantArtistique").setValue(f"work_{k}", float(v))
        if not s.results and s.hatcher is None:
            s.set_work_area(**kw)
            self._update_paper_label()
            return
        shown = self._shown

        def done(results):
            by_kind = {r.kind: r for r in results}
            if shown in by_kind:
                self._show_result("Surface de travail", by_kind[shown])
            elif shown == "image" and s.image is not None:
                self._show_image(s.adjusted_image(), "image")
            self._update_paper_label()
            self._update_actions()
            self.say("Dessins replacés dans la surface de travail.")
        self._run("Placement dans la surface de travail", lambda: s.set_work_area(**kw), done,
                  need_image=False)

    def on_filter(self):
        self._run("Filtrage", self.session.apply_filter,
                  lambda img: self._show_image(img, "filtered"))

    def on_reset(self):
        if self.session.image is None:
            return
        self._show_image(self.session.reset(), "image")
        for attr, sl in self.adjust_sliders.items():
            sl.set_value_silently(0)
        self._update_actions()
        self.say("Image d'origine : filtre, lumière et fond blanc remis à zéro "
                 "(le détourage reste disponible via « Fond blanc »).")

    def on_outline(self):
        self._run("Contour", self.session.make_outline,
                  lambda r: self._show_result("Contour", r))

    def on_spiral(self):
        self._run("Spirale", self.session.make_spiral,
                  lambda r: self._show_result("Spirale", r))

    def on_lines(self):
        self._run("Lignes", self.session.make_lines,
                  lambda r: self._show_result("Lignes", r))

    def on_cutout(self):
        """Bouton Détourer. Avec l'IA, propose de télécharger le modèle (une fois)."""
        s = self.session
        if s.image is None:
            return
        steps = []
        if s.params.cutout_method == "ai":
            if not cutout.ai_available():
                self.say("Le moteur IA (onnxruntime) n'est pas installé : utilisez GrabCut, "
                         "ou installez-le avec « pip install onnxruntime ».")
                return
            if cutout.find_model() is None:
                ok = QMessageBox.question(
                    self, "Modèle de détourage",
                    "Le détourage par IA utilise un modèle de 43 Mo, à télécharger une "
                    f"seule fois dans :\n{cutout.user_model_dir()}\n\nLe télécharger maintenant ?")
                if ok != QMessageBox.StandardButton.Yes:
                    return
                steps.append(cutout.download_model)
        steps.append(s.compute_cutout)

        def work():
            for fn in steps:
                fn()
            return s.adjusted_image()

        def done(img):
            self._show_image(img, "image")
            self.say(f"Détourage ({'IA' if s.params.cutout_method == 'ai' else 'GrabCut'}) : "
                     f"sujet = {s.cutout_alpha().mean() * 100:.0f} % de l'image. Ajustez Seuil / "
                     "Marge sujet si besoin.")
        label = "Téléchargement du modèle puis détourage" if len(steps) > 1 else "Détourage"
        self._run(label, work, done)

    def _on_cut_enable(self, on: bool):
        self.session.params.cutout_enabled = on
        self._refresh_preview()

    # ------------------------------------------------------- création (onglet Création)
    def _art_widgets_from_params(self):
        """Met les contrôles du générateur courant à jour d'après la session."""
        kind = self.session.art_kind
        prm = self.session.art_params
        self._art_loading = True
        try:
            for (k, attr), w in self.art_widgets.items():
                if k != kind:
                    continue
                val = getattr(prm, attr)
                if isinstance(w, LabeledSlider):
                    w.set_value_silently(round(val * w._factor))
                    continue
                w.blockSignals(True)
                if isinstance(w, QCheckBox):
                    w.setChecked(bool(val))
                elif isinstance(w, QComboBox):
                    w.setCurrentIndex(max(0, w.findData(val)))
                elif isinstance(w, QSpinBox):
                    w.setValue(int(val))
                w.blockSignals(False)
            if kind == "radial":
                for attr, ed in self.art_formulas.items():
                    ed.blockSignals(True)
                    ed.setText(getattr(prm, attr))
                    ed.setStyleSheet("")
                    ed.blockSignals(False)
        finally:
            self._art_loading = False
        self._update_art_enabled()

    def _on_art_kind(self, i: int, regenerate: bool = True):
        from . import generators as G
        kind = self.art_kind_box.itemData(i)
        self.session.art_kind = kind
        self.art_stack.setCurrentIndex(self.art_pages[kind])
        self.art_preset.blockSignals(True)
        self.art_preset.clear()
        self.art_preset.addItem("— choisir un modèle —", None)
        for name in G.GENERATORS[kind].presets:
            self.art_preset.addItem(name, name)
        self.art_preset.blockSignals(False)
        self._art_widgets_from_params()
        if regenerate:
            self._art_live(force=True)

    def _set_art(self, kind: str, prm, remember: bool = True):
        import dataclasses
        self.session.set_art(kind, dataclasses.replace(prm))
        if self.art_kind_box.currentData() != kind:
            self.art_kind_box.blockSignals(True)
            self.art_kind_box.setCurrentIndex(self.art_kind_box.findData(kind))
            self.art_kind_box.blockSignals(False)
            self._on_art_kind(self.art_kind_box.currentIndex(), regenerate=False)
        self._art_widgets_from_params()
        if remember:
            self._remember_art()
        self._art_live(force=True)

    def _remember_art(self):
        import dataclasses
        snap = (self.session.art_kind, dataclasses.replace(self.session.art_params))
        if self._art_pos >= 0 and self._art_history[self._art_pos] == snap:
            return
        del self._art_history[self._art_pos + 1:]
        self._art_history.append(snap)
        self._art_pos = len(self._art_history) - 1
        self._update_art_nav()

    def _update_art_nav(self):
        free = not self._busy_now
        self.art_prev.setEnabled(free and self._art_pos > 0)
        self.art_next.setEnabled(free and 0 <= self._art_pos < len(self._art_history) - 1)

    def _art_step(self, d: int):
        k = self._art_pos + d
        if 0 <= k < len(self._art_history):
            self._art_pos = k
            self._set_art(*self._art_history[k], remember=False)
            self._update_art_nav()

    def _on_art_preset(self, i: int):
        from . import generators as G
        name = self.art_preset.itemData(i)
        if name:
            kind = self.session.art_kind
            prm = G.preset(kind, name)
            if kind == "radial" and self.session.art.custom_path:
                # garder la forme personnalisée chargée
                prm.custom_path = self.session.art.custom_path
                prm.custom_name = self.session.art.custom_name
            self._set_art(kind, prm)
            self.say(f"Modèle « {name} ». Modifiez les réglages : l'aperçu suit en direct.")

    def _on_art_surprise(self):
        import random
        from . import generators as G
        kind = self.session.art_kind
        self._set_art(kind, G.surprise(kind, random.randrange(1 << 30)))

    def _on_art_formula(self, attr: str, text: str):
        ed = self.art_formulas[attr]
        try:
            art.compile_formula(text)
        except art.FormulaError as exc:
            ed.setStyleSheet("border: 1px solid rgb(200,40,40); background: rgb(255,240,240);")
            ed.setToolTip(f"Erreur : {exc}")
            self.say(f"Formule « {ed.accessibleName()} » : {exc}")
            return
        ed.setStyleSheet("")
        setattr(self.session.art, attr, text)
        if not self._art_loading:
            self._art_timer.start()

    def _art_live(self, force: bool = False):
        """Aperçu en direct : régénère si la création est affichée (ou si forcé)."""
        if not force and self._shown != "art":
            return
        if self._busy_now:
            self._art_timer.start()
            return
        try:
            r = self.session.make_art()
        except (art.FormulaError, RuntimeError, ValueError) as exc:
            self.say(f"Création : {exc}")
            return
        self._show_result("Création", r)

    def on_art(self):
        self._remember_art()
        self._run("Création", self.session.make_art,
                  lambda r: self._show_result("Création", r), need_image=False)

    def on_art_custom(self):
        path, _ = QFileDialog.getOpenFileName(self, "Forme personnalisée", "",
                                              "Dessin SVG (*.svg)")
        if not path:
            return
        try:
            d, n = art.load_custom_svg(path)
        except Exception as exc:  # noqa: BLE001
            self.say(f"Impossible d'utiliser ce SVG : {exc}")
            return
        a = self.session.art
        a.custom_path, a.custom_name, a.shape_source = d, Path(path).name, "custom"
        self.session.art_kind = "radial"
        self._art_widgets_from_params()
        self._remember_art()
        self._art_live(force=True)
        self.say(f"Forme personnalisée : {Path(path).name} ({n} points).")

    def on_art_load(self):
        from . import generators as G
        path, _ = QFileDialog.getOpenFileName(self, "Réglages d'une création", str(
            self.session.output_dir), "Dessin SVG (*.svg)")
        if not path:
            return
        try:
            kind, prm = G.params_from_svg(path)
        except Exception as exc:  # noqa: BLE001
            self.say(f"Impossible de lire les réglages : {exc}")
            return
        self._set_art(kind, prm)
        self.say(f"Réglages repris de {path}")

    # ---- mix des vectorisations
    def _build_mix(self, sec, button, row):
        from .pipeline import BOOLEANS, VECTOR_PART_LABELS
        s = self.session
        sel = s.mix_selection or {}
        mos = sel.get("mosaic") or {}
        r = row(sec)
        lab = QLabel("Mode")
        lab.setFixedWidth(LABEL_W)
        lab.setProperty("rowLabel", True)
        r.addWidget(lab)
        self.mix_mode = QComboBox()
        self.mix_mode.addItem("Superposer (couches)", "layers")
        self.mix_mode.addItem("Mosaïque", "mosaic")
        self.mix_mode.setToolTip("Superposer : les vectorisations l'une sur l'autre, découpées.\n"
                                 "Mosaïque : l'image découpée en rectangles, chacun avec une "
                                 "des vectorisations cochées, tirée au hasard.")
        self.mix_mode.setCurrentIndex(max(0, self.mix_mode.findData(sel.get("mode", "layers"))))
        r.addWidget(self.mix_mode, 1)
        self.mix_hint = hint = QLabel(objectName="path")
        hint.setWordWrap(True)
        sec.add(hint)
        order = list(sel.get("order") or [])
        self.mix_list = QListWidget()
        self.mix_list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.mix_list.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.mix_list.setMaximumHeight(4 * 26 + 8)
        self.mix_list.setToolTip("Cochez les vectorisations à mixer ; glissez pour changer "
                                 "l'ordre (en haut : au-dessus).")
        for k in [*order, *[k for k in VECTOR_PART_LABELS if k not in order]]:
            it = QListWidgetItem(VECTOR_PART_LABELS[k])
            it.setData(Qt.ItemDataRole.UserRole, k)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable |
                        Qt.ItemFlag.ItemIsDragEnabled)
            it.setCheckState(Qt.CheckState.Checked if k in order else Qt.CheckState.Unchecked)
            self.mix_list.addItem(it)
        self.mix_list.itemChanged.connect(lambda _it: self._update_actions())
        sec.add(self.mix_list)
        # ---- réglages du mode Superposer
        self.mix_layers_box = lb = Page()
        sec.add(lb)
        r = row(lb)
        lab = QLabel("Opération")
        lab.setFixedWidth(LABEL_W)
        lab.setProperty("rowLabel", True)
        r.addWidget(lab)
        self.mix_op = QComboBox()
        for k, text in BOOLEANS.items():
            self.mix_op.addItem(text, k)
        self.mix_op.setCurrentIndex(max(0, self.mix_op.findData(sel.get("boolean_op", "zone"))))
        self.mix_op.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        r.addWidget(self.mix_op, 1)
        self.mix_clear = LabeledSlider("Marge", 0, 50, round(sel.get("clearance_mm", 1.0) * 10),
                                       lambda v: None, "", lambda v: f"{v / 10:.1f} mm",
                                       "Écart minimal entre deux vectorisations.")
        lb.add(self.mix_clear)
        # ---- réglages du mode Mosaïque
        self.mix_mosaic_box = mb = Page()
        sec.add(mb)
        self.mosaic_n = LabeledSlider("Éléments", 1, 30, int(mos.get("n", 6)), lambda v: None,
                                      "", None, "Nombre de rectangles de la mosaïque.")
        mb.add(self.mosaic_n)
        r = row(mb)
        lab = QLabel("Tailles")
        lab.setFixedWidth(LABEL_W)
        lab.setProperty("rowLabel", True)
        r.addWidget(lab)
        self.mosaic_sizes = QComboBox()
        self.mosaic_sizes.addItem("Égales", "equal")
        self.mosaic_sizes.addItem("Au hasard", "random")
        self.mosaic_sizes.setToolTip("Égales : tous les rectangles ont la même surface.\n"
                                     "Au hasard : grands et petits rectangles mélangés.")
        self.mosaic_sizes.setCurrentIndex(max(0, self.mosaic_sizes.findData(
            mos.get("sizes", "equal"))))
        r.addWidget(self.mosaic_sizes, 1)
        self.mosaic_gap = LabeledSlider("Espacement", 0, 100,
                                        round(mos.get("gap_mm", 2.0) * 10), lambda v: None, "",
                                        lambda v: f"{v / 10:.1f} mm",
                                        "Espace blanc entre deux rectangles.")
        mb.add(self.mosaic_gap)
        self.mosaic_frames = QCheckBox("Tracer le bord des rectangles")
        self.mosaic_frames.setChecked(bool(mos.get("frames", False)))
        mb.add(self.mosaic_frames)
        self.mosaic_angle = LabeledSlider("Rotation", 0, 30, round(mos.get("max_angle", 0)),
                                          lambda v: None, "°", lambda v: f"± {v}°",
                                          "Chaque rectangle tourne au hasard, jusqu'à ce nombre "
                                          "de degrés dans un sens ou dans l'autre.")
        mb.add(self.mosaic_angle)
        hint = QLabel("À la souris : glissez sur un rectangle de la mosaïque pour le tourner "
                      "autour de son centre ; il passe alors au-dessus des autres.",
                      objectName="path")
        hint.setWordWrap(True)
        mb.add(hint)
        self.mosaic_unrotate = button(mb, "Annuler les rotations à la souris",
                                      self.on_mosaic_unrotate,
                                      "Les rectangles tournés à la main reprennent leur angle "
                                      "au hasard.", secondary=True)
        self._mosaic_seed = mos.get("seed")
        self._mosaic_unrotate = False
        self.mix_mode.currentIndexChanged.connect(lambda _i: self._mix_mode_changed())
        r = row(sec)
        self.mix_btn = button(r, "Mixer", self.on_mix,
                              "Réunit les vectorisations cochées en une seule "
                              "(<projet>_vectorisation.svg), qui sert ensuite à l'Assemblage "
                              "et au GCODE.")
        self.mosaic_reroll = button(r, "Nouveau tirage", self.on_mosaic_reroll,
                                    "Autres rectangles et autre répartition des vectorisations.",
                                    secondary=True)
        self._mix_mode_changed()

    def _mix_mode_changed(self):
        mosaic = self.mix_mode.currentData() == "mosaic"
        self.mix_layers_box.setVisible(not mosaic)
        self.mix_mosaic_box.setVisible(mosaic)
        self.mosaic_reroll.setVisible(mosaic)
        self.mix_hint.setText(
            "Cochez les vectorisations calculées à utiliser : chaque rectangle de la mosaïque "
            "en reçoit une, au hasard (chacune au moins une fois s'il y a assez de "
            "rectangles)." if mosaic else
            "Chaque vectorisation calculée est gardée. Cochez celles à réunir et glissez-les "
            "pour choisir l'ordre (du dessus vers le dessous) : celle du dessus reste entière, "
            "les suivantes sont découpées, comme dans l'Assemblage.")
        if hasattr(self, "vect_stack"):
            self.vect_stack._resize_to_current()
        if hasattr(self, "layer_status"):           # pendant la construction : plus tard
            self._update_actions()
            self._sync_edit_mode()

    def _mix_order(self) -> list[str]:
        out = []
        for i in range(self.mix_list.count()):
            it = self.mix_list.item(i)
            if it.checkState() == Qt.CheckState.Checked:
                out.append(it.data(Qt.ItemDataRole.UserRole))
        return out

    def _mix_update(self):
        from .pipeline import VECTOR_PART_LABELS
        s = self.session
        for i in range(self.mix_list.count()):
            it = self.mix_list.item(i)
            k = it.data(Qt.ItemDataRole.UserRole)
            done = k in s.vector_parts
            text = VECTOR_PART_LABELS[k] + ("" if done else "  — pas encore calculé")
            if it.text() != text:
                self.mix_list.blockSignals(True)
                it.setText(text)
                self.mix_list.blockSignals(False)
        ok = [k for k in self._mix_order() if k in s.vector_parts]
        need = 1 if self.mix_mode.currentData() == "mosaic" else 2
        good = not self._busy_now and len(ok) >= need and len(ok) == len(self._mix_order())
        self.mix_btn.setEnabled(good)
        self.mosaic_reroll.setEnabled(good)

    def on_mosaic_reroll(self):
        self._mosaic_seed = None
        self.on_mix()

    def on_mosaic_unrotate(self):
        self._mosaic_unrotate = True
        self.on_mix()

    # ------------------------------------- rotation d'une case à la souris
    def _mosaic_edit_on(self) -> bool:
        s = self.session
        return (hasattr(self, "mix_mode") and self._zone_page_on() is False
                and self.sections[self.tabs.currentIndex()] is self.vect_section
                and self.vect_kind_box.currentData() == "mix"
                and self.mix_mode.currentData() == "mosaic" and self._shown == "mix"
                and bool(s.mosaic_tiles)
                and (s.mix_selection or {}).get("mode") == "mosaic")

    def _mosaic_edit_start(self, x, y):
        from . import mosaic
        s = self.session
        i = mosaic.tile_at(s.mosaic_tiles, x, y, s.mosaic_order or None)
        if i is None:
            self._edit = None
            return
        t = s.mosaic_tiles[i]
        c = t.center
        self._edit = dict(ctx="mosaic", index=i, center=c, angle0=t.angle, angle=t.angle,
                          a0=math.atan2(y - c[1], x - c[0]), start=(x, y), pos=(x, y))
        self.canvas.set_zones(None, live=t.polygon())

    def _mosaic_edit_move(self):
        from . import mosaic
        e = self._edit
        x, y = e["pos"]
        c = e["center"]
        d = math.degrees(math.atan2(y - c[1], x - c[0]) - e["a0"])
        d = (d + 180) % 360 - 180
        e["angle"] = round(e["angle0"] + d, 1)
        t = self.session.mosaic_tiles[e["index"]]
        self.canvas.set_zones(None, live=mosaic.Tile(t.rect, t.kind, e["angle"]).polygon())
        self.say(f"Rectangle {e['index'] + 1} : {e['angle']:+.1f}°")

    def _mosaic_edit_end(self):
        self._mosaic_edit_move()                    # angle à la position où l'on lâche
        e, self._edit = self._edit, None
        self.canvas.set_zones(None)
        if abs(e["angle"] - e["angle0"]) < 0.05:
            return
        i, ang = e["index"], e["angle"]
        self._run("Rotation d'un rectangle de la mosaïque",
                  lambda: self.session.mosaic_rotate(i, ang),
                  lambda r: self._show_result("Mix", r))

    def on_mix(self):
        s = self.session
        order = self._mix_order()
        if self.mix_mode.currentData() == "mosaic":
            seed = self._mosaic_seed
            if seed is None:
                seed = int(np.random.default_rng().integers(1, 1 << 30))
            self._mosaic_seed = seed
            n = self.mosaic_n.slider.value()
            sizes = self.mosaic_sizes.currentData()
            gap = self.mosaic_gap.slider.value() / 10
            frames = self.mosaic_frames.isChecked()
            max_angle = self.mosaic_angle.slider.value()
            prev = (s.mix_selection or {}).get("mosaic") or {}
            same = (prev.get("n"), prev.get("sizes"), prev.get("seed")) == (n, sizes, seed)
            angles = dict(prev.get("angles") or {}) if same and not self._mosaic_unrotate else {}
            self._mosaic_unrotate = False
            self._run("Mosaïque des vectorisations",
                      lambda: s.mix_mosaic(order, n, sizes, gap, frames, seed, max_angle,
                                           angles),
                      lambda r: self._show_result("Mix", r))
            return
        op = self.mix_op.currentData()
        clear = self.mix_clear.slider.value() / 10
        self._run("Mix des vectorisations",
                  lambda: s.mix_vectors(order, op, clear),
                  lambda r: self._show_result("Mix", r))

    def on_image_export(self):
        s = self.session
        if s.image is None:
            return
        filtered = self._shown == "filtered" and s.filtered is not None
        default = s.project_dir / f"{s.project_name}_image{'_filtre' if filtered else ''}.png"
        path, _ = QFileDialog.getSaveFileName(self, "Exporter l'image", str(default),
                                              "Image PNG (*.png);;Image JPEG (*.jpg *.jpeg)")
        if path:
            self.export_image(path, filtered)

    def export_image(self, path, filtered: bool = False):
        try:
            out = self.session.save_image_as(path, filtered)
        except Exception as exc:  # noqa: BLE001
            self.say(f"Impossible d'enregistrer l'image : {exc}")
            return None
        self.say(f"Image enregistrée : {out}")
        return out

    VECT_TYPES = (("outline", "Contour des aplats"), ("spiral", "Spirale"),
                  ("lines", "Lignes"), ("stipple", "Pointillisme adaptatif"),
                  ("sketch", "Sketch (crayonné)"), ("streamlines", "Lignes de flux"),
                  ("mix", "Mixer les vectorisations"))
    VECT_PAGE = {"spiral": "wave", "lines": "wave", "streamlines": "stream"}

    def _on_vect_kind(self, i: int):
        key = self.vect_kind_box.itemData(i)
        self.vect_stack.setCurrentIndex(self.vect_pages[self.VECT_PAGE.get(key, key)])
        if key in ("spiral", "lines"):
            self.spiral_btn.setVisible(key == "spiral")
            self.lines_btn.setVisible(key == "lines")
            self.lines_angle.setVisible(key == "lines")
        self.vect_stack._resize_to_current()
        if hasattr(self, "zone_box"):
            self.zone_box.setVisible(key != "mix")
        if key == "mix" and hasattr(self, "zone_btns"):
            self._zone_stop_tool()
        self._refresh_zones()

    # --------------------------------------------- zones de détail du Sketch
    def _zone_page_on(self) -> bool:
        return (hasattr(self, "vect_kind_box") and hasattr(self, "tabs")
                and self.sections[self.tabs.currentIndex()] is self.vect_section
                and self.vect_kind_box.currentData() != "mix")

    def _update_zone_ui(self):
        s = self.session
        n = len(s.sketch_zones)
        if hasattr(self, "zone_label"):
            self.zone_label.setText("Aucune zone : toute l'image avec les mêmes réglages."
                                    if n == 0 else
                                    f"{n} zone{'s' * (n > 1)} de détail, pour toutes les "
                                    "vectorisations.")
            for b in self.zone_edit_btns.values():
                b.setEnabled(n > 0)
            if n == 0 and self._edit_rest:
                self.set_zone_edit(False)
            self.zone_undo_btn.setEnabled(n > 0)
            self.zone_clear_btn.setEnabled(n > 0)
            for b in self.zone_btns.values():
                b.setEnabled(s.image is not None)
        self._refresh_zones()

    def _refresh_zones(self, live=None):
        """Montre les zones (en orange) quand la page Sketch est affichée."""
        if not hasattr(self, "canvas"):
            return
        s = self.session
        if not self._zone_page_on() or s.image is None:
            self.canvas.set_zones(None)
            return
        lay = s.layout()
        self.canvas.set_zones([lay.fraction_to_mm(z) for z in s.sketch_zones], live)

    def _set_param(self, attr: str, val):
        """Écrit un réglage : dans la zone, ou hors des zones si on règle l'extérieur."""
        from .config import REST_ATTR_SET
        if getattr(self, "_edit_rest", False) and attr in REST_ATTR_SET:
            self.session.set_rest_value(attr, val)
        else:
            setattr(self.session.params, attr, val)

    def set_zone_edit(self, rest: bool):
        """Les curseurs des styles règlent l'intérieur (False) ou l'extérieur
        (True) des zones de détail."""
        from .config import REST_ATTR_SET
        rest = bool(rest) and bool(self.session.sketch_zones)
        self._edit_rest = rest
        self.zone_edit_btns["zone"].setChecked(not rest)
        self.zone_edit_btns["rest"].setChecked(rest)
        self.zone_edit_banner.setVisible(rest)
        s = self.session
        for attr, sl, factor in self._vect_sliders:
            if attr in REST_ATTR_SET:
                val = s.rest_value(attr) if rest else getattr(s.params, attr)
                sl.set_value_silently(round(val * factor))
            else:
                sl.setEnabled(not rest)
        # menus et cases communs (méthode, rendu, remplissage…) : grisés aussi
        for w_ in (self.shape_box, self.stipple_method_box, self.fill_box, self.random_rot,
                   self.no_overlap):
            w_.setEnabled(not rest)
        if not rest:
            self._stipple_shape_changed()

    def on_zone_tool(self, key: str):
        """Outil Ellipse / Lasso : glisser sur l'image pour tracer une zone."""
        on = self.zone_btns[key].isChecked()
        for k, b in self.zone_btns.items():
            if k != key:
                b.setChecked(False)
        self._zone_tool = key if on else None
        if on and self.session.image is not None and self._shown not in ("image", "filtered"):
            self._show_image(self.session.adjusted_image(), "image")   # on voit la photo
        if on:
            self.say("Glissez sur l'image pour tracer la zone"
                     + (" (ellipse)." if key == "ellipse" else " (contour à main levée).")
                     + " Plusieurs zones possibles.")
        self._sync_edit_mode()
        self._refresh_zones()

    def _zone_stop_tool(self):
        if getattr(self, "_zone_tool", None):
            self._zone_tool = None
            for b in self.zone_btns.values():
                b.setChecked(False)
            self._sync_edit_mode()

    def _zone_shape(self, e) -> np.ndarray:
        """Polygone (mm) de la zone en cours de tracé."""
        if e["tool"] == "ellipse":
            (x0, y0), (x1, y1) = e["start"], e["pos"]
            t = np.linspace(0, 2 * np.pi, 72, endpoint=False)
            return np.column_stack([(x0 + x1) / 2 + abs(x1 - x0) / 2 * np.cos(t),
                                    (y0 + y1) / 2 + abs(y1 - y0) / 2 * np.sin(t)])
        return np.asarray(e["pts"], float)

    def _zone_edit_start(self, x, y):
        self._edit = dict(ctx="zone", tool=self._zone_tool, start=(x, y), pos=(x, y),
                          pts=[(x, y)])

    def _zone_edit_move(self):
        self._refresh_zones(live=self._zone_shape(self._edit))

    def _zone_edit_end(self):
        e, self._edit = self._edit, None
        poly = self._zone_shape(e)
        try:
            self.session.zone_add(self.session.layout().mm_to_fraction(poly))
        except RuntimeError as err:
            self.say(str(err))
        self._update_zone_ui()

    def on_zone_cutout(self):
        try:
            n = self.session.zone_from_cutout()
        except RuntimeError as err:
            self.say(str(err))
            return
        self.say(f"Zone de détail : le sujet détouré ({n} morceau{'x' * (n > 1)}).")
        self._update_zone_ui()

    def on_zone_undo(self):
        self.session.zone_undo()
        self._update_zone_ui()

    def on_zone_clear(self):
        self.session.zone_clear()
        self._update_zone_ui()

    def _mark_vect_types(self):
        """Coche (✓) dans le menu les vectorisations déjà calculées."""
        box = getattr(self, "vect_kind_box", None)
        from shiboken6 import isValid
        if box is None or not isValid(box):
            return
        done = set(self.session.vector_parts)
        for k, (key, text) in enumerate(self.VECT_TYPES):
            box.setItemText(k, f"{text}  ✓" if key in done else text)

    def on_sketch(self):
        self._run("Sketch", self.session.make_sketch, lambda r: self._show_result("Sketch", r))

    def _sync_sketch_sliders(self):
        for attr, (sl, factor) in self.sketch_sliders.items():
            sl.set_value_silently(round(self._shown_value(attr) * factor))

    def on_sketch_reset(self):
        if self._edit_rest:                 # hors des zones : valeurs grossières par défaut
            rest = self.session.params.zone_rest
            for a in [a for a in rest if a.startswith("sketch_")]:
                del rest[a]
            self._sync_sketch_sliders()
            self.say("Réglages du Sketch hors des zones remis par défaut.")
            return
        self.session.sketch_reset()
        self._sync_sketch_sliders()
        self.say("Réglages du Sketch remis par défaut.")

    def _shown_value(self, attr: str):
        """Valeur affichée par un curseur : hors des zones si on les règle."""
        from .config import REST_ATTR_SET
        if self._edit_rest and attr in REST_ATTR_SET:
            return self.session.rest_value(attr)
        return getattr(self.session.params, attr)

    def on_sketch_surprise(self):
        self.on_vect_surprise("sketch")

    def _sync_param_widgets(self, attrs):
        """Remet curseurs et menus d'accord avec les réglages (après une surprise)."""
        p = self.session.params
        for attr in attrs:
            for sl, factor in self.param_sliders.get(attr, []):
                sl.set_value_silently(round(self._shown_value(attr) * factor))
        combos = {"stipple_shape": self.shape_box, "stipple_method": self.stipple_method_box,
                  "stipple_fill": self.fill_box}
        checks = {"shape_random_rotation": self.random_rot,
                  "stipple_no_overlap": self.no_overlap}
        for attr, box in combos.items():
            if attr in attrs:
                box.blockSignals(True)
                box.setCurrentIndex(max(0, box.findData(getattr(p, attr))))
                box.blockSignals(False)
        for attr, cb in checks.items():
            if attr in attrs:
                cb.blockSignals(True)
                cb.setChecked(bool(getattr(p, attr)))
                cb.blockSignals(False)
        if attrs & {*combos, *checks}:
            self._stipple_shape_changed()

    def on_vect_surprise(self, kind: str):
        """Bouton Surprise ! d'une vectorisation : réglages au hasard puis calcul."""
        from .config import REST_ATTR_SET
        p = self.session.params
        keep = {a: getattr(p, a) for a in REST_ATTR_SET} if self._edit_rest else None
        values = self.session.vector_surprise(kind)
        if keep is not None:
            # surprise hors des zones : les valeurs tirées vont à l'extérieur
            for a, v in values.items():
                if a in REST_ATTR_SET:
                    self.session.set_rest_value(a, v)
            if kind == "sketch":
                for a in REST_ATTR_SET:
                    if a.startswith("sketch_"):
                        self.session.set_rest_value(a, getattr(p, a))
            for a, v in keep.items():
                setattr(p, a, v)
        attrs = set(values)
        if kind == "sketch":                # la surprise part des réglages par défaut
            attrs |= set(self.sketch_sliders)
        self._sync_param_widgets(attrs)
        if self.session.image is None:
            self.say("Réglages tirés au hasard : ouvrez une image pour les essayer.")
            return
        {"outline": self.on_outline, "spiral": self.on_spiral, "lines": self.on_lines,
         "stipple": self.on_stipple, "sketch": self.on_sketch,
         "streamlines": self.on_streamlines}[kind]()

    def on_sketch_reroll(self):
        self.session.params.sketch_seed += 1
        self.on_sketch()

    def on_streamlines(self):
        self._run("Lignes de flux", self.session.make_streamlines,
                  lambda r: self._show_result("Lignes de flux", r))

    def on_stipple(self):
        self._run("Pointillisme", self.session.make_stipple,
                  lambda r: self._show_result("Pointillisme", r))

    # ---- stylos (couleurs) : un par élément, partagés entre les onglets
    def _pen_combo(self, sec, row, elem, text, tip_text=None):
        from .pipeline import PEN_COLORS, pen_label
        r = row(sec)
        lab = QLabel(text)
        lab.setMinimumWidth(LABEL_W)
        lab.setProperty("rowLabel", True)
        lab.setToolTip(tip_text or text)
        r.addWidget(lab)
        box = QComboBox()
        for n, (_name, color) in PEN_COLORS.items():
            pm = QPixmap(14, 14)
            pm.fill(QColor(color))
            box.addItem(QIcon(pm), pen_label(n), n)
        box.setCurrentIndex(box.findData(self.session.pen_of(elem)))
        box.setAccessibleName(f"Stylo : {tip_text or text}")
        box.setToolTip(f"Stylo (couleur) utilisé pour : {tip_text or text}. Le même réglage "
                       "sert dans tous les onglets, dans l'aperçu, les SVG et le GCODE.")
        box.currentIndexChanged.connect(
            lambda i, box=box, elem=elem: self._set_pen(elem, box.itemData(i)))
        r.addWidget(box, 1)
        self.pen_combos.setdefault(elem, []).append(box)
        return box

    def _sync_pen_combos(self):
        from shiboken6 import isValid
        for elem, boxes in getattr(self, "pen_combos", {}).items():
            boxes[:] = [b for b in boxes if isValid(b)]       # widgets détruits : oubliés
            n = self.session.pen_of(elem)
            for box in boxes:
                if box.currentData() != n:
                    box.blockSignals(True)
                    box.setCurrentIndex(box.findData(n))
                    box.blockSignals(False)

    def _set_pen(self, elem, pen):
        s = self.session
        if s.pen_of(elem) == int(pen):
            return
        s.set_pen(elem, int(pen))
        self._sync_pen_combos()
        # l'aperçu suit la couleur du stylo
        if self._shown in s.results and self._shown != "gcode":
            if self._shown == "svgfill" and s.hatcher is not None:
                self._svg_show(s.results["svgfill"])
            else:
                self._show_result("Stylo", s.results[self._shown])
        elif self._shown == "stl_preview":
            self._stl_render()
        if "merge" in s.results and s.merge_selection and not self._busy_now:
            # la fusion est refaite avec ses calques par stylo
            mask, opts = s.merge_selection

            def done(r):
                if self._shown == "merge":
                    self._show_result("Assemblage", r)
            self._run("Assemblage", lambda: s.merge_layers(mask, **opts), done,
                      need_image=False, quiet=True)

    def on_merge_reset(self):
        s = self.session
        if self._busy_now:
            return
        s.reset_merge()
        self.merge_opts = dict(boolean_op="zone", cut_layer="art", clearance_mm=1.0,
                               fill_mm=3.0, include_subject=True)
        self.merge_order = ["vector", "art"]
        for k, cb in self.layer_checks.items():
            cb.blockSignals(True)
            cb.setChecked(k in self.merge_order)
            cb.blockSignals(False)
        for w, v in ((self.bool_box, "zone"), (self.art_mask_box, "none")):
            w.blockSignals(True)
            w.setCurrentIndex(max(0, w.findData(v)))
            w.blockSignals(False)
        self.clear_slider.set_value_silently(10)
        self.fill_slider.set_value_silently(30)
        self.subject_check.blockSignals(True)
        self.subject_check.setChecked(True)
        self.subject_check.blockSignals(False)
        self._fill_order_box()
        self._set_merge_opt("boolean_op", "zone")
        self._merge_timer.stop()
        self._sync_pen_combos()
        if self._shown in ("merge", "art_cut", "vector_cut", "svg_cut"):
            self._show_any()
        self._update_actions()
        self.say("Assemblage remis à zéro.")

    def _set_merge_opt(self, key, value):
        self.merge_opts[key] = value
        op = self.merge_opts["boolean_op"]
        self.cut_box.setEnabled(op != "none" and len(self._merge_included()) >= 2)
        self.clear_slider.setEnabled(op != "none")
        self.fill_slider.setEnabled(op == "zone")
        self.subject_check.setEnabled(op == "zone")
        self._merge_timer.start()

    def _merge_included(self) -> list[str]:
        """Calques cochés, dans l'ordre choisi (du dessus vers le dessous)."""
        on = [k for k, cb in self.layer_checks.items() if cb.isChecked()]
        cur = [k for k in self.merge_order if k in on] + \
            [k for k in on if k not in self.merge_order]
        if "svg" in cur:                      # le SVG édité a toujours la priorité
            cur = ["svg"] + [k for k in cur if k != "svg"]
        return cur

    def _fill_order_box(self):
        """Toutes les façons d'empiler les calques cochés."""
        from itertools import permutations
        cur = self._merge_included()
        self.cut_box.blockSignals(True)
        self.cut_box.clear()
        if len(cur) >= 2:
            for perm in permutations(cur):
                if "svg" in perm and perm[0] != "svg":
                    continue                  # le SVG édité reste au-dessus
                self.cut_box.addItem(" › ".join(MERGE_LAYERS[k] for k in perm), list(perm))
            self.cut_box.setCurrentIndex(max(0, self.cut_box.findData(cur)))
        else:
            self.cut_box.addItem("— cochez au moins deux calques")
        self.cut_box.blockSignals(False)
        self.cut_box.setEnabled(len(cur) >= 2 and self.merge_opts["boolean_op"] != "none")

    def _toggle_merge_layer(self, key: str, on: bool):
        if on and key not in self.merge_order:
            self.merge_order.append(key)
        self._fill_order_box()
        self._update_actions()
        self._merge_timer.start()

    def _on_merge_order(self, i: int):
        perm = self.cut_box.itemData(i)
        if perm:
            rest = [k for k in self.merge_order if k not in perm]
            self.merge_order = list(perm) + rest
            self._merge_timer.start()

    def _merge_live(self):
        """Refait l'assemblage quand ses réglages changent (s'il est affiché)."""
        if self._shown != "merge":
            return
        if self._busy_now:
            self._merge_timer.start()
            return
        self.on_merge()

    def on_merge(self):
        mask = self.art_mask_box.currentData()
        opts = dict(self.merge_opts)
        opts["order"] = self._merge_included()
        self._run("Assemblage", lambda: self.session.merge_layers(mask, **opts),
                  lambda r: self._show_result("Assemblage", r), need_image=False)

    def _on_frame(self, on: bool):
        self.session.params.draw_frame = on
        self.canvas.set_frame(on)
        if self.session.results:
            self._svg_timer.start()

    def _on_pen_width(self, _v: int):
        self.canvas.set_pen_width(self.session.pen_width)
        if self.session.results:
            self._svg_timer.start()

    def _rewrite_svgs(self):
        if self._tasks:                   # un calcul est en cours : on réessaie plus tard
            self._svg_timer.start()
            return
        self._run("Épaisseur du trait", self.session.rewrite_svgs,
                  lambda paths: self.say(f"{len(paths)} SVG mis à jour (épaisseur "
                                         f"{self.session.pen_width:g} mm, cadre "
                                         f"{'oui' if self.session.params.draw_frame else 'non'})."))

    def _refresh_preview(self):
        """Réaffiche l'image après un changement de luminosité / contraste /
        exposition. Si un filtre est actif, il est recalculé."""
        s = self.session
        if s.image is None:
            return
        if s.filtered is not None:
            self._show_image(s.apply_filter(), "filtered")
        else:
            self._show_image(s.adjusted_image(), "image")

    def on_show_files(self):
        """Ouvre dans le Finder le dossier du projet."""
        out = self.session.project_dir if self.session.project_dir.exists() else \
            Path(self.session.output_dir)
        out = out.resolve()
        out.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(out)))

    # ------------------------------------------------------- glisser-déposer
    DROP_EXT = IMAGE_EXT | PROJECT_EXTS | {".svg", ".stl"}

    def dragEnterEvent(self, e):
        if any(Path(u.toLocalFile()).suffix.lower() in self.DROP_EXT
               for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [Path(u.toLocalFile()) for u in e.mimeData().urls()]
        svgs = [p for p in paths if p.suffix.lower() == ".svg"]
        if len(svgs) > 1:                           # plusieurs SVG : un seul document
            self.tabs.setCurrentIndex(self.sections.index(self.hatch_section))
            if self.session.hatcher is None:
                self._run("Ouverture des SVG", lambda: [self.session.open_svg(svgs[0]),
                          *[self.session.add_svg(p) for p in svgs[1:]]][-1],
                          self._svg_show, need_image=False)
            else:
                self.add_svg_files(svgs)
            return
        for path in paths:
            if path.suffix.lower() in self.DROP_EXT:
                self.open_path(path)
                break

    # ------------------------------------------------------- onglets
    def _show_page(self, i: int):
        for k, sec in enumerate(self.sections):
            sec.setVisible(k == i)

    def _on_tab(self, i: int):
        self._show_page(i)
        self.panel_scroll.verticalScrollBar().setValue(0)
        s = self.session
        sec = self.sections[i]
        if sec is not self.gcode_section:
            self.canvas.set_travels(None)
        if sec is self.gcode_section:
            # retour dans l'onglet GCODE : on retrouve l'aperçu du dernier GCODE
            if self._gc_preview is not None and not self.canvas.gcode_active:
                self._redisplay_gcode()
        elif self.canvas.gcode_active or self._shown == "gcode":
            # l'aperçu GCODE ne reste pas affiché hors de son onglet
            self._gc_stop()
            if not self._show_tab_view(sec):
                self._show_kind(getattr(self, "_before_gc", None)) or self._show_any()
        elif (sec is self.hatch_section and s.hatcher is not None
                and "svgfill" in s.results and self._shown != "svgfill"):
            self._svg_show(s.results["svgfill"])
        elif sec is self.stl_section and s.stl_path is not None and \
                self._shown not in ("stl", "stl_preview"):
            self._show_tab_view(sec)
        elif self._shown == "stl_preview":
            # l'aperçu de l'objet 3D ne reste pas hors de son onglet
            if not self._show_tab_view(sec):
                self._show_any()
        if not self._zone_page_on():
            self._zone_stop_tool()
        self._refresh_zones()
        self._sync_edit_mode()

    def _redisplay_gcode(self):
        pv = self._gc_preview
        if self._shown != "gcode":
            self._before_gc = self._shown
        if tuple(pv.page_mm) != tuple(self.canvas._paper):
            self.canvas.set_paper(tuple(pv.page_mm), f"GCODE — {pv.page_mm[0]:g} × "
                                                     f"{pv.page_mm[1]:g} mm")
        self.canvas.show_gcode(pv, self.travel_check.isChecked())
        self._shown = "gcode"
        self._on_gc_progress(self.gc_slider.value())
        self._update_actions()

    def _show_tab_view(self, sec) -> bool:
        """Affiche ce qui correspond à l'onglet : SVG édité, création, fusion,
        vectorisation, image. Faux s'il n'y a rien de propre à cet onglet."""
        s = self.session
        if sec is self.stl_section and s.stl_path is not None:
            if "stl" in s.results and self._shown != "stl_preview":
                self._show_result("3D", s.results["stl"])
            else:
                self._stl_render()
            return True
        kinds = {self.hatch_section: ["svgfill"],
                 self.art_section: ["art"],
                 self.asm_section: ["merge"],
                 self.vect_section: [s.last_vector, "filtered", "image"],
                 self.image_section: ["filtered", "image"]}.get(sec, [])
        return any(self._show_kind(k) for k in kinds if k)

    def _show_kind(self, kind) -> bool:
        s = self.session
        if kind == "image" and s.image is not None:
            self._show_image(s.adjusted_image(), "image")
        elif kind == "filtered" and s.filtered is not None:
            self._show_image(s.filtered, "filtered")
        elif kind == "svgfill" and "svgfill" in s.results and s.hatcher is not None:
            self._svg_show(s.results["svgfill"])
        elif kind in s.results:
            self._show_result("Aperçu", s.results[kind])
        else:
            return False
        return True

    def _show_any(self) -> bool:
        s = self.session
        for k in ("filtered", "image", "merge", s.last_vector, "art", "svgfill"):
            if k and self._show_kind(k):
                return True
        self._shown = None
        self.canvas.show_drawing([])
        self._update_paper_label()
        return False

    # ------------------------------------------------------- projet
    def _work_marker(self):
        s = self.session
        h = s.hatcher
        return (tuple((k, id(r)) for k, r in s.results.items()), id(s.image),
                id(h), len(h.fills) if h else 0, len(h.selection) if h else 0,
                str(s.stl_path), s.stl_view, s.image_rotation, s.image_crop, s.image_zoom,
                tuple(id(z) for z in s.sketch_zones),
                tuple(s.image_offset))

    def _has_unsaved_work(self) -> bool:
        s = self.session
        if s.image is None and not s.results and s.hatcher is None and s.stl_path is None:
            return False
        return self._work_marker() != getattr(self, "_saved_marker", None)

    def _confirm_discard(self) -> bool:
        if not self._has_unsaved_work() or getattr(self, "_no_confirm", False):
            return True
        ans = QMessageBox.question(
            self, "Projet non enregistré",
            "Les dernières modifications du projet ne sont pas enregistrées.\n"
            "Voulez-vous l'enregistrer avant de continuer ?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Save)
        if ans == QMessageBox.StandardButton.Save:
            return self.on_project_save()
        return ans == QMessageBox.StandardButton.Discard

    def _update_project_label(self):
        s = self.session
        if s.title:
            self.project_label.setText(f"<b>{s.title}</b><br>Dossier : {s.output_dir}")
            self.project_label.setToolTip(str(s.output_dir))
            self.setWindowTitle(f"AAD2027 — {s.title}")
        else:
            f = s.project_file
            self.project_label.setText(f"Projet : {f}" if f else "Projet non enregistré.")
            self.setWindowTitle(f"AAD2027 — {Path(f).stem}" if f else
                                "AAD2027 — Assistant Artistique Digital")

    def choose_project(self, start: bool = False) -> bool:
        """Fenêtre de choix du projet (nouveau ou existant). Au démarrage, sans
        choix, l'application se ferme."""
        parent_dir = Path(self.session.output_dir).parent if self.session.title \
            else GUI_OUTPUT_DIR
        dlg = ProjectDialog(self if not start else None, "start" if start else "new",
                            default_dir=parent_dir)
        if not dlg.exec() or dlg.result_choice is None:
            return False
        kind, *rest = dlg.result_choice
        if kind == "open":
            return self.open_project(rest[0], confirm=False)
        return self.new_project(*rest)

    def new_project(self, parent, name: str) -> bool:
        try:
            session = Session.create_project(parent, name)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Projet", f"Impossible de créer le projet : {exc}")
            return False
        session.gcode = self.session.gcode               # réglages de la machine gardés
        self._apply_session(session)
        self._saved_marker = self._work_marker()
        remember_project(session.project_file)
        self.say(f"Projet « {name} » créé dans {session.output_dir}.\n"
                 "Ouvrez une image (onglet Image), un SVG, un STL, ou lancez une création.")
        return True

    def on_project_save(self) -> bool:
        if self._busy_now:
            return False
        f = self.session.project_file
        if f is None:
            return self.on_project_save_as()
        return self.save_project(f)

    def on_project_save_as(self) -> bool:
        """Nouveau dossier de projet (nom + emplacement) : sources copiées et
        fichiers réécrits dedans."""
        if self._busy_now:
            return False
        s = self.session
        dlg = ProjectDialog(self, "save", default_dir=Path(s.output_dir).parent if s.title
                            else GUI_OUTPUT_DIR, name=f"{s.project_name} copie")
        dlg.setWindowTitle("AAD2027 — Enregistrer le projet sous")
        dlg.create_btn.setText("Enregistrer ici")
        if not dlg.exec() or dlg.result_choice is None:
            return False
        _kind, parent, name = dlg.result_choice
        return self.save_project_as(parent, name)

    def save_project_as(self, parent, name: str) -> bool:
        try:
            saved = self.session.move_project(parent, name)
        except Exception as exc:  # noqa: BLE001
            self.say(f"Impossible d'enregistrer le projet : {exc}")
            return False
        self._saved_marker = self._work_marker()
        remember_project(saved)
        self._update_project_label()
        self.say(f"Projet enregistré : {saved}")
        return True

    def save_project(self, path) -> bool:
        try:
            saved = self.session.save_project(path)
        except Exception as exc:  # noqa: BLE001
            self.say(f"Impossible d'enregistrer le projet : {exc}")
            return False
        self._saved_marker = self._work_marker()
        self._update_project_label()
        remember_project(saved)
        self.say(f"Projet enregistré : {saved}")
        return True

    def on_project_open(self):
        if self._busy_now or not self._confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Ouvrir un projet", "", PROJECT_FILTER)
        if path:
            self.open_project(path, confirm=False)

    def open_project(self, path, confirm: bool = True) -> bool:
        if self._busy_now or (confirm and not self._confirm_discard()):
            return False
        try:
            session = Session.load_project(path, output_dir=self.session.output_dir)
        except Exception as exc:  # noqa: BLE001
            self.say(f"Impossible d'ouvrir le projet : {exc}")
            return False
        self._apply_session(session)
        self._saved_marker = self._work_marker()
        remember_project(path)
        self.say(f"Projet ouvert : {path}")
        return True

    def on_project_new(self):
        if self._busy_now or not self._confirm_discard():
            return
        self.choose_project(start=False)

    def _apply_session(self, session: Session, keep_gcode: bool = False):
        """Remplace la session et reconstruit les onglets avec ses réglages."""
        tab = self.tabs.currentIndex()
        width = self.splitter.sizes()[0]
        self._gc_stop()
        if keep_gcode:
            session.gcode = self.session.gcode
        self.session = session
        self._shown = None
        # l'ancienne interface est détruite : on ne suit plus ses événements
        self.panel_scroll.viewport().removeEventFilter(self)
        self.splitter.handle(1).removeEventFilter(self)
        self._keep_gcode_settings = True          # garder les réglages GCODE du projet
        self._build()
        self._keep_gcode_settings = False
        self._update_actions()
        self._update_project_label()
        i18n.retranslate(self)
        self.tabs.blockSignals(True)
        self.tabs.setCurrentIndex(tab)
        self.tabs.blockSignals(False)
        self._show_page(tab)
        self.set_panel_width(width)
        self.canvas.fit()
        s = session
        if s.image is not None:
            self._show_image(s.filtered if s.filtered is not None else s.adjusted_image(),
                             "filtered" if s.filtered is not None else "image")
        for k in ("merge", s.last_vector, "art", "svgfill"):
            if k and k in s.results and (s.image is None or k != "svgfill"):
                if k == "svgfill":
                    self._svg_show(s.results[k])
                else:
                    self._show_result("Projet", s.results[k])
                break
        self._on_tab(tab)

    # ------------------------------------------------------- exports
    def on_export_svgs(self):
        s = self.session
        if not s.results:
            self.say("Aucun SVG à exporter : générez d'abord un tracé.")
            return
        d = QFileDialog.getExistingDirectory(self, "Exporter les SVG dans",
                                             str(s.project_dir if s.project_dir.exists()
                                                 else s.output_dir))
        if d:
            self.export_svgs(d)

    def export_svgs(self, folder):
        try:
            paths = self.session.export_svgs(folder)
        except Exception as exc:  # noqa: BLE001
            self.say(f"Export impossible : {exc}")
            return
        self.say(f"{len(paths)} SVG exporté(s) dans {folder} :\n" +
                 "\n".join(f"• {p.name}" for p in paths))

    def on_export_gcodes(self):
        s = self.session
        if not s.gcode_candidates():
            self.say("Aucun tracé à convertir : générez d'abord un tracé.")
            return
        d = QFileDialog.getExistingDirectory(self, "Exporter les GCODE dans",
                                             str(s.project_dir if s.project_dir.exists()
                                                 else s.output_dir))
        if d:
            self.export_gcodes(d)

    def export_gcodes(self, folder):
        s = self.session

        def done(results):
            lines = [f"• {p.name} : {st.summary()}" for _, p, st in results]
            self.say(f"{len(results)} GCODE exporté(s) dans {folder} :\n" + "\n".join(lines))
            if results:
                self._set_gc_files([p for _, p, _ in results])
        self._run("Export des GCODE", lambda: s.export_gcodes(folder), done, need_image=False)


class ProjectDialog(QDialog):
    """Choix du projet : nouveau (nom + dossier) ou existant. Au démarrage, on
    ne peut pas continuer sans projet."""

    def __init__(self, parent=None, mode: str = "start", default_dir=None, name: str = ""):
        super().__init__(parent)
        self.setWindowTitle("AAD2027 — Projet")
        self.setModal(True)
        self.setStyleSheet(STYLE)
        self.result_choice: tuple | None = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)
        title = QLabel("Nouveau projet" if mode != "start" else "Bienvenue dans AAD2027")
        title.setStyleSheet(f"font-size: 18px; font-weight: bold; color: {NAVY};")
        lay.addWidget(title)
        if mode == "start":
            info = QLabel("Chaque travail est un projet : un dossier qui contient le fichier "
                          "projet, une copie des images, SVG et STL ouverts, et tous les SVG "
                          "et GCODE produits.", objectName="path")
            info.setWordWrap(True)
            lay.addWidget(info)

        box = QFrame(objectName="section")
        form = QVBoxLayout(box)
        form.setContentsMargins(14, 12, 14, 12)
        sub_t = QLabel("Nouveau projet")
        sub_t.setStyleSheet(f"font-weight: bold; color: {NAVY};")
        form.addWidget(sub_t)
        r = QHBoxLayout()
        r.addWidget(QLabel("Nom"))
        self.name_edit = QLineEdit(name or i18n.tr("Mon projet"))
        self.name_edit.selectAll()
        r.addWidget(self.name_edit, 1)
        form.addLayout(r)
        r = QHBoxLayout()
        r.addWidget(QLabel("Dans"))
        self.dir_edit = QLineEdit(str(default_dir or GUI_OUTPUT_DIR))
        r.addWidget(self.dir_edit, 1)
        browse = QPushButton("Choisir…", objectName="secondary")
        browse.clicked.connect(self._browse)
        r.addWidget(browse)
        form.addLayout(r)
        self.where = QLabel(objectName="path")
        self.where.setWordWrap(True)
        form.addWidget(self.where)
        self.create_btn = QPushButton("Créer le projet")
        self.create_btn.clicked.connect(self._create)
        form.addWidget(self.create_btn)
        self.name_edit.textChanged.connect(self._update_where)
        self.dir_edit.textChanged.connect(self._update_where)
        self.name_edit.returnPressed.connect(self._create)
        lay.addWidget(box)

        if mode == "start":
            box2 = QFrame(objectName="section")
            f2 = QVBoxLayout(box2)
            f2.setContentsMargins(14, 12, 14, 12)
            t2 = QLabel("Projet existant")
            t2.setStyleSheet(f"font-weight: bold; color: {NAVY};")
            f2.addWidget(t2)
            self.recent = QListWidget()
            self.recent.setMaximumHeight(130)
            for p in recent_projects():
                self.recent.addItem(str(p))
            self.recent.itemDoubleClicked.connect(lambda it: self._open(it.text()))
            if self.recent.count():
                f2.addWidget(QLabel("Récents (double-clic pour ouvrir) :"))
                f2.addWidget(self.recent)
            open_btn = QPushButton("Ouvrir un projet…", objectName="secondary")
            open_btn.clicked.connect(self._open_file)
            f2.addWidget(open_btn)
            lay.addWidget(box2)
        r = QHBoxLayout()
        r.addStretch(1)
        cancel = QPushButton("Quitter" if mode == "start" else "Annuler", objectName="secondary")
        cancel.clicked.connect(self.reject)
        r.addWidget(cancel)
        lay.addLayout(r)
        self.resize(520, 0)
        self._update_where()

    def _update_where(self):
        name = self.name_edit.text().strip()
        self.where.setText(f"Dossier du projet : {Path(self.dir_edit.text()) / name}"
                           if name else "Donnez un nom au projet.")
        self.create_btn.setEnabled(bool(name))

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Dossier où créer le projet",
                                             self.dir_edit.text())
        if d:
            self.dir_edit.setText(d)

    def _create(self):
        name = self.name_edit.text().strip()
        if not name:
            return
        target = Path(self.dir_edit.text()) / name / f"{name}{PROJECT_EXT}"
        if target.exists():
            QMessageBox.warning(self, "Projet existant",
                                f"Le projet « {name} » existe déjà dans ce dossier. "
                                "Choisissez un autre nom, ou ouvrez-le.")
            return
        self.result_choice = ("new", Path(self.dir_edit.text()), name)
        self.accept()

    def _open_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "Ouvrir un projet", str(GUI_OUTPUT_DIR),
                                              PROJECT_FILTER)
        if path:
            self._open(path)

    def _open(self, path):
        if not Path(path).exists():
            QMessageBox.warning(self, "Projet introuvable", f"{path} n'existe plus.")
            return
        self.result_choice = ("open", Path(path))
        self.accept()


def recent_projects() -> list[Path]:
    st = QSettings("EATYone", "AssistantArtistique")
    val = st.value("recent_projects") or []
    if isinstance(val, str):                  # une seule entrée : Qt renvoie une chaîne
        val = [val]
    out = [Path(p) for p in val if p]
    return [p for p in out if p.exists()][:8]


def remember_project(path):
    st = QSettings("EATYone", "AssistantArtistique")
    cur = [str(p) for p in recent_projects() if str(p) != str(path)]
    st.setValue("recent_projects", [str(path)] + cur[:7])


class App(QApplication):
    """Application Qt qui reçoit aussi les images ouvertes depuis le Finder
    (glissées sur l'icône de l'app ou « Ouvrir avec »)."""

    def __init__(self, argv):
        super().__init__(argv)
        self.setApplicationName("AAD2027")
        self.window: MainWindow | None = None
        self._pending: list[str] = []

    def event(self, e):
        if e.type() == QEvent.Type.FileOpen:
            path = e.file()
            if self.window is not None:
                self.window.open_path(path)
            else:
                self._pending.append(path)
            return True
        return super().event(e)

    def set_window(self, window: MainWindow):
        self.window = window
        for path in self._pending:
            window.open_path(path)
        self._pending.clear()


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    lang = None
    if "--lang" in argv:                       # --lang en / --lang fr
        i = argv.index("--lang")
        lang = argv[i + 1] if i + 1 < len(argv) else None
        argv = argv[:i] + argv[i + 2:]
    app = App(argv)
    init_language(lang)
    win = MainWindow()
    # argument en ligne de commande (on ignore ceux que macOS ajoute, ex. -psn_…)
    files = [a for a in argv[1:] if not a.startswith("-")]
    app.processEvents()                       # fichiers ouverts depuis le Finder
    opened = [*files, *app._pending]
    project = next((f for f in opened if Path(f).suffix.lower() in PROJECT_EXTS), None)
    if project:
        win.open_project(project, confirm=False)
        app._pending = [f for f in app._pending if f != project]
    elif not win.choose_project(start=True):  # un projet est obligatoire
        return 0
    app.set_window(win)
    for f in files:
        if f != project:
            win.open_path(f)
    win.show()
    return app.exec()

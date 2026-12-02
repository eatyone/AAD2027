"""Langue de l'interface : français (langue d'origine) ou anglais.

Le texte du logiciel est écrit en français. En anglais, chaque texte affiché
passe par `tr()`, qui cherche sa traduction dans `i18n_en.EN` :

- correspondance exacte ;
- sinon modèle avec des parties variables (chaînes f : « {} points ») ;
- sinon ligne par ligne (messages sur plusieurs lignes).

Les textes posés après coup (setText, setToolTip, addItem…) sont traduits au
passage grâce à `install()`, qui enveloppe ces méthodes de Qt. Les textes
donnés à la construction des widgets (QLabel("…")) sont traduits par
`retranslate(fenêtre)`, qui garde aussi le français d'origine : on peut
changer de langue sans relancer l'application.
"""
from __future__ import annotations

import re
from functools import lru_cache

LANGS = {"fr": "Français", "en": "English"}
_lang = "fr"
_SRC = "_i18n_src"                     # propriété Qt : texte français d'origine
_ITEM_ROLE = 0x0100 + 77               # Qt.UserRole + 77 : texte d'origine d'un élément


def lang() -> str:
    return _lang


def set_lang(code: str) -> None:
    global _lang
    _lang = code if code in LANGS else "fr"
    _translate.cache_clear()


# ------------------------------------------------------------------ traduction
def _table():
    from .i18n_en import EN
    return EN


@lru_cache(maxsize=1)
def _patterns():
    """Modèles avec parties variables : (regex, gabarit anglais)."""
    out = []
    for fr, en in _table().items():
        if "{}" not in fr.replace("{{", "").replace("}}", ""):
            continue
        parts = re.split(r"(\{\})", fr.replace("{{", "\0").replace("}}", "\1"))
        rx, n = "", 0
        for p in parts:
            if p == "{}":
                rx += "(.*?)"
                n += 1
            else:
                rx += re.escape(p.replace("\0", "{").replace("\1", "}"))
        # les plus longs d'abord : le modèle le plus précis gagne
        out.append((len(fr) - 2 * n, re.compile(rx + r"\Z", re.S), en, n))
    out.sort(key=lambda t: -t[0])
    return [(rx, en, n) for _l, rx, en, n in out]


def _fill(en: str, groups) -> str:
    """Remplit le gabarit anglais : {} dans l'ordre, ou {0} {1}… réordonnés."""
    vals = [tr(g) if re.search(r"[A-Za-zÀ-ÿ]{3,}", g or "") else g for g in groups]
    try:
        if re.search(r"\{\d+\}", en):
            return en.format(*vals)
        return en.replace("{{", "\0").replace("}}", "\1").replace("{}", "\2").replace(
            "{", "{{").replace("}", "}}").replace("\2", "{}").replace(
            "\0", "{{").replace("\1", "}}").format(*vals)
    except (IndexError, KeyError, ValueError):
        return en


@lru_cache(maxsize=8192)
def _translate(text: str) -> str:
    table = _table()
    hit = table.get(text)
    if hit is not None:
        return hit
    core = text.strip()
    if core != text and core in table:                 # espaces autour
        return text.replace(core, table[core])
    if not re.search(r"[A-Za-zÀ-ÿ]{2,}", text):
        return text
    m = re.fullmatch(r"(.*?\S)(\s+[✓✔•…]+)", text, re.S)       # « Texte  ✓ »
    if m and _translate(m.group(1)) != m.group(1):
        return _translate(m.group(1)) + m.group(2)
    m = re.fullmatch(r"([^\w\s(«“]+\s+)(.+)", text, re.S)      # « ▭ Paysage »
    if m and _translate(m.group(2)) != m.group(2):
        return m.group(1) + _translate(m.group(2))
    for rx, en, n in _patterns():
        m = rx.match(text)
        if m:
            return _fill(en, m.groups())
    if "\n" in text:                                    # ligne par ligne
        lines = text.split("\n")
        out = [_translate(line) for line in lines]
        if out != lines:
            return "\n".join(out)
    for sep in (" ; ", " — ", " · ", " › ", ", "):             # morceaux de phrase, listes
        if sep in text:
            bits = text.split(sep)
            out = [_translate(b) for b in bits]
            if out != bits:
                return sep.join(out)
    return text


def tr(text):
    """Traduit un texte de l'interface dans la langue choisie."""
    if _lang == "fr" or not isinstance(text, str) or not text:
        return text
    return _translate(text)


# --------------------------------------------------- enveloppes des méthodes Qt
_installed = False


def install() -> None:
    """Enveloppe les méthodes de Qt qui posent du texte (une seule fois)."""
    global _installed
    if _installed:
        return
    _installed = True
    from PySide6.QtGui import QAction, QPainter
    from PySide6.QtWidgets import (QAbstractButton, QComboBox, QDialog, QFileDialog,
                                   QGroupBox, QLabel, QLineEdit, QListWidgetItem, QMenu,
                                   QMenuBar, QMessageBox, QTabWidget, QWidget)

    def keep_src(obj, text):
        try:
            obj.setProperty(_SRC, text)
        except (AttributeError, RuntimeError):
            pass

    def wrap_text(cls, name):
        orig = getattr(cls, name)

        def f(self, text, *a, _orig=orig):
            if isinstance(text, str):
                keep_src(self, text)
                text = tr(text)
            return _orig(self, text, *a)
        setattr(cls, name, f)

    for cls, name in ((QLabel, "setText"), (QAbstractButton, "setText"),
                      (QGroupBox, "setTitle"), (QLineEdit, "setPlaceholderText"),
                      (QMenu, "setTitle")):
        wrap_text(cls, name)

    # infobulles et titres : on garde l'original dans une autre propriété
    for cls, name, prop in ((QWidget, "setToolTip", "_i18n_tip"),
                            (QWidget, "setWindowTitle", "_i18n_title"),
                            (QAction, "setToolTip", "_i18n_tip")):
        orig = getattr(cls, name)

        def f(self, text, _orig=orig, _prop=prop):
            if isinstance(text, str):
                try:
                    self.setProperty(_prop, text)
                except (AttributeError, RuntimeError):
                    pass
                text = tr(text)
            return _orig(self, text)
        setattr(cls, name, f)

    orig_qa_settext = QAction.setText

    def qa_settext(self, text):
        keep_src(self, text)
        return orig_qa_settext(self, tr(text))
    QAction.setText = qa_settext

    for cls, name in ((QMenu, "addMenu"), (QMenuBar, "addMenu"), (QMenu, "addAction"),
                      (QMenuBar, "addAction")):
        orig = getattr(cls, name)

        def f(self, *a, _orig=orig, **k):
            a = list(a)
            for i, x in enumerate(a[:2]):
                if isinstance(x, str):
                    src = x
                    a[i] = tr(x)
                    res = _orig(self, *a, **k)
                    obj = res.menuAction() if isinstance(res, QMenu) else res
                    keep_src(obj, src)
                    return res
            return _orig(self, *a, **k)
        setattr(cls, name, f)

    # menus déroulants : texte d'origine gardé dans un rôle de l'élément
    orig_add, orig_set = QComboBox.addItem, QComboBox.setItemText
    orig_insert = QComboBox.insertItem

    def add_item(self, *a, **k):
        a = list(a)
        i = 1 if a and not isinstance(a[0], str) else 0       # (icône, texte, …)
        src = a[i] if len(a) > i and isinstance(a[i], str) else None
        if src is not None:
            a[i] = tr(src)
        orig_add(self, *a, **k)
        if src is not None:
            self.setItemData(self.count() - 1, src, _ITEM_ROLE)

    def insert_item(self, index, *a, **k):
        a = list(a)
        i = 1 if a and not isinstance(a[0], str) else 0
        src = a[i] if len(a) > i and isinstance(a[i], str) else None
        if src is not None:
            a[i] = tr(src)
        orig_insert(self, index, *a, **k)
        if src is not None:
            self.setItemData(index, src, _ITEM_ROLE)

    def set_item_text(self, index, text):
        self.setItemData(index, text, _ITEM_ROLE)
        orig_set(self, index, tr(text))
    QComboBox.addItem, QComboBox.insertItem, QComboBox.setItemText = \
        add_item, insert_item, set_item_text

    orig_li = QListWidgetItem.setText

    def li_settext(self, text):
        self.setData(_ITEM_ROLE, text)
        orig_li(self, tr(text))
    QListWidgetItem.setText = li_settext

    orig_tab_add, orig_tab_set = QTabWidget.addTab, QTabWidget.setTabText

    def tab_add(self, w, *a):
        a = list(a)
        src = a[-1] if a and isinstance(a[-1], str) else None
        if src is not None:
            a[-1] = tr(src)
        i = orig_tab_add(self, w, *a)
        if src is not None:
            self.tabBar().setTabData(i, src)
        return i

    def tab_set(self, i, text):
        self.tabBar().setTabData(i, text)
        orig_tab_set(self, i, tr(text))
    QTabWidget.addTab, QTabWidget.setTabText = tab_add, tab_set

    from PySide6.QtWidgets import QTabBar
    orig_bar_add, orig_bar_set = QTabBar.addTab, QTabBar.setTabText

    def bar_add(self, *a):
        a = list(a)
        src = a[-1] if a and isinstance(a[-1], str) else None
        if src is not None:
            a[-1] = tr(src)
        i = orig_bar_add(self, *a)
        if src is not None:
            self.setTabData(i, src)
        return i

    def bar_set(self, i, text):
        self.setTabData(i, text)
        orig_bar_set(self, i, tr(text))
    QTabBar.addTab, QTabBar.setTabText = bar_add, bar_set

    # boîtes de message et de fichiers : titre, texte, filtres
    for name in ("information", "warning", "critical", "question"):
        orig = getattr(QMessageBox, name)

        def f(parent, title, text, *a, _orig=orig, **k):
            return _orig(parent, tr(title), tr(text), *a, **k)
        setattr(QMessageBox, name, staticmethod(f))
    orig_mb_text = QMessageBox.setText
    QMessageBox.setText = lambda self, t, _o=orig_mb_text: _o(self, tr(t))
    orig_mb_inf = QMessageBox.setInformativeText
    QMessageBox.setInformativeText = lambda self, t, _o=orig_mb_inf: _o(self, tr(t))
    orig_mb_add = QMessageBox.addButton

    def mb_add(self, *a):
        a = list(a)
        if a and isinstance(a[0], str):
            a[0] = tr(a[0])
        return orig_mb_add(self, *a)
    QMessageBox.addButton = mb_add

    for name in ("getOpenFileName", "getOpenFileNames", "getSaveFileName",
                 "getExistingDirectory"):
        orig = getattr(QFileDialog, name)

        def f(*a, _orig=orig, **k):
            a = list(a)
            for i in (1, 3):                     # légende, filtre
                if len(a) > i and isinstance(a[i], str):
                    a[i] = tr(a[i])
            for key in ("caption", "filter"):
                if isinstance(k.get(key), str):
                    k[key] = tr(k[key])
            return _orig(*a, **k)
        setattr(QFileDialog, name, staticmethod(f))
    orig_nf = QFileDialog.setNameFilter
    QFileDialog.setNameFilter = lambda self, t, _o=orig_nf: _o(self, tr(t))

    # texte dessiné sur le canevas
    orig_dt = QPainter.drawText

    def draw_text(self, *a):
        a = list(a)
        for i, x in enumerate(a):
            if isinstance(x, str):
                a[i] = tr(x)
        return orig_dt(self, *a)
    QPainter.drawText = draw_text

    # dialogues : traduits juste avant d'apparaître
    orig_exec = QDialog.exec

    def dlg_exec(self, *a):
        retranslate(self)
        return orig_exec(self, *a)
    QDialog.exec = dlg_exec


# --------------------------------------------- retraduire une fenêtre construite
def retranslate(root) -> None:
    """(Re)met dans la langue choisie tous les textes de `root` et de ses
    enfants, à partir du français d'origine (gardé au premier passage)."""
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import (QAbstractButton, QComboBox, QGroupBox, QLabel, QLineEdit,
                                   QListWidget, QMainWindow, QTabBar, QTabWidget, QWidget)
    try:
        from shiboken6 import isValid
    except ImportError:                                   # pragma: no cover
        def isValid(_o):
            return True

    def src_of(obj, prop, current):
        v = obj.property(prop)
        if v is None:
            obj.setProperty(prop, current)
            v = current
        return v

    widgets = [root, *root.findChildren(QWidget)]
    for w in widgets:
        if not isValid(w):
            continue
        tip = w.toolTip()
        if tip or w.property("_i18n_tip") is not None:
            QWidget.setToolTip(w, src_of(w, "_i18n_tip", tip))
        if isinstance(w, (QLabel, QAbstractButton)):
            t = w.text()
            if t or w.property(_SRC) is not None:
                w.setText(src_of(w, _SRC, t))
        elif isinstance(w, QGroupBox):
            w.setTitle(src_of(w, _SRC, w.title()))
        elif isinstance(w, QLineEdit):
            ph = w.placeholderText()
            if ph or w.property(_SRC) is not None:
                w.setPlaceholderText(src_of(w, _SRC, ph))
        if isinstance(w, QComboBox):
            for i in range(w.count()):
                src = w.itemData(i, _ITEM_ROLE)
                if src is None:
                    src = w.itemText(i)
                w.setItemText(i, src)
        elif isinstance(w, QListWidget):
            for i in range(w.count()):
                it = w.item(i)
                src = it.data(_ITEM_ROLE)
                it.setText(src if isinstance(src, str) else it.text())
        elif isinstance(w, QTabBar) and not isinstance(w.parentWidget(), QTabWidget):
            for i in range(w.count()):
                src = w.tabData(i)
                if not isinstance(src, str):
                    src = w.tabText(i)
                w.setTabText(i, src)
        elif isinstance(w, QTabWidget):
            bar = w.tabBar()
            for i in range(w.count()):
                src = bar.tabData(i)
                if not isinstance(src, str):
                    src = w.tabText(i)
                w.setTabText(i, src)
        if isinstance(w, (QMainWindow,)) or w is root:
            title = w.windowTitle()
            if title or w.property("_i18n_title") is not None:
                w.setWindowTitle(src_of(w, "_i18n_title", title))
    for a in root.findChildren(QAction):
        if not isValid(a):
            continue
        t = a.text()
        if t or a.property(_SRC) is not None:
            a.setText(src_of(a, _SRC, t))

# -*- mode: python ; coding: utf-8 -*-
# Recette PyInstaller : fabrique AAD2027.app (macOS) ou un dossier AAD2027 (Linux/Windows).
# Lancer depuis la racine du projet :  pyinstaller packaging/AAD2027.spec

import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT))
from assistant_artistique import __version__  # noqa: E402

ICON = ROOT / "packaging" / "AAD2027.icns"            # macOS
ICON_WIN = ROOT / "packaging" / "AAD2027.ico"         # Windows

# modèle de détourage IA embarqué s'il a été téléchargé (voir build_macos.sh) ;
# sinon l'application proposera de le télécharger au premier usage
MODEL = ROOT / "models" / "silueta.onnx"
datas = [(str(MODEL), "models")] if MODEL.exists() else []

a = Analysis(
    [str(ROOT / "run_app.py")],
    pathex=[str(ROOT)],
    datas=datas,
    excludes=["tkinter", "matplotlib", "pandas", "IPython", "pytest",
              "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
              "PySide6.Qt3DCore", "PySide6.QtQuick", "PySide6.QtQml",
              "PySide6.QtMultimedia", "PySide6.QtPdf"],
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz, a.scripts,
    [("X utf8", None, "OPTION")],   # textes en UTF-8 partout (sinon cp1252 sous Windows)
    exclude_binaries=True,
    name="AAD2027",
    console=False,            # pas de fenêtre de terminal
    disable_windowed_traceback=True,   # pas de boîte d'erreur bloquante (Windows)
    argv_emulation=False,     # les fichiers ouverts via le Finder arrivent par QFileOpenEvent
    icon=str(ICON_WIN) if sys.platform == "win32" and ICON_WIN.exists() else None,
)

coll = COLLECT(exe, a.binaries, a.datas, name="AAD2027")

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="AAD2027.app",
        icon=str(ICON) if ICON.exists() else None,
        bundle_identifier="fr.eatyone.assistant-artistique",
        version=__version__,
        info_plist={
            "CFBundleDisplayName": "AAD2027",
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "11.0",
            "CFBundleDocumentTypes": [
                {
                    "CFBundleTypeName": "Image",
                    "CFBundleTypeRole": "Viewer",
                    "LSItemContentTypes": ["public.image"],
                },
                {
                    "CFBundleTypeName": "Dessin SVG",
                    "CFBundleTypeRole": "Editor",
                    "LSItemContentTypes": ["public.svg-image"],
                },
                {
                    "CFBundleTypeName": "Objet 3D STL",
                    "CFBundleTypeRole": "Viewer",
                    "LSItemContentTypes": ["public.standard-tesselated-geometry-format"],
                    "CFBundleTypeExtensions": ["stl"],
                },
                {
                    "CFBundleTypeName": "Projet AAD2027",
                    "CFBundleTypeRole": "Editor",
                    "LSHandlerRank": "Owner",
                    "LSItemContentTypes": ["fr.eatyone.projet"],
                    "CFBundleTypeExtensions": ["AAD", "aad", "eatyone"],
                },
            ],
            # le format de projet .AAD (double-clic dans le Finder)
            "UTExportedTypeDeclarations": [{
                "UTTypeIdentifier": "fr.eatyone.projet",
                "UTTypeDescription": "Projet AAD2027",
                "UTTypeConformsTo": ["public.data", "public.zip-archive"],
                "UTTypeTagSpecification": {"public.filename-extension": ["AAD", "aad", "eatyone"]},
            }],
        },
    )

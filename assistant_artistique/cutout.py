"""Détourage : remplace le fond par du blanc autour du (des) sujet(s) principal(aux).

Deux méthodes :

- « ai » : réseau de détection de sujet U²-Net (modèle « silueta », 43 Mo,
  licence Apache 2.0) exécuté avec onnxruntime. Fonctionne sur la plupart des
  photos (personnes, animaux, objets). Le modèle est cherché dans l'application,
  puis dans le dossier utilisateur ; sinon il est téléchargé une fois.
- « grabcut » : algorithme GrabCut d'OpenCV, sans modèle ni téléchargement.
  Il suppose que le sujet est à l'intérieur d'un cadre (marge réglable) et
  fonctionne bien quand le fond est assez uniforme.

Le calcul produit un masque « brut » (0 = fond, 1 = sujet). Les réglages de
finition (seuil, marge, adoucissement, nettoyage) s'appliquent ensuite
instantanément, sans recalculer le masque.
"""

from __future__ import annotations

import os
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

MODEL_NAME = "silueta.onnx"
MODEL_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/silueta.onnx"
MODEL_SIZE = 44_173_029            # octets, pour vérifier le téléchargement
MODEL_INPUT = 320
METHODS = ("ai", "grabcut")


# --------------------------------------------------------------------------
# Modèle
# --------------------------------------------------------------------------

def user_model_dir() -> Path:
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home()))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / "AAD2027" / "models"


def model_candidates() -> list[Path]:
    """Où chercher le modèle : variable d'environnement, application, dossier utilisateur."""
    paths = []
    for var in ("AAD2027_MODEL", "EATYONE_MODEL"):
        if os.environ.get(var):
            paths.append(Path(os.environ[var]))
    bundle = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    paths += [bundle / "models" / MODEL_NAME,
              Path(__file__).resolve().parent.parent / "models" / MODEL_NAME,
              user_model_dir() / MODEL_NAME,
              user_model_dir().parent.parent / "EATYone" / "models" / MODEL_NAME]  # ancien nom
    return paths


def find_model() -> Path | None:
    for p in model_candidates():
        if p.is_file() and p.stat().st_size > 1_000_000:
            return p
    return None


def ai_available() -> bool:
    try:
        import onnxruntime  # noqa: F401
    except ImportError:
        return False
    return True


def download_model(progress: Callable[[float], None] | None = None) -> Path:
    """Télécharge le modèle dans le dossier utilisateur (une seule fois)."""
    dest = user_model_dir() / MODEL_NAME
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    with urllib.request.urlopen(MODEL_URL, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or MODEL_SIZE)
        done = 0
        while chunk := r.read(1 << 16):
            f.write(chunk)
            done += len(chunk)
            if progress:
                progress(done / total)
    if tmp.stat().st_size < 1_000_000:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("Téléchargement du modèle incomplet.")
    tmp.replace(dest)
    return dest


_session_cache: dict[str, object] = {}


def _session(model: Path):
    import onnxruntime as ort
    key = str(model)
    if key not in _session_cache:
        _session_cache[key] = ort.InferenceSession(key, providers=["CPUExecutionProvider"])
    return _session_cache[key]


# --------------------------------------------------------------------------
# Calcul du masque brut
# --------------------------------------------------------------------------

def mask_ai(img: np.ndarray, model: Path | None = None) -> np.ndarray:
    """Masque 0..1 (H, W) avec U²-Net."""
    model = model or find_model()
    if model is None:
        raise RuntimeError("Modèle de détourage introuvable : téléchargez-le d'abord.")
    h, w = img.shape[:2]
    x = cv2.resize(img, (MODEL_INPUT, MODEL_INPUT), interpolation=cv2.INTER_AREA)
    x = x.astype(np.float32)
    x /= max(float(x.max()), 1e-6)
    x = (x - np.array([0.485, 0.456, 0.406], np.float32)) / np.array([0.229, 0.224, 0.225],
                                                                     np.float32)
    x = x.transpose(2, 0, 1)[None]
    sess = _session(model)
    out = sess.run(None, {sess.get_inputs()[0].name: x})[0][0, 0]
    lo, hi = float(out.min()), float(out.max())
    out = (out - lo) / max(hi - lo, 1e-6)
    return cv2.resize(out, (w, h), interpolation=cv2.INTER_LINEAR).clip(0, 1)


def mask_grabcut(img: np.ndarray, margin: float = 0.05, iterations: int = 5,
                 work_size: int = 500) -> np.ndarray:
    """Masque 0..1 avec GrabCut ; le sujet doit être dans le cadre réduit de `margin`."""
    h, w = img.shape[:2]
    s = min(1.0, work_size / max(h, w))
    small = cv2.resize(img, (max(2, round(w * s)), max(2, round(h * s))),
                       interpolation=cv2.INTER_AREA) if s < 1 else img.copy()
    sh, sw = small.shape[:2]
    mx, my = max(1, round(sw * margin)), max(1, round(sh * margin))
    rect = (mx, my, max(1, sw - 2 * mx), max(1, sh - 2 * my))
    mask = np.zeros((sh, sw), np.uint8)
    bgd, fgd = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    bgr = cv2.cvtColor(small, cv2.COLOR_RGB2BGR)
    cv2.grabCut(bgr, mask, rect, bgd, fgd, max(1, iterations), cv2.GC_INIT_WITH_RECT)
    fg = np.isin(mask, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.float32)
    return cv2.resize(fg, (w, h), interpolation=cv2.INTER_LINEAR).clip(0, 1)


def compute_mask(img: np.ndarray, method: str = "ai", margin: float = 0.05,
                 iterations: int = 5) -> np.ndarray:
    if method == "ai":
        return mask_ai(img)
    if method == "grabcut":
        return mask_grabcut(img, margin, iterations)
    raise ValueError(f"Méthode inconnue : {method} (choix : {', '.join(METHODS)})")


# --------------------------------------------------------------------------
# Finition et fond blanc
# --------------------------------------------------------------------------

@dataclass
class Finish:
    threshold: float = 0.5     # 0..1 : au-dessus, c'est le sujet
    grow: int = 0              # px : >0 élargit le sujet, <0 le resserre
    feather: int = 2           # px : adoucissement du bord
    keep_largest: bool = False # ne garder que le plus grand objet
    fill_holes: bool = True    # boucher les trous à l'intérieur des objets
    min_area: float = 0.002    # fraction de l'image : objets plus petits supprimés


def finish_mask(raw: np.ndarray, f: Finish) -> np.ndarray:
    """Masque final 0..1 à partir du masque brut."""
    binary = (raw >= f.threshold).astype(np.uint8)
    h, w = binary.shape
    n, labels, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
    if n > 1:
        areas = stats[1:, cv2.CC_STAT_AREA]
        keep = np.zeros(n, bool)
        if f.keep_largest:
            keep[1 + int(np.argmax(areas))] = True
        else:
            keep[1:] = areas >= f.min_area * h * w
            if not keep.any():
                keep[1 + int(np.argmax(areas))] = True
        binary = keep[labels].astype(np.uint8)
    if f.fill_holes:
        contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        binary = cv2.drawContours(np.zeros_like(binary), contours, -1, 1, cv2.FILLED)
    if f.grow:
        k = 2 * abs(int(f.grow)) + 1
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
        binary = (cv2.dilate if f.grow > 0 else cv2.erode)(binary, kernel)
    alpha = binary.astype(np.float32)
    if f.feather > 0:
        k = 2 * int(f.feather) * 2 + 1
        alpha = cv2.GaussianBlur(alpha, (k, k), f.feather)
    return alpha.clip(0, 1)


def on_white(img: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """Pose l'image sur un fond blanc pur selon le masque."""
    a = alpha[..., None].astype(np.float32)
    out = img.astype(np.float32) * a + 255.0 * (1.0 - a)
    out = np.rint(out).astype(np.uint8)
    out[alpha <= 1e-3] = 255          # fond : blanc exact (masqué par spirale et lignes)
    return out

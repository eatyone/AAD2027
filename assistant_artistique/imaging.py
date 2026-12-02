"""Chargement et filtrage d'image (fileSelected, redim, filtrage du sketch).

Les images sont manipulées comme des tableaux numpy uint8 de forme (H, W, 3).
Les filtres reproduisent ceux de Processing (BLUR, GRAY, POSTERIZE).
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from .config import FRAME


def load_image(path: str | Path, orientation: str = "portrait") -> np.ndarray:
    """Charge une image, la tourne pour suivre l'orientation de la feuille et
    la redimensionne.

    - Feuille portrait : une image paysage est tournée de 90° dans le sens
      horaire (rotate(HALF_PI) de Processing).
    - Feuille paysage : une image portrait est tournée de 90° dans le sens
      inverse.
    - Puis elle est redimensionnée comme dans redim().
    """
    img = Image.open(path)
    img.load()
    img = img.convert("RGB")
    if orientation == "landscape":
        if img.height > img.width:
            img = img.transpose(Image.Transpose.ROTATE_90)   # 90° anti-horaire
    elif img.width > img.height:
        img = img.transpose(Image.Transpose.ROTATE_270)  # 90° horaire
    img = redim(img)
    return np.asarray(img, dtype=np.uint8).copy()


ORIGINAL_MAX = 3000      # plus grand côté gardé de la photo d'origine (cadrage)


def load_original(path: str | Path, orientation: str = "portrait") -> np.ndarray:
    """Photo d'origine pour le cadrage : sens EXIF appliqué, tournée d'un quart
    de tour pour suivre la feuille (comme load_image), réduite à ORIGINAL_MAX."""
    from PIL import ImageOps
    with Image.open(path) as im:
        img = ImageOps.exif_transpose(im).convert("RGB")
    if orientation == "landscape":
        if img.height > img.width:
            img = img.transpose(Image.Transpose.ROTATE_90)
    elif img.width > img.height:
        img = img.transpose(Image.Transpose.ROTATE_270)
    k = ORIGINAL_MAX / max(img.size)
    if k < 1:
        img = img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))),
                         Image.Resampling.LANCZOS)
    return np.asarray(img, dtype=np.uint8).copy()


def frame_image(original: np.ndarray, rotation: float = 0.0, crop=None) -> np.ndarray:
    """Image de travail : la photo d'origine tournée (degrés, sens horaire, le
    coin ajouté est blanc), recadrée (`crop` = x0, y0, x1, y1 en fractions de
    l'image tournée) puis redimensionnée comme redim()."""
    img = Image.fromarray(original)
    if rotation % 360:
        img = img.rotate(-rotation, resample=Image.Resampling.BICUBIC, expand=True,
                         fillcolor=(255, 255, 255))
    if crop is not None:
        x0, y0, x1, y1 = crop
        w, h = img.size
        box = (int(round(x0 * w)), int(round(y0 * h)), int(round(x1 * w)), int(round(y1 * h)))
        if box[2] - box[0] >= 2 and box[3] - box[1] >= 2:
            img = img.crop(box)
    return np.asarray(redim(img), dtype=np.uint8).copy()


def redim(img: Image.Image) -> Image.Image:
    """Redimensionne comme redim() : hauteur 900, ou 800x800 pour un grand carré."""
    w, h = img.size
    if w > h:
        new_w, new_h = FRAME, round(h * FRAME / w)
    elif w == h and w > 800:
        new_w, new_h = 800, 800
    else:
        new_w, new_h = round(w * FRAME / h), FRAME
    if (new_w, new_h) == (w, h):
        return img
    return img.resize((max(1, new_w), max(1, new_h)), Image.Resampling.LANCZOS)


# --------------------------------------------------------------------------
# Réglages de l'image importée
# --------------------------------------------------------------------------

def adjustment_lut(brightness: float = 0.0, contrast: float = 0.0,
                   exposure: float = 0.0) -> np.ndarray:
    """Table de correspondance 256 valeurs pour les trois réglages, dans l'ordre :

    - exposure (IL, -3..+3) : multiplie la lumière par 2^IL, calculé en
      lumière linéaire (comme un temps de pose) ; +1 = deux fois plus de lumière ;
    - contrast (-100..+100) : étire ou resserre les valeurs autour du gris moyen ;
      -100 = gris uniforme, +100 = contraste ×4 ;
    - brightness (-100..+100) : éclaircit ou assombrit uniformément (±128).
    """
    v = np.arange(256, dtype=np.float64) / 255.0
    if exposure:
        lin = np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)
        lin = np.clip(lin * 2.0 ** exposure, 0.0, 1.0)
        v = np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055)
    v = v * 255.0
    if contrast:
        v = (v - 127.5) * ((100.0 + contrast) / 100.0) ** 2 + 127.5
    if brightness:
        v = v + brightness * 1.28
    return np.clip(np.rint(v), 0, 255).astype(np.uint8)


def adjust(img: np.ndarray, brightness: float = 0.0, contrast: float = 0.0,
           exposure: float = 0.0) -> np.ndarray:
    """Applique luminosité, contraste et exposition (neutres à 0)."""
    if not (brightness or contrast or exposure):
        return img
    return adjustment_lut(brightness, contrast, exposure)[img]


# --------------------------------------------------------------------------
# Filtres façon Processing
# --------------------------------------------------------------------------

def blur(img: np.ndarray, radius: float) -> np.ndarray:
    """Flou de Processing (PImage.filter(BLUR, r)).

    Noyau séparable de rayon int(r * 3.5), poids (rayon - |i|)², bords
    renormalisés. r = 0 ne change rien.
    """
    k_radius = int(radius * 3.5)
    k_radius = 1 if k_radius < 1 else min(k_radius, 248)
    if k_radius == 1:
        return img.copy()
    i = np.arange(-(k_radius - 1), k_radius)
    kernel = ((k_radius - np.abs(i)) ** 2).astype(np.float32)

    src = img.astype(np.float32)
    ones = np.ones(img.shape[:2], np.float32)
    opts = dict(borderType=cv2.BORDER_CONSTANT)
    num = cv2.sepFilter2D(src, -1, kernel, kernel, **opts)
    den = cv2.sepFilter2D(ones, -1, kernel, kernel, **opts)
    if num.ndim == 3:
        den = den[..., None]
    return np.clip(num / den, 0, 255).astype(np.uint8)


def gray(img: np.ndarray) -> np.ndarray:
    """Niveaux de gris de Processing : (77 R + 151 G + 28 B) >> 8, sur 3 canaux."""
    c = img.astype(np.int32)
    lum = (77 * c[..., 0] + 151 * c[..., 1] + 28 * c[..., 2]) >> 8
    lum = lum.astype(np.uint8)
    return np.stack([lum, lum, lum], axis=-1)


def posterize(img: np.ndarray, levels: int) -> np.ndarray:
    """Postérisation de Processing : (((v * n) >> 8) * 255) / (n - 1)."""
    levels = int(levels)
    if not 2 <= levels <= 255:
        raise ValueError("posterize : le nombre de niveaux doit être entre 2 et 255")
    v = img.astype(np.int32)
    out = (((v * levels) >> 8) * 255) // (levels - 1)
    return out.astype(np.uint8)


def filtrage(img: np.ndarray, blur_value: float, posterize_value: float) -> np.ndarray:
    """Flou, puis niveaux de gris, puis postérisation (fonction filtrage)."""
    out = blur(img, blur_value)
    out = gray(out)
    out = posterize(out, int(posterize_value))
    return out


def brightness(rgb: np.ndarray) -> np.ndarray:
    """Luminosité HSB de Processing : max(R, G, B), entre 0 et 255."""
    return rgb.max(axis=-1)

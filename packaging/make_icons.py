"""Dessine l'icône d'AAD2027 (une spirale ondulée, comme un tracé du traceur)
et l'enregistre aux formats de chaque système :
AAD2027.png (Linux), AAD2027.ico (Windows), AAD2027.icns (macOS).

    python packaging/make_icons.py
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

HERE = Path(__file__).parent


def draw(size: int = 1024) -> Image.Image:
    s = 4                                            # suréchantillonnage (anticrénelage)
    n = size * s
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = n * 0.47
    c = n / 2
    d.rounded_rectangle([c - r, c - r, c + r, c + r], radius=n * 0.2,
                        fill=(16, 37, 66, 255))      # fond bleu nuit (couleur de l'interface)
    d.rounded_rectangle([c - r * 0.86, c - r * 0.86, c + r * 0.86, c + r * 0.86],
                        radius=n * 0.15, fill=(250, 248, 242, 255))   # feuille
    # spirale d'Archimède dont l'onde grossit vers le centre (« zone sombre »)
    t = np.linspace(0, 2 * np.pi * 6.2, 9000)
    rad = n * 0.012 + n * 0.0565 * t / (2 * np.pi)
    amp = n * 0.011 * (1 + 2.2 * np.exp(-t / 9))
    wave = amp * np.sin(t * 22)
    x = c + (rad + wave) * np.cos(t)
    y = c + (rad + wave) * np.sin(t)
    keep = rad < r * 0.78
    pts = list(zip(x[keep], y[keep]))
    d.line(pts, fill=(16, 37, 66, 255), width=max(1, int(n * 0.006)), joint="curve")
    # pointe du stylo (orange, la couleur de sélection)
    px, py = pts[-1]
    d.ellipse([px - n * 0.03, py - n * 0.03, px + n * 0.03, py + n * 0.03],
              fill=(240, 120, 0, 255))
    return img.resize((size, size), Image.LANCZOS)


def main():
    big = draw(1024)
    big.save(HERE / "AAD2027.png")
    big.save(HERE / "AAD2027.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64),
                                          (128, 128), (256, 256)])
    big.save(HERE / "AAD2027.icns")
    print("Icônes écrites dans", HERE)


if __name__ == "__main__":
    main()

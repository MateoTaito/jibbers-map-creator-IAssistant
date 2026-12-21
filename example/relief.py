"""Terreno ficticio georreferenciado para ensayar el flujo GeoTIFF.

Genera el sector esquiable de 512 m (`relieve.tif`) y un contexto regional de
14,5 km (`horizonte.tif`) con cordales que alimentan el horizonte lejano.
"""

from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

ORIGIN = (350000, 6300000)


def smoothstep(a):
    a = np.clip(a, 0, 1)
    return a * a * (3 - 2 * a)


def height(x, z):
    """Cota sintética: valle suave entre dos riscos y cordales exteriores."""
    x, z = np.asarray(x, dtype=float), np.asarray(z, dtype=float)
    h = 1800 + 0.18 * z + 5 * np.sin((x - 256) / 65) + 3 * np.cos(z / 80) * np.sin(x / 60)
    # Risco occidental y oriental dentro del sector: cara empinada y meseta.
    # Se desvanecen fuera de su franja para no formar muros rectos en el horizonte.
    zone = smoothstep((z + 180) / 180) * smoothstep((780 - z) / 180)
    west = smoothstep((105 - x) / 85) * smoothstep((x + 260) / 220)
    east = smoothstep((x - 407) / 80) * smoothstep((820 - x) / 220)
    h += zone * 125 * west * (0.85 + 0.15 * np.cos(z / 140))
    h += zone * 95 * east * (0.85 + 0.15 * np.sin(z / 120 + 0.8))
    # Fuera del sector: cordales orgánicos de cientos de metros. No alteran el valle.
    r = np.hypot(x - 256, z - 256)
    outer = smoothstep((r - 420) / 1200)
    h += outer * (
        340
        + 240 * np.sin((x + 0.7 * z) / 1300)
        + 160 * np.cos((z - 0.4 * x) / 900)
        + 80 * np.sin(x / 470 + z / 610 + 1)
    )
    return h


def write(name, left, top, step, cols, rows):
    xs = left + (np.arange(cols) + 0.5) * step - ORIGIN[0]
    zs = top - (np.arange(rows) + 0.5) * step - ORIGIN[1]
    grid = height(xs[None, :], zs[:, None]).astype("float32")
    with rasterio.open(
        Path(__file__).with_name(name),
        "w",
        driver="GTiff",
        width=cols,
        height=rows,
        count=1,
        dtype="float32",
        crs="EPSG:32719",
        transform=from_origin(left, top, step, step),
        compress="deflate",
    ) as dst:
        dst.write(grid, 1)
    return grid


if __name__ == "__main__":
    sector = write("relieve.tif", 349980, 6300532, 8, 69, 69)
    # Centro del sector: (350256, 6300256). Radio de 7,26 km con paso de 60 m.
    context = write("horizonte.tif", 342996, 6307516, 60, 243, 243)
    print(
        f"Sector {sector.min():.1f}..{sector.max():.1f} m; "
        f"contexto {context.min():.1f}..{context.max():.1f} m"
    )

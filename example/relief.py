"""Terreno ficticio georreferenciado para ensayar el flujo GeoTIFF."""

from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

z, x = np.mgrid[528:-17:-8, -16:529:8]
h = 1800 + 0.18 * z + 5 * np.sin((x - 256) / 65) + 3 * np.cos(z / 80) * np.sin(x / 60)
with rasterio.open(
    Path(__file__).with_name("relieve.tif"),
    "w",
    driver="GTiff",
    width=h.shape[1],
    height=h.shape[0],
    count=1,
    dtype="float32",
    crs="EPSG:32719",
    transform=from_origin(349980, 6300532, 8, 8),
) as dst:
    dst.write(h.astype("float32"), 1)

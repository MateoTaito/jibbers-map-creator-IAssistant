"""Comprueba el sector generado o reexportado contra su trazado."""

import argparse
import io
import json
from pathlib import Path

import numpy as np
from audit import audit, blob, require, rows
from PIL import Image
from scipy.ndimage import map_coordinates
from sdk import Terrain, crossfall_degrees
from shapely.geometry import LineString


def check(data, cfg):
    report = audit(data, False)
    require(report["custom"] >= 2 * len(cfg["runs"]), "Faltan carteles o lotes de balizas")
    require(data["id"] == cfg["map"]["id"] and data["version"] == "0.5", "ID o formato")
    (ch,) = rows(data, "chunks")
    n = ch["heightmap-resolution"]
    side = cfg["side_m"]
    require(
        n == cfg["resolution"]
        and ch["size-x"] == ch["size-z"] == side
        and ch["position-x"] == ch["position-z"] == 0,
        "Extensión incorrecta",
    )
    h = np.frombuffer(blob(ch["terrain-data"]), "<u2").reshape(n, n)
    quantum = ch["size-y"] / 65535
    require(quantum > 0, "Rango vertical")
    t = Terrain(ch["position-y"] + h.astype(float) * quantum, (0, side, 0, side))
    for key in ("snow-mask-2", "snow-mask"):
        mask = ch[key]
        img = Image.open(io.BytesIO(blob(mask["data"])))
        require(mask["linear"] and img.size == (n - 1, n - 1), key)
        img.load()
    alpha = np.asarray(img.convert("RGBA"))[:, :, 3].astype(float) / 255
    require(alpha.max() > 0 and alpha.min() == 0, "Falta contraste de nieve")
    report["runs"] = {}
    for r in cfg["runs"]:
        line = LineString(r["xz"])
        points = line.interpolate(np.linspace(0, line.length, int(np.ceil(line.length)) + 1))
        y = np.array([t.height(p.x, p.y) for p in points])
        rise = float(np.max(y - np.minimum.accumulate(y)))
        angle = float(np.percentile(crossfall_degrees(t, line, r["width"]), 90))
        require(
            y[0] > y[-1] and rise <= 0.5 and angle <= 4,
            f"{r['name']}: subida {rise:.3f} m; p90 lateral {angle:.2f}°",
        )
        report["runs"][r["name"]] = {
            "drop_m": round(float(y[0] - y[-1]), 2),
            "rise_m": round(rise, 3),
            "p90_deg": round(angle, 3),
        }
    for lift, obj, sp in zip(
        cfg["lifts"], rows(ch, "objects"), rows(data, "spawnpoints"), strict=True
    ):
        require(obj["id"] == lift["kind"] and "lift" in obj, "Tipo de remonte")
        base = np.array([obj["position-" + k] for k in "xz"])
        top = base + [obj["lift"]["end-position-" + k] for k in "xz"]
        require(
            np.allclose(base, lift["base"], atol=0.01) and np.allclose(top, lift["top"], atol=0.01),
            "Estaciones desplazadas",
        )
        x, y, z = (sp["position-" + k] for k in "xyz")
        exit_run = next(r for r in cfg["runs"] if r["name"] == lift["exit"])
        start = LineString(exit_run["xz"]).interpolate(5)
        require(
            np.linalg.norm(top - [x, z]) < 60
            and np.allclose([x, z], [start.x, start.y], atol=0.02),
            "Salida fuera de su estación o pista",
        )
        velocity = np.array([sp["velocity-" + k] for k in "xyz"])
        speed = np.linalg.norm(velocity)
        require(
            speed > 0 and np.isclose(speed, lift["speed"], atol=0.01) and velocity[1] <= 0.001,
            "Velocidad de salida",
        )
        direction = velocity[[0, 2]] / np.linalg.norm(velocity[[0, 2]])
        path = np.array([x, z]) + np.arange(26)[:, None] * direction
        snow = map_coordinates(alpha, (path[:, ::-1] / t.dx - 0.5).T, order=1, cval=1)
        profile = np.array([t.height(*p) for p in path]) + snow
        require(
            snow.max() < 0.05
            and profile[0] > profile[-1]
            and max(profile - np.minimum.accumulate(profile)) <= 0.5,
            "Primeros 25 m de salida",
        )
        require(
            abs(y - profile[0] - 0.95 * speed / np.linalg.norm(velocity[[0, 2]])) < 0.04 + quantum,
            "Altura de salida",
        )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("map", type=Path)
    parser.add_argument("config", type=Path)
    args = parser.parse_args()
    print(check(json.loads(args.map.read_bytes()), json.loads(args.config.read_bytes())))

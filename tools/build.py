"""Genera un sector cuadrado desde un DEM y ejes locales en metros."""

import argparse
import json
import math
import re
from pathlib import Path

import numpy as np
import rasterio
import sdk
from check import check
from PIL import Image, ImageDraw, ImageFont
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject
from scipy.ndimage import gaussian_filter1d
from scipy.optimize import isotonic_regression
from shapely.geometry import LineString, Point


def relief(cfg, folder):
    n, side = cfg["resolution"], cfg["side_m"]
    if n not in (257, 513, 1025, 2049, 4097) or side <= 0:
        raise ValueError("Revisa resolución y lado")
    step = side / (n - 1)
    x, z = cfg["origin"]
    h = np.full((n, n), np.nan, dtype=float)
    with rasterio.open(folder / cfg["dem"]) as src:
        crs = rasterio.CRS.from_user_input(cfg["crs"])
        if not crs.is_projected or crs.linear_units_factor[1] != 1:
            raise ValueError("Se requiere un CRS proyectado en metros")
        reproject(
            rasterio.band(src, 1),
            h,
            dst_crs=crs,
            dst_nodata=np.nan,
            dst_transform=from_origin(x - step / 2, z + side + step / 2, step, step),
            resampling=Resampling.bilinear,
        )
    if not np.isfinite(h).all():
        raise ValueError("DEM incompleto: cubre todo el sector y rellena NoData")
    return sdk.Terrain(h[::-1].copy(), (0, side, 0, side))


def grade(t, runs, cfg):
    """Proyecta cada vértice al segmento más cercano; mezcla los cruces."""
    cut, blend, depth = (cfg[k] for k in ("cut_m", "blend_m", "powder_m"))
    if cut <= 0 or blend < 2 * t.dx or not 0 < depth <= 1:
        raise ValueError("Revisa rebaje, transición (≥2 muestras) y nieve (0–1 m)")
    weight, target, cover = (np.zeros_like(t.h) for _ in range(3))
    for r, line in runs:
        radius = r["width"] / 2
        if not r["source"].strip() or radius < 3 * t.dx or not line.is_simple or line.length < 40:
            raise ValueError(f"Eje, ancho o fuente inválida: {r['name']}")
        if not t.bounds.contains(line.buffer(radius + blend)):
            raise ValueError(f"Falta margen en {r['name']}")
        distances = np.linspace(0, line.length, math.ceil(line.length) + 1)
        y = np.array([t.height(p.x, p.y) for p in line.interpolate(distances)])
        if y[0] <= y[-1]:
            raise ValueError(f"Invierte o revisa {r['name']}")
        profile = isotonic_regression(gaussian_filter1d(y, 4, mode="nearest"), increasing=False).x
        area, _, _ = t.patch(line, radius + blend)
        nearest = np.full(t.h[area].shape, np.inf)
        along = np.zeros_like(nearest)
        start = 0
        for a, b in zip(line.coords, list(line.coords)[1:]):
            seg = LineString([a, b])
            if not seg.length:
                raise ValueError("Punto duplicado")
            patch, x, z = t.patch(seg, radius + blend)
            local = tuple(slice(p.start - q.start, p.stop - q.start) for p, q in zip(patch, area))
            dx, dz = np.subtract(b, a) / seg.length
            d = np.clip((x - a[0]) * dx + (z - a[1]) * dz, 0, seg.length)
            offset = np.hypot(x - a[0] - dx * d, z - a[1] - dz * d)
            closer = offset < nearest[local]
            along[local][closer] = start + d[closer]
            nearest[local][closer] = offset[closer]
            start += seg.length
        mix = np.clip(1 - (nearest - radius) / blend, 0, 1)
        mix = mix**2 * (3 - 2 * mix)
        weight[area] += mix
        target[area] += mix * (np.interp(along, distances, profile) - cut)
        np.maximum(cover[area], mix, out=cover[area])
    t.h = t.h * (1 - cover) + target * cover / np.maximum(weight, 1e-12)
    for item in cfg["lifts"]:
        a, b = np.array(item["base"]), np.array(item["top"])
        line = LineString([a, b])
        if not t.bounds.contains(line.buffer(12)) or line.length < 30:
            raise ValueError("Revisa el recorrido del remonte")
        if item["kind"] in ("tbar", "ropetow"):
            patch, x, z = t.patch(line, 8)
            dx, dz = (b - a) / line.length
            d = np.clip((x - a[0]) * dx + (z - a[1]) * dz, 0, line.length)
            dist = np.hypot(x - a[0] - dx * d, z - a[1] - dz * d)
            np.maximum(cover[patch], np.clip((8 - dist) / 4, 0, 1), out=cover[patch])
        for p in (a, b):
            patch, x, z = t.patch(Point(p), 15)
            dist = np.hypot(x - p[0], z - p[1])
            w = np.clip((10 - dist) / 5, 0, 1)
            t.h[patch] += w * (t.height(*p) - t.h[patch])
            np.maximum(cover[patch], np.clip((15 - dist) / 5, 0, 1), out=cover[patch])
    return depth * (1 - cover)


def markings(t, runs, cfg, powder):
    objects, textures = [], {}
    meshes = {"Sign": sdk._pack_mesh("Sign", sdk.sign_mesh())}
    count = 0
    surface = sdk.Terrain(t.h + powder, (0, cfg["side_m"], 0, cfg["side_m"]))
    for i, (r, line) in enumerate(runs):
        spec = cfg["grades"][r["grade"]]
        sign, paint = f"Trail_{i}", f"Paint_{i}"
        textures[sign] = sdk._pack_texture(sdk.sign_image(r["name"], spec))
        textures[paint] = sdk._pack_texture(sdk.bamboo_image(spec["color"]))
        poles = []
        signed = False
        for d in np.arange(6, line.length - 2, 10):
            p = np.array(line.interpolate(d).coords[0])
            f = np.subtract(line.interpolate(d + 1).coords[0], line.interpolate(d - 1).coords[0])
            f /= np.linalg.norm(f)
            for side in (-1, 1):
                x, z = p + side * f[::-1] * [1, -1] * (r["width"] / 2 + 0.5)
                if any(
                    other != line and other.distance(Point(x, z)) < run["width"] / 2 + 2
                    for run, other in runs
                ):
                    continue
                pos = (x, surface.height(x, z), z)
                if not signed and (side == 1 or d > 6):
                    signed = True
                    objects.append(sdk.visual("Sign", sign, pos, math.degrees(math.atan2(*f))))
                else:
                    poles.append(pos)
        if not signed or not poles:
            raise ValueError(f"Sin espacio para señalizar {r['name']}")
        count += len(poles)
        for j in range(0, len(poles), 32):
            batch = np.array(poles[j : j + 32])
            centre = batch.mean(axis=0)
            key = f"Poles_{i}_{j}"
            meshes[key] = sdk._pack_mesh(key, sdk.bamboo_mesh(batch - centre, 1.45, 0.045))
            objects.append(sdk.visual(key, paint, centre))
    return objects, meshes, textures, count


def preview(path, t, runs, cfg, snow=None, barrier_result=None):
    dz, dx = np.gradient(t.h, t.dx)
    shade = np.clip(202 - 110 * dx - 50 * dz, 65, 226)
    rgb = np.stack([shade - 20, shade, shade + 18], axis=-1).astype(float)
    rgb[(t.h % 10) < 0.23] *= 0.85
    if snow is not None:
        red = np.asarray(
            Image.fromarray(snow[..., 0]).resize(
                (t.h.shape[1], t.h.shape[0]), Image.Resampling.BILINEAR
            )
        ).astype(float)
        rock = np.clip(1 - red / 255.0, 0, 1) * 0.78
        stone = np.stack([shade * 0.62 + 34, shade * 0.55 + 25, shade * 0.48 + 20], axis=-1)
        rgb = rgb * (1 - rock[..., None]) + stone * rock[..., None]
    img = Image.fromarray(rgb[::-1].astype("uint8")).resize((768, 768))
    draw = ImageDraw.Draw(img)
    scale = 767 / cfg["side_m"]

    def xy(p):
        return (p[0] * scale, 767 - p[1] * scale)

    for r, line in runs:
        pts = list(map(xy, line.coords))
        color = cfg["grades"][r["grade"]]["color"]
        draw.line(pts, "white", max(6, round(r["width"] * scale)), joint="curve")
        draw.line(pts, color, 5)
        draw.text(
            pts[0],
            r["name"],
            color,
            anchor="mb",
            font=ImageFont.load_default(size=22),
            stroke_width=2,
            stroke_fill="white",
        )
    for lift in cfg["lifts"]:
        pts = [xy(lift[k]) for k in ("base", "top")]
        draw.line(pts, "#203145", 3)
        for p in pts:
            draw.circle(p, 7, "#203145")
    if barrier_result:
        colors = {"wood": "#8b4f25", "net": "#f26b0f", "blue": "#1557e6", "gate": "#f05a28", "metal": "#171a20"}
        for run in barrier_result["runs"]:
            pts = [xy((p[0], p[2])) for p in run["path"]]
            draw.line(pts, colors.get(run["kind"], "#8b4f25"), 3)
        for cabin in barrier_result["cabins"]:
            x, z = cabin["position"][0], cabin["position"][2]
            draw.rectangle((x * scale - 3, 767 - z * scale - 3, x * scale + 3, 767 - z * scale + 3), "#ffd84d", "black", 1)
    draw.rectangle((0, 702, 768, 768), "#15283d")
    draw.text((24, 720), cfg["map"]["name"], "white", font=ImageFont.load_default(size=30))
    draw.text(
        (742, 735),
        f"N ^   /   {cfg['side_m']} m",
        "#a8dce9",
        anchor="rm",
        font=ImageFont.load_default(size=19),
    )
    img.save(path)


def build(config, out):
    cfg = json.loads(config.read_text())
    ident = cfg["map"]["id"]
    if not re.fullmatch("[A-Za-z0-9_-]{1,36}", ident):
        raise ValueError("ID inválido")
    t = relief(cfg, config.parent)
    runs = [(r, LineString(r["xz"])) for r in cfg["runs"]]
    lines = {r["name"]: line for r, line in runs}
    if len(lines) != len(runs) or not cfg["lifts"]:
        raise ValueError("Usa nombres de tramo únicos y al menos un remonte")
    powder = grade(t, runs, cfg)
    rock, off_piste_info = None, {}
    if "off_piste" in cfg:
        from alpine import off_piste_relief

        rock, off_piste_info = off_piste_relief(t, powder, cfg)
    low = math.floor(t.h.min()) - 5
    size = math.ceil(t.h.max()) + 5 - low
    raw = np.rint((t.h - low) * 65535 / size).astype("<u2")
    t.h = low + raw.astype(float) * (size / 65535)
    n = cfg["resolution"] - 1
    snow, flow = sdk.snow_masks(t, powder, n, n)
    objects, spawns, lifts = [], [], []
    for item in cfg["lifts"]:
        line = LineString([item["base"], item["top"]])
        if line.length < 30 or t.height(*item["base"]) >= t.height(*item["top"]):
            raise ValueError("Revisa base y cima")
        if "masts_m" in item:
            distances = sorted(float(v) for v in item["masts_m"])
            if any(not 0 < d < line.length for d in distances):
                raise ValueError(f"Torre fuera del recorrido de {item['name']}")
            masts = [line.interpolate(d) for d in distances]
        else:
            step = float(item.get("mast_spacing_m", 32.0))
            masts = list(
                line.interpolate(np.linspace(0, line.length, math.ceil(line.length / step) + 1)[1:-1])
            )
        lift = sdk.Lift(item["name"], 0, "", item["kind"], line, masts, line)
        opts = {
            "lift_ground_clearance_m": cfg.get("lift_ground_clearance_m", 0.16),
            "mast_ground_clearance_m": cfg.get("mast_ground_clearance_m", 0.12),
            "station_exits": {},
            "exit_speeds_mps": {lift.name: item["speed"]},
        }
        for key in ("lift_clearances_m", "lift_edits", "spawn_height_offset_m"):
            if key in cfg:
                opts[key] = cfg[key]
        lifts.append(lift)
        objects.append(sdk.make_lift(t, opts, lift)[0])
        spawns.append(sdk.spawn_on_piste(t, opts, lift.name, lines[item["exit"]], 5))
    custom, meshes, textures, count = markings(t, runs, cfg, powder)
    barrier_result = {"runs": [], "cabins": [], "gates": 0}
    if cfg.get("barriers"):
        from barriers import make_barriers

        barrier_result = make_barriers(t, snow, cfg, runs, lifts, spawns, custom, meshes, textures)
    landscape = {}
    if "off_piste" in cfg or "horizon" in cfg:
        from alpine import scenery

        landscape = scenery(t, snow, rock, cfg, config.parent, custom, meshes, textures)
    cfg["sector"] = {"size_m": [cfg["side_m"]] * 2}
    data = sdk.make_map(
        cfg, t, low, size, raw.tobytes(), snow, flow, objects, spawns, custom, meshes, textures
    )
    encoded = json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2)
    report = check(json.loads(encoded), cfg)
    report["poles"] = count
    if off_piste_info:
        report["off_piste"] = off_piste_info
    if landscape:
        report["landscape"] = landscape
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{ident}.jbrmap").write_text(encoded + "\n")
    (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    preview(out / "preview.png", t, runs, cfg, snow, barrier_result)
    if "horizon" in cfg:
        from alpine import horizon_preview

        horizon_preview(out / "horizonte.png", cfg, config.parent)
    print(out, report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.config, args.output)

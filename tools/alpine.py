"""Nieve profunda irregular, rocas con colisión, horizonte y muros del sector."""

import numpy as np
import rasterio
import shapely as sh
from PIL import Image
from pyproj import Transformer
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates
from scipy.spatial import ConvexHull, Delaunay
from shapely import LineString, Point
from sdk import _pack_mesh, _pack_texture, visual


def smoothstep(a):
    a = np.clip(a, 0, 1)
    return a * a * (3 - 2 * a)


def _noise(t, rng, wavelength):
    """Ruido suave de media cero y desviación 1 sobre toda la rejilla."""
    if wavelength <= 0:
        raise ValueError("La longitud de onda debe ser positiva")
    rows, cols = t.h.shape
    ny = max(2, round((t.zmax - t.zmin) / wavelength))
    nx = max(2, round((t.xmax - t.xmin) / wavelength))
    grid = rng.standard_normal((ny, nx)).astype("f")
    rr, cc = np.meshgrid(
        np.linspace(0, ny - 1, rows), np.linspace(0, nx - 1, cols), indexing="ij"
    )
    field = map_coordinates(grid, [rr, cc], order=3, mode="nearest").astype("f")
    field -= field.mean()
    return field / max(float(field.std()), 1e-6)


def off_piste_relief(t, powder, cfg):
    """Ondula la nieve profunda y calcula la roca expuesta sin tocar pistas."""
    spec = cfg.get("off_piste")
    if not spec or spec.get("enabled", True) is False:
        return None, {}
    depth = float(cfg["powder_m"])
    free = powder > depth * 0.999
    width, height = t.xmax - t.xmin, t.zmax - t.zmin
    line_clearance = float(spec.get("lift_clearance_m", 10.0))
    for item in cfg["lifts"]:
        line = LineString([item["base"], item["top"]])
        region, x, z = t.patch(line, line_clearance)
        free[region] &= sh.distance(line, sh.points(x, z)) > line_clearance
    for item in spec.get("protect_points", []):
        p, radius = item["xz"], float(item["radius_m"])
        region, x, z = t.patch(Point(p), radius)
        free[region] &= np.hypot(x - p[0], z - p[1]) > radius
    free[0, :] = free[-1, :] = False
    free[:, 0] = free[:, -1] = False
    if not free.any():
        raise ValueError("No hay nieve profunda libre para el relieve fuera de pista")
    distance = distance_transform_edt(free, sampling=(t.dz, t.dx)).astype("f")
    weight = smoothstep(
        (distance - spec.get("edge_in_m", 12.0)) / spec.get("edge_fade_m", 22.0)
    )
    wavelengths = spec.get("wavelengths_m", [24, 9, 4])
    amplitudes = spec.get("amplitudes_m", [0.77, 0.38, 0.14])
    if len(wavelengths) != len(amplitudes) or not wavelengths:
        raise ValueError("Define una amplitud por cada longitud de onda")
    if any(w <= 0 for w in wavelengths) or any(a < 0 for a in amplitudes):
        raise ValueError("Longitudes de onda positivas y amplitudes no negativas")
    rng = np.random.default_rng(spec.get("seed", 1729))
    base = np.zeros_like(t.h)
    for wavelength, amplitude in zip(wavelengths, amplitudes, strict=True):
        base += amplitude * _noise(t, rng, wavelength)
    delta = weight * base
    rock_cfg = spec.get("rock") or {}
    rock = None
    if rock_cfg.get("enabled", True):
        lo, hi = rock_cfg.get("degrees", [39, 49])
        if hi <= lo:
            raise ValueError("rock.degrees debe ser creciente")
        smooth_m = float(rock_cfg.get("slope_smooth_m", 4.0))
        sigma = (max(1, round(smooth_m / t.dz)), max(1, round(smooth_m / t.dx)))
        gx, gz = np.gradient(gaussian_filter(t.h, sigma), t.dx, t.dz)
        slope = np.degrees(np.hypot(gx, gz))
        rough = rock_cfg.get("roughness_deg", [3.0, 1.6])
        rock = smoothstep(
            (
                slope
                + rough[0] * _noise(t, rng, rock_cfg.get("noise_wavelength_m", 13.0))
                + rough[1] * _noise(t, rng, 5.0)
                - lo
            )
            / (hi - lo)
        ) * weight
        detail = rock_cfg.get("detail_amplitudes_m", [0.85, 0.26])
        delta += rock * (
            detail[0] * _noise(t, rng, 6.0) + detail[1] * _noise(t, rng, 3.0)
        )
    t.h += delta
    full = weight > 0.999
    info = {
        "rms_m": round(float(np.std(delta[full])) if full.any() else 0.0, 3),
        "max_change_m": round(float(np.abs(delta).max()), 3),
    }
    if rock is not None:
        info["rock_fraction"] = round(float((rock > 0.5).mean()), 3)
    return rock, info


def _box_contact(obj, pos, size):
    obj["colliders-count"] = 1
    obj["colliders"] = {
        "value-0": {
            "shape": 0,
            "surface-type": 0,
            "local-position-x": float(pos[0]),
            "local-position-y": float(pos[1]),
            "local-position-z": float(pos[2]),
            "local-rotation-x": 0.0,
            "local-rotation-y": 0.0,
            "local-rotation-z": 0.0,
            "local-scale-x": 1.0,
            "local-scale-y": 1.0,
            "local-scale-z": 1.0,
            "size-x": float(size[0]),
            "size-y": float(size[1]),
            "size-z": float(size[2]),
            "center-x": 0.0,
            "center-y": 0.0,
            "center-z": 0.0,
            "radius": 0.0,
            "height": 0.0,
            "direction": 0,
            "mesh-ref": "",
        }
    }


def _rock_mesh(key, rng, scale_range):
    points = rng.normal(size=(26, 3))
    points /= np.linalg.norm(points, axis=1)[:, None]
    points *= rng.uniform(0.7, 1.0, (26, 1)) * rng.uniform(*scale_range)
    hull = ConvexHull(points)
    verts = points[hull.simplices]
    normals = hull.equations[:, :3]
    flip = (np.cross(verts[:, 1] - verts[:, 0], verts[:, 2] - verts[:, 0]) * normals).sum(
        1
    ) < 0
    verts[flip] = verts[flip, ::-1]
    verts = verts.reshape(-1, 3)
    uv = np.stack([verts[:, 0] + 0.43 * verts[:, 2], verts[:, 1] + 0.37 * verts[:, 2]], 1)
    return _pack_mesh(
        key,
        (
            verts.astype("<f4"),
            np.repeat(normals, 3, axis=0).astype("<f4"),
            (0.5 + uv * 0.085).astype("<f4"),
            np.arange(len(verts), dtype="<i4"),
        ),
    )


def scenery(t, snow, rock, cfg, folder, objects, meshes, textures):
    """Expone la roca en la máscara, coloca bloques y añade el horizonte."""
    spec = cfg.get("off_piste") or {}
    rock_cfg = spec.get("rock") or {}
    result = {}
    if rock is not None and rock_cfg.get("enabled", True):
        bare = np.minimum.reduce([rock[:-1, :-1], rock[1:, :-1], rock[:-1, 1:], rock[1:, 1:]])
        red = np.rint(255 * (1 - smoothstep(bare / float(rock_cfg.get("fade", 0.78))))).astype(
            "uint8"
        )
        snow[..., 0] = red
        snow[..., 3] = np.rint(snow[..., 3].astype("f") * red / 255).astype("uint8")
    if rock is not None or "horizon" in cfg:
        # La nieve desvía la superficie según su alfa. Desvanecerlo en el borde
        # evita que el desplazamiento separe el terreno del horizonte.
        max_alpha = round(255 * float(cfg["powder_m"]))
        for k in range(7):
            limit = round(max_alpha * smoothstep(k / 7))
            for edge in (snow[k], snow[-1 - k], snow[:, k], snow[:, -1 - k]):
                edge[:, 3] = np.minimum(edge[:, 3], limit)
    if rock is not None and rock_cfg.get("enabled", True):
        rng = np.random.default_rng(rock_cfg.get("seed", spec.get("seed", 1729)) + 17)
        grain = rng.normal(size=(256, 256))
        rgb = [99, 88, 78] + (grain * 13 + gaussian_filter(grain, (1, 6), mode="wrap") * 58)[
            ..., None
        ]
        textures["Roca"] = _pack_texture(Image.fromarray(rgb.clip(35, 165).astype("uint8")))
        max_blocks = int(rock_cfg.get("blocks", 0))
        blocks = 0
        if max_blocks > 0:
            solid = distance_transform_edt(snow[..., 0] == 0, sampling=(t.dz, t.dx))
            margin = float(rock_cfg.get("block_margin_m", 4.0))
            jj, ii = np.where(solid > margin)
            spacing = rock_cfg.get("block_spacing_m", [20.0, 24.0])
            half_rows = max(1, round(spacing[1] / 2 / t.dz))
            half_cols = max(1, round(spacing[0] / 2 / t.dx))
            occupied = np.zeros(solid.shape, dtype=bool)
            chosen = []
            for k in rng.permutation(len(jj)):
                a, b = int(jj[k]), int(ii[k])
                if occupied[a, b]:
                    continue
                occupied[
                    max(0, a - half_rows) : a + half_rows + 1,
                    max(0, b - half_cols) : b + half_cols + 1,
                ] = True
                chosen.append((a, b))
                if len(chosen) >= max_blocks:
                    break
            if not chosen:
                raise ValueError("La roca expuesta no deja sitio a bloques con colisión")
            shape_count = max(1, int(rock_cfg.get("shapes", 16)))
            scale_range = rock_cfg.get("size_m", [[1.2, 1.4, 1.2], [3.2, 3.6, 3.0]])
            embed = float(rock_cfg.get("embed_m", 0.35))
            for idx, (a, b) in enumerate(chosen):
                key = f"Roca_{idx % shape_count}"
                if key not in meshes:
                    meshes[key] = _rock_mesh(key, rng, scale_range)
                x = t.xmin + (b + 0.5) * t.dx
                z = t.zmin + (a + 0.5) * t.dz
                pos = (x, t.height(x, z) - embed, z)
                obj = visual(key, "Roca", pos)
                obj["colliders-count"] = 1
                obj["colliders"] = {
                    "value-0": {
                        "shape": 3,
                        "surface-type": 0,
                        "local-position-x": float(pos[0]),
                        "local-position-y": float(pos[1]),
                        "local-position-z": float(pos[2]),
                        "local-rotation-x": 0.0,
                        "local-rotation-y": 0.0,
                        "local-rotation-z": 0.0,
                        "local-scale-x": 1.0,
                        "local-scale-y": 1.0,
                        "local-scale-z": 1.0,
                        "size-x": 0.0,
                        "size-y": 0.0,
                        "size-z": 0.0,
                        "center-x": 0.0,
                        "center-y": 0.0,
                        "center-z": 0.0,
                        "radius": 0.0,
                        "height": 0.0,
                        "direction": 0,
                        "mesh-ref": key,
                    }
                }
                objects.append(obj)
                blocks = len(chosen)
        result["blocks"] = blocks
        result["bare_fraction"] = round(float((snow[..., 0] == 0).mean()), 4)
    if "horizon" in cfg:
        result.update(horizon(t, cfg, folder, objects, meshes, textures))
    return result


def _ramp_color(palette):
    return np.asarray(palette, dtype="uint8")


def horizon_preview(path, cfg, folder):
    """Plano del contexto regional con el sector jugable en el centro."""
    spec = cfg["horizon"]
    side = float(cfg["side_m"])
    extent = float(spec.get("extent_m", 5000.0))
    # Encuadre legible: el sector ocupa ~1/16 del ancho aunque el anillo llegue más lejos.
    radius = side / 2 + min(extent, 3000.0)
    size = 768
    cx, cz = side / 2, side / 2
    xs = cx - radius + (np.arange(size) + 0.5) * (2 * radius / size)
    zs = cz + radius - (np.arange(size) + 0.5) * (2 * radius / size)
    gx, gz = np.meshgrid(xs, zs)
    with rasterio.open(folder / spec["dem"]) as src:
        transformer = Transformer.from_crs(cfg["crs"], src.crs, always_xy=True)
        east, north = transformer.transform(gx + cfg["origin"][0], gz + cfg["origin"][1])
        col, row = (~src.transform) @ (east, north)
        h = map_coordinates(
            src.read(1).astype("f"), [row - 0.5, col - 0.5], order=1, mode="nearest"
        )
    step = 2 * radius / size
    dz, dx = np.gradient(h, step)
    slope = np.degrees(np.arctan(np.hypot(dx, dz)))
    light = np.clip(0.86 - 0.72 * dx + 0.62 * dz, 0.3, 1.32) / np.sqrt(1 + dx * dx + dz * dz)
    rock = smoothstep((slope - 36) / 16)
    snow = np.array([248, 248, 246], dtype=float)
    stone = np.array([112, 94, 78], dtype=float)
    rgb = (snow[None, None, :] * (1 - rock[..., None]) + stone[None, None, :] * rock[..., None])
    rgb *= np.clip(light, 0.5, 1.2)[..., None]
    img = Image.fromarray(rgb.clip(0, 255).astype("uint8"))
    from PIL import ImageDraw, ImageFont

    draw = ImageDraw.Draw(img)
    scale = size / (2 * radius)

    def px(x, z):
        return ((x - (cx - radius)) * scale, ((cz + radius) - z) * scale)

    x0, y0 = px(0, side)
    x1, y1 = px(side, 0)
    draw.rectangle((x0, y0, x1, y1), outline="#1e8f4b", width=4)
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 28)
        small = ImageFont.truetype("DejaVuSans-Bold.ttf", 18)
    except OSError:
        font = small = ImageFont.load_default()
    draw.rectangle((0, 0, size, 68), "#15283d")
    draw.text((18, 14), cfg["map"]["name"] + " · horizonte regional", "white", font)
    draw.text(
        (18, 44),
        f"Sector {side:.0f} m (recuadro verde) · vista {2 * radius / 1000:.1f} km · horizonte hasta {extent / 1000:.1f} km",
        "#b9ddeb",
        small,
    )
    img.save(path)


def horizon(t, cfg, folder, objects, meshes, textures):
    """Anillo de horizonte continuo en la cota, con textura neutra y muros."""
    spec = cfg["horizon"]
    if not spec.get("dem"):
        raise ValueError("horizon.dem debe indicar el DEM regional")
    extent = float(spec.get("extent_m", 5000.0))
    step_m = float(spec.get("step_m", 145.0))
    if extent <= 0 or step_m <= 1:
        raise ValueError("Revisa horizon.extent_m y horizon.step_m")
    rings = sorted({0.0, *[float(v) for v in spec.get("near_rings_m", [6, 18, 42, 85])]})
    if any(v < 0 for v in rings) or max(rings) > extent:
        raise ValueError("horizon.near_rings_m debe estar entre 0 y extent_m")
    distances = list(rings)
    d = max(rings) + step_m
    while d <= extent + 1e-6:
        distances.append(d)
        d += step_m
    if distances[-1] < extent:
        distances.append(extent)
    half_x, half_z = (t.xmax - t.xmin) / 2, (t.zmax - t.zmin) / 2
    cx, cz = (t.xmin + t.xmax) / 2, (t.zmin + t.zmax) / 2
    xmin, xmax, zmin, zmax = t.xmin, t.xmax, t.zmin, t.zmax
    # Puntos del borde R16: coinciden vértice a vértice con la malla del terreno.
    rim = []
    for i in range(t.h.shape[1]):
        x = xmin + i * t.dx
        rim.append((x, t.h[0, i], zmin))
        rim.append((x, t.h[-1, i], zmax))
    for j in range(1, t.h.shape[0] - 1):
        z = zmin + j * t.dz
        rim.append((xmin, t.h[j, 0], z))
        rim.append((xmax, t.h[j, -1], z))
    rim = np.asarray(rim, dtype=float)
    pts = [rim[:, [0, 2]]]
    dist_arr = [np.zeros(len(rim))]
    for d in distances[1:]:
        ox, oz = half_x + d, half_z + d
        spacing = min(step_m, max(d, 1.0))
        nsx = max(2, int(round(2 * ox / spacing)) + 1)
        sx = cx + np.linspace(-ox, ox, nsx)
        nsz = max(2, int(round(2 * oz / spacing)) + 1)
        sz = cz + np.linspace(-oz, oz, nsz)[1:-1]
        ring = np.vstack(
            [
                np.column_stack((sx, np.full(nsx, cz - oz))),
                np.column_stack((sx, np.full(nsx, cz + oz))),
                np.column_stack((np.full(len(sz), cx - ox), sz)),
                np.column_stack((np.full(len(sz), cx + ox), sz)),
            ]
        )
        pts.append(ring)
        dist_arr.append(np.full(len(ring), d))
    pts = np.vstack(pts)
    dist_arr = np.concatenate(dist_arr)
    with rasterio.open(folder / spec["dem"]) as src:
        raster = src.read(1)
        if not np.isfinite(raster).all():
            raise ValueError("El DEM del horizonte contiene NoData")
        transform = ~src.transform
        transformer = Transformer.from_crs(cfg["crs"], src.crs, always_xy=True)
        ox, oz = cfg["origin"]
        east, north = transformer.transform(pts[:, 0] + ox, pts[:, 1] + oz)
        col, row = transform @ (east, north)
        sample = map_coordinates(
            raster, [row - 0.5, col - 0.5], order=1, mode="constant", cval=np.nan
        )
        if not np.isfinite(sample).all():
            raise ValueError("El DEM del horizonte no cubre extent_m alrededor del sector")
    # Altura del borde más cercano: mantiene el anillo pegado al relieve R16.
    rx = np.clip(pts[:, 0], xmin, xmax)
    rz = np.clip(pts[:, 1], zmin, zmax)
    rim_h = map_coordinates(
        t.h, [(rz - zmin) / t.dz, (rx - xmin) / t.dx], order=1, mode="nearest"
    )
    blend_m = max(float(spec.get("blend_m", 100.0)), 1e-3)
    fade = smoothstep(dist_arr / blend_m)
    height = rim_h + fade * (sample - rim_h)
    # El borde R16 se conserva exacto (sin mezcla ni remuestreo).
    height[dist_arr == 0] = rim[:, 1]
    vertices = np.column_stack((pts[:, 0], height, pts[:, 1]))
    tri = Delaunay(pts).simplices.copy()
    a0, b0, c0 = vertices[tri].transpose(1, 0, 2)
    if np.cross(b0 - a0, c0 - a0)[:, 1].mean() < 0:
        tri = tri[:, ::-1].copy()
    centroids = pts[tri].mean(axis=1)
    out_x = np.abs(centroids[:, 0] - cx) - half_x
    out_z = np.abs(centroids[:, 1] - cz) - half_z
    dx = np.where(out_x > 0, np.sign(centroids[:, 0] - cx) * out_x, 0)
    dz = np.where(out_z > 0, np.sign(centroids[:, 1] - cz) * out_z, 0)
    outside = (np.abs(dx) > 0) | (np.abs(dz) > 0)
    tri, dx, dz = tri[outside], dx[outside], dz[outside]
    # Normales suaves compartidas entre las cuatro piezas del anillo.
    a, b, c = vertices[tri].transpose(1, 0, 2)
    face = np.cross(b - a, c - a)
    normals = np.zeros_like(vertices)
    np.add.at(normals, tri.ravel(), np.repeat(face, 3, axis=0))
    normals /= np.maximum(1e-9, np.linalg.norm(normals, axis=1, keepdims=True))
    if (normals[np.unique(tri), 1] <= 0).any():
        raise ValueError("El horizonte contiene normales invertidas")
    palette = _ramp_color(spec.get("palette", [[94, 84, 76], [248, 247, 244]]))
    if palette.shape != (2, 3):
        raise ValueError("horizon.palette debe tener dos colores RGB")
    ramp = np.linspace(palette[0], palette[1], 256).astype("uint8")
    textures["Cordillera"] = _pack_texture(
        Image.fromarray(np.tile(ramp, (int(spec.get("texture_repeat", 16)), 1, 1)))
    )
    # Cada triángulo pertenece a un único lateral según la diagonal de su esquina.
    adx, adz = np.abs(dx), np.abs(dz)
    side = np.where(
        adz >= adx, np.where(dz < 0, 0, 1), np.where(dx < 0, 2, 3)
    )
    snow_dist = max(float(spec.get("snow_distance_m", 90.0)), 1e-3)
    snow_value = 1 - smoothstep((0.84 - normals[:, 1]) / 0.16) * smoothstep(
        dist_arr / snow_dist
    )
    uv = np.column_stack((0.01 + 0.98 * snow_value, np.full(len(vertices), 0.5)))
    origin = (cx, 0.0, cz)
    walls = bool(spec.get("walls", True))
    thickness = float(spec.get("wall_thickness_m", 2.0))
    wall_height = float(spec.get("wall_height_m", 3000.0))
    wall_mid_y = (float(t.h.min()) + float(t.h.max())) / 2
    count = 0
    side_edges = {
        0: (t.h[0], (cx, wall_mid_y, zmin), ((xmax - xmin) + 4, wall_height, thickness)),
        1: (t.h[-1], (cx, wall_mid_y, zmax), ((xmax - xmin) + 4, wall_height, thickness)),
        2: (t.h[:, 0], (xmin, wall_mid_y, cz), (thickness, wall_height, (zmax - zmin) + 4)),
        3: (t.h[:, -1], (xmax, wall_mid_y, cz), (thickness, wall_height, (zmax - zmin) + 4)),
    }
    skirt_m = float(spec.get("skirt_m", 16.0))
    for s in range(4):
        subset = tri[side == s]
        if not len(subset):
            continue
        ids, inverse = np.unique(subset.ravel(), return_inverse=True)
        local = vertices[ids] - np.array(origin)
        local_normals = normals[ids]
        local_uv = uv[ids]
        local_tri = inverse.reshape(-1, 3).astype("<i4")
        if skirt_m > 0:
            # Falda vertical oculta bajo el borde: si el terreno se decima unos
            # centímetros en el juego, tapa la grieta con el mismo material.
            rim_local = set(int(i) for i in np.where(dist_arr[ids] == 0)[0])
            edge_use = {}
            for triangle in local_tri:
                a, b, c = (int(v) for v in triangle)
                for u, v in ((a, b), (b, c), (c, a)):
                    key = (min(u, v), max(u, v))
                    edge_use[key] = edge_use.get(key, 0) + 1
            rim_edges = [
                edge
                for edge, uses in edge_use.items()
                if uses == 1 and edge[0] in rim_local and edge[1] in rim_local
            ]
            if rim_edges:
                rim_ids = np.unique(np.asarray(rim_edges).ravel())
                lookup = {int(old): len(local) + j for j, old in enumerate(rim_ids)}
                local = np.vstack((local, local[rim_ids] - np.array([0.0, skirt_m, 0.0])))
                local_normals = np.vstack((local_normals, local_normals[rim_ids]))
                local_uv = np.vstack((local_uv, local_uv[rim_ids]))
                extra = []
                for a, b in rim_edges:
                    a2, b2 = lookup[a], lookup[b]
                    extra.extend([(a, b, b2), (a, b2, a2), (b, a, a2), (b, a2, b2)])
                local_tri = np.vstack((local_tri, np.asarray(extra, dtype="<i4")))
        key = f"Cordillera_{s}"
        meshes[key] = _pack_mesh(
            key,
            (
                local.astype("<f4"),
                local_normals.astype("<f4"),
                local_uv.astype("<f4"),
                local_tri,
            ),
        )
        obj = visual(key, "Cordillera", origin)
        obj["disable-distance-culling"] = True
        if walls:
            edge_h, wall_pos, wall_size = side_edges[s]
            _box_contact(obj, wall_pos, wall_size)
        objects.append(obj)
        count += 1
    return {"horizon_sides": count, "walls": count if walls else 0}

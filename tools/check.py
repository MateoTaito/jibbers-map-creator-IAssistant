"""Comprueba el sector generado o reexportado contra su trazado."""

import argparse
import io
import json
import math
from pathlib import Path

import numpy as np
from audit import audit, blob, require, rows
from barriers import DEFAULT_HEIGHTS, POST, ski_area
from PIL import Image
from scipy.ndimage import map_coordinates
from scipy.spatial import cKDTree
from sdk import Terrain, crossfall_degrees
from shapely.geometry import LineString, Point


def _local_key(key, map_id):
    """Nombre original del recurso aunque Unity lo guarde en su carpeta."""
    base = key.rsplit("/", 1)[-1]
    prefix = map_id + "_"
    return base[len(prefix) :] if base.startswith(prefix) else base


def _euler(rot):
    rx, ry, rz = (math.radians(v) for v in rot)
    rx_m = np.array([[1, 0, 0], [0, math.cos(rx), -math.sin(rx)], [0, math.sin(rx), math.cos(rx)]])
    ry_m = np.array([[math.cos(ry), 0, math.sin(ry)], [0, 1, 0], [-math.sin(ry), 0, math.cos(ry)]])
    rz_m = np.array([[math.cos(rz), -math.sin(rz), 0], [math.sin(rz), math.cos(rz), 0], [0, 0, 1]])
    return ry_m @ rx_m @ rz_m


def _check_barriers(ch, cfg, t, alpha, surface, quantum, map_id, report, textures, spawns):
    spec = cfg["barriers"]
    heights = {**DEFAULT_HEIGHTS, **spec.get("heights", {})}
    runs = [(r, LineString(r["xz"])) for r in cfg["runs"]]
    area = ski_area(runs, spawns)
    protected = area.buffer(1.5)
    tolerance = 0.08 + quantum
    counts = {}
    gate_objects = 0
    cabins = []
    expected_gate_objects = (
        4 * len(cfg["lifts"]) if spec.get("stations", {}).get("gates", True) else 0
    )
    expected_cabins = (
        2 * sum(1 for lift in cfg["lifts"] if lift["kind"] == "chairlift")
        if spec.get("stations", {}).get("cabins", True)
        else 0
    )
    for obj in rows(ch, "custom-objects"):
        parts = rows(obj, "parts")
        if len(parts) != 1:
            continue
        part = parts[0]
        stem = _local_key(part["mesh"], map_id)
        if not (stem.startswith("Fence_") or stem == "Cabina"):
            continue
        base_tex = part["materials"]["value-0"]["base-tex"]
        require(obj["parts-count"] == 1 and obj["surface-type"] == 0, stem)
        cols = rows(obj, "colliders")
        require(len(cols) == obj["colliders-count"], stem)
        if stem == "Cabina":
            require(len(cols) == 1, "Caseta sin un único contacto")
            require(_local_key(base_tex, map_id) == "Cabina", "Textura de caseta")
            col = cols[0]
            require(col["shape"] == 0 and col["surface-type"] == 0, "Contacto de caseta")
            center = np.array([col["local-position-" + k] for k in "xyz"])
            size = np.array([col["size-" + k] for k in "xyz"])
            require(np.allclose(size, [3.06, 3.44, 2.66], atol=0.06), "Medidas de caseta")
            y_obj = obj["position-y"]
            require(abs(center[1] - y_obj - 0.84) < 0.06, "Altura de caseta")
            require(abs(surface(center[0], center[2])[0] - y_obj) < 1.2, "Apoyo de caseta")
            require(area.distance(Point(center[0], center[2])) > 2.0, "Caseta sobre pista")
            cabins.append(center)
            continue
        bits = stem.split("_")
        require(len(bits) >= 2 and bits[1] in heights, f"Tipo de barrera inesperado: {stem}")
        kind = bits[1]
        require(_local_key(base_tex, map_id) == "Fence_" + kind, stem)
        if kind == "gate":
            gate_objects += 1
        require(len(cols) >= 1, f"{stem}: sin paneles")
        for col in cols:
            require(col["shape"] == 0 and col["surface-type"] == 0, stem)
            center = np.array([col["local-position-" + k] for k in "xyz"])
            size = np.array([col["size-" + k] for k in "xyz"])
            width, height, length = size
            require(abs(width - max(0.10, POST[kind])) < 0.03, f"{stem}: poste")
            require(height > heights[kind] + 0.1, f"{stem}: altura")
            rotation = [col["local-rotation-" + k] for k in "xyz"]
            require(abs(rotation[0]) < 0.05 and abs(rotation[2]) < 0.05, f"{stem}: panel inclinado")
            axis = _euler(rotation)[:, 2]
            ends = [center + sign * axis * (length - 0.06) / 2 for sign in (-1, 1)]
            h0, h1 = sorted(surface(q[0], q[2])[0] for q in ends)
            require(
                abs((center[1] - height / 2) - (h0 - 0.22)) < tolerance,
                f"{stem}: base del panel",
            )
            require(
                abs((center[1] + height / 2) - (h1 + heights[kind])) < tolerance,
                f"{stem}: remate del panel",
            )
            if kind != "gate":
                panel = LineString([ends[0][[0, 2]], ends[1][[0, 2]]])
                require(not protected.intersects(panel), f"{stem}: barrera sobre pista")
            counts[kind] = counts.get(kind, 0) + 1
    require(gate_objects == expected_gate_objects, "Mallas de acceso incompletas")
    require(len(cabins) == expected_cabins, "Casetas incompletas")
    if spec.get("guides"):
        expected_kinds = {g["kind"] for g in spec["guides"]}
    else:
        expected_kinds = {spec.get("auto_kind", "wood")}
    for kind in expected_kinds:
        require(kind in heights, f"Tipo de barrera desconocido: {kind}")
        require(counts.get(kind, 0) > 0, f"Sin paneles de {kind}")
    for kind in counts:
        require("Fence_" + kind in textures, f"Falta textura Fence_{kind}")
    if cabins:
        require("Cabina" in textures, "Falta textura de caseta")
    report["barriers"] = {
        "panels": {k: counts[k] for k in sorted(counts)},
        "cabinets": len(cabins),
        "gate_wings": gate_objects,
    }
    return area


def _check_landscape(ch, cfg, t, alpha, red, quantum, map_id, report, textures, map_data):
    """Rocas con colisión convexa, horizonte continuo y muros del perímetro."""
    rock_cfg = cfg.get("off_piste", {}).get("rock", {})
    off_enabled = "off_piste" in cfg and cfg.get("off_piste", {}).get("enabled", True)
    rock_enabled = off_enabled and rock_cfg.get("enabled", True)
    rocks = []
    horizons = []
    for obj in rows(ch, "custom-objects"):
        parts = rows(obj, "parts")
        if len(parts) != 1:
            continue
        part = parts[0]
        stem = _local_key(part["mesh"], map_id)
        base_tex = _local_key(part["materials"]["value-0"]["base-tex"], map_id)
        if stem.startswith("Roca_"):
            require(obj["parts-count"] == 1 and obj["colliders-count"] == 1, stem)
            require(base_tex == "Roca" and "Roca" in textures, "Textura de roca")
            cols = rows(obj, "colliders")
            col = cols[0]
            require(
                col["shape"] == 3 and col["surface-type"] == 0 and col["mesh-ref"] == part["mesh"],
                f"{stem}: contacto convexo",
            )
            pos = np.array([col["local-position-" + k] for k in "xyz"])
            part_pos = np.array([part["local-position-" + k] for k in "xyz"])
            require(np.allclose(pos, part_pos, atol=0.002, rtol=0), f"{stem}: posición relativa")
            embed = float(rock_cfg.get("embed_m", 0.35))
            require(
                abs(t.height(pos[0], pos[2]) - embed - pos[1]) < 0.04 + quantum,
                f"{stem}: bloque desenterrado",
            )
            i = min(red.shape[1] - 1, max(0, int((pos[0] - t.xmin) / t.dx)))
            j = min(red.shape[0] - 1, max(0, int((pos[2] - t.zmin) / t.dz)))
            require(red[j, i] == 0, f"{stem}: bloque sobre nieve")
            require(np.frombuffer(blob(map_data["mesh-library"][part["mesh"]]["vertices"]), "<f4").size > 0, stem)
            rocks.append(pos)
        elif stem.startswith("Cordillera_"):
            horizons.append((stem, obj, part))
        elif stem.startswith("Fence_") or stem == "Cabina":
            continue
    if rock_enabled:
        max_blocks = int(rock_cfg.get("blocks", 0))
        if max_blocks > 0:
            require(0 < len(rocks) <= max_blocks, "Bloques de roca incompletos")
            require(red.min() == 0 and (red == 0).any(), "Falta roca expuesta en la máscara")
            require(not alpha[red == 0].any(), "Nieve bajo la roca expuesta")
        else:
            require(not rocks, "Bloques de roca sin configuración")
    else:
        require(red.min() == 255 and not rocks, "Roca inesperada")
    report["rocks"] = len(rocks)
    if "horizon" not in cfg:
        require(not horizons, "Horizonte inesperado")
        return
    spec = cfg["horizon"]
    require(map_data["allow-background-mountains"] is False, "Fondo de montañas duplicado")
    require(len(horizons) == 4, "Faltan lados del horizonte")
    used_sides = set()
    walls = 0
    seams = []
    tolerance = 0.05 + 2 * quantum
    for stem, obj, part in horizons:
        bits = stem.split("_")
        require(len(bits) == 2 and bits[1].isdigit(), stem)
        side = int(bits[1])
        require(side not in used_sides and side in range(4), stem)
        used_sides.add(side)
        require(obj["parts-count"] == 1 and obj["surface-type"] == 0, stem)
        require(obj["disable-distance-culling"] is True and obj["timed-visibility"] is False, stem)
        require(
            _local_key(part["materials"]["value-0"]["base-tex"], map_id) == "Cordillera"
            and "Cordillera" in textures,
            "Textura del horizonte",
        )
        mesh = map_data["mesh-library"][part["mesh"]]
        vertices = np.frombuffer(blob(mesh["vertices"]), "<f4").reshape(-1, 3)
        normals = np.frombuffer(blob(mesh["normals"]), "<f4").reshape(-1, 3)
        triangles = np.frombuffer(blob(mesh["triangles-0"]), "<i4").reshape(-1, 3)
        require(np.isfinite(vertices).all() and np.isfinite(normals).all(), stem)
        require((normals[:, 1] > 0).all(), f"{stem}: normales descendentes")
        origin = np.array([part["local-position-" + k] for k in "xyz"])
        world = vertices + origin
        edge = {0: t.h[0], 1: t.h[-1], 2: t.h[:, 0], 3: t.h[:, -1]}[side]
        if side in (0, 1):
            z_edge = t.zmin if side == 0 else t.zmax
            axis_coord = np.linspace(t.xmin, t.xmax, len(edge))
            expected_y = np.interp(world[:, 0], axis_coord, edge)
            mask = (np.abs(world[:, 2] - z_edge) < 0.03) & (
                np.abs(world[:, 1] - expected_y) < tolerance
            )
            seam_idx = np.where(mask)[0]
            seam_idx = seam_idx[np.argsort(world[seam_idx, 0])]
            seam = world[seam_idx]
            edge_xy = np.column_stack((axis_coord, np.full(len(edge), z_edge)))
            edge_y = edge
        else:
            x_edge = t.xmin if side == 2 else t.xmax
            axis_coord = np.linspace(t.zmin, t.zmax, len(edge))
            expected_y = np.interp(world[:, 2], axis_coord, edge)
            mask = (np.abs(world[:, 0] - x_edge) < 0.03) & (
                np.abs(world[:, 1] - expected_y) < tolerance
            )
            seam_idx = np.where(mask)[0]
            seam_idx = seam_idx[np.argsort(world[seam_idx, 2])]
            seam = world[seam_idx]
            edge_xy = np.column_stack((np.full(len(edge), x_edge), axis_coord))
            edge_y = edge
        require(len(seam) >= len(edge) // 2, f"{stem}: borde sin muestras")
        dist, idx = cKDTree(seam[:, [0, 2]]).query(edge_xy)
        require(dist.max() < 0.08, f"{stem}: hueco en el borde ({dist.max():.3f} m)")
        err = float(np.abs(seam[idx, 1] - edge_y).max())
        require(err < tolerance, f"{stem}: costura vertical de {err:.3f} m")
        # Cierra el borde: cada tramo entre vértices consecutivos del terreno
        # debe ser una arista del horizonte, no solo una nube de vértices.
        tri_edges = set()
        for a, b, c in triangles:
            tri_edges.update(
                ((min(a, b), max(a, b)), (min(b, c), max(b, c)), (min(c, a), max(c, a)))
            )
        ordered = seam_idx[:: max(1, len(seam_idx) // max(1, len(edge) - 1))]
        require(len(ordered) == len(edge), f"{stem}: muestras de borde irregulares")
        for a, b in zip(ordered[:-1], ordered[1:]):
            require((min(int(a), int(b)), max(int(a), int(b))) in tri_edges, f"{stem}: borde abierto")
        seams.append(err)
        expected_contacts = 1 if spec.get("walls", True) else 0
        require(obj["colliders-count"] == expected_contacts, stem)
        if expected_contacts:
            col = rows(obj, "colliders")[0]
            require(col["shape"] == 0 and col["surface-type"] == 0, f"{stem}: muro")
            pos = np.array([col["local-position-" + k] for k in "xyz"])
            size = np.array([col["size-" + k] for k in "xyz"])
            thickness = float(spec.get("wall_thickness_m", 2.0))
            require(
                pos[1] - size[1] / 2 <= t.h.min() and pos[1] + size[1] / 2 >= t.h.max(),
                f"{stem}: muro demasiado bajo",
            )
            if side == 0:
                require(abs(pos[2] - t.zmin) < 0.05 and abs(size[2] - thickness) < 0.05, stem)
                require(pos[0] - size[0] / 2 <= t.xmin and pos[0] + size[0] / 2 >= t.xmax, stem)
            elif side == 1:
                require(abs(pos[2] - t.zmax) < 0.05 and abs(size[2] - thickness) < 0.05, stem)
                require(pos[0] - size[0] / 2 <= t.xmin and pos[0] + size[0] / 2 >= t.xmax, stem)
            elif side == 2:
                require(abs(pos[0] - t.xmin) < 0.05 and abs(size[0] - thickness) < 0.05, stem)
                require(pos[2] - size[2] / 2 <= t.zmin and pos[2] + size[2] / 2 >= t.zmax, stem)
            else:
                require(abs(pos[0] - t.xmax) < 0.05 and abs(size[0] - thickness) < 0.05, stem)
                require(pos[2] - size[2] / 2 <= t.zmin and pos[2] + size[2] / 2 >= t.zmax, stem)
            walls += 1
    report["horizon"] = {"sides": 4, "walls": walls, "max_seam_m": round(max(seams), 4)}


def check(data, cfg):
    report = audit(data, False)
    require(report["custom"] >= 2 * len(cfg["runs"]), "Faltan carteles o lotes de balizas")
    map_id = cfg["map"]["id"]
    require(data["id"] == map_id and data["version"] == "0.5", "ID o formato")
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
    masks = {}
    for key in ("snow-mask-2", "snow-mask"):
        mask = ch[key]
        img = Image.open(io.BytesIO(blob(mask["data"])))
        require(mask["linear"] and img.size == (n - 1, n - 1), key)
        img.load()
        masks[key] = np.asarray(img.convert("RGBA"))
    rgba = masks["snow-mask"]
    alpha = rgba[:, :, 3].astype(float) / 255
    red = rgba[:, :, 0]
    require(alpha.max() > 0 and alpha.min() == 0, "Falta contraste de nieve")
    if "off_piste" in cfg or "horizon" in cfg:
        max_alpha = float(cfg["powder_m"])
        require(abs(alpha.max() - max_alpha) < 0.04, "Profundidad de nieve")

    def snow_at(x, z):
        u, v = (x - t.xmin) / t.dx - 0.5, (z - t.zmin) / t.dz - 0.5
        return float(map_coordinates(alpha, [[v], [u]], order=1)[0])

    def surface(x, z):
        depth = snow_at(x, z)
        return t.height(x, z) + depth, depth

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
    spawn_objs = rows(data, "spawnpoints")
    mast_points = []
    for lift, obj, sp in zip(
        cfg["lifts"], rows(ch, "objects"), spawn_objs, strict=True
    ):
        require(obj["id"] == lift["kind"] and "lift" in obj, "Tipo de remonte")
        base = np.array([obj["position-" + k] for k in "xz"])
        top = base + [obj["lift"]["end-position-" + k] for k in "xz"]
        require(
            np.allclose(base, lift["base"], atol=0.01) and np.allclose(top, lift["top"], atol=0.01),
            "Estaciones desplazadas",
        )
        native = obj["lift"]
        for i in range(native["masts-count"]):
            masts = native["masts"]
            mast_points.append(base + [masts[f"value-{i}-x"], masts[f"value-{i}-z"]])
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
        snow = map_coordinates(
            alpha,
            [((path[:, 1] - t.zmin) / t.dz - 0.5), ((path[:, 0] - t.xmin) / t.dx - 0.5)],
            order=1,
            cval=float(cfg["powder_m"]),
        )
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
    texture_stems = {_local_key(k, map_id) for k in data["texture-library"]}
    area = None
    if cfg.get("barriers") and cfg["barriers"].get("enabled", True):
        runs = [(r, LineString(r["xz"])) for r in cfg["runs"]]
        area = ski_area(runs, spawn_objs)
        clearance = float(cfg["barriers"].get("mast_clearance_m", 2.5))
        gap = min(area.distance(Point(p)) for p in mast_points) if mast_points else float("inf")
        require(gap >= clearance, f"Torre sobre pista: {gap:.2f} m")
        report["mast_clearance_m"] = round(float(gap), 2)
        _check_barriers(
            ch, cfg, t, alpha, surface, quantum, map_id, report, texture_stems, spawn_objs
        )
    if "off_piste" in cfg or "horizon" in cfg:
        _check_landscape(
            ch, cfg, t, alpha, red, quantum, map_id, report, texture_stems, data
        )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("map", type=Path)
    parser.add_argument("config", type=Path)
    args = parser.parse_args()
    print(check(json.loads(args.map.read_bytes()), json.loads(args.config.read_bytes())))

"""Barreras de contención en el borde real del pisado y accesos de estaciones."""

import math

import numpy as np
import shapely as sh
from PIL import Image
from rasterio import Affine
from rasterio.features import shapes
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import cKDTree
from shapely import LineString, Point, Polygon, union_all

from sdk import _pack_mesh, _pack_texture, unit_box_arrays, vector, visual

DEFAULT_HEIGHTS = {"wood": 2.44, "net": 1.45, "metal": 1.75, "blue": 4.2, "gate": 1.25}
COLORS = {
    "wood": [139, 85, 45],
    "net": [255, 97, 5],
    "metal": [24, 27, 31],
    "blue": [8, 84, 224],
    "gate": [255, 94, 5],
}
POST = {"wood": 0.13, "net": 0.05, "metal": 0.075, "blue": 0.12, "gate": 0.06}


def ski_area(runs, spawns=None):
    """Zona que las barreras no deben cruzar: pistas y salidas iniciales."""
    areas = [line.buffer(r["width"] / 2) for r, line in runs]
    for sp in spawns or []:
        vx, vz = sp["velocity-x"], sp["velocity-z"]
        norm = math.hypot(vx, vz)
        if norm > 1e-6:
            x, z = sp["position-x"], sp["position-z"]
            launch = LineString(
                [(x, z), (x + vx / norm * 26, z + vz / norm * 26)]
            )
            areas.append(launch.buffer(4))
    return union_all(areas)


def _rings(t, alpha, margin, threshold):
    transform = Affine(t.dx, 0, t.xmin, 0, t.dz, t.zmin)
    polys = [
        sh.geometry.shape(g).simplify(1.1)
        for g, value in shapes((alpha < threshold).astype("uint8"), transform=transform)
        if value
    ]
    # Cierra muescas de ráster y deja sitio para balizas y hombros.
    region = (
        union_all([p for p in polys if p.area > 100])
        .buffer(margin + 4)
        .buffer(-4)
        .simplify(0.65)
    )
    for poly in sh.get_parts(region):
        for ring in [poly.exterior, *poly.interiors]:
            if ring.length > 50:
                yield sh.get_coordinates(ring.segmentize(2))


def edges(t, alpha, guides, margin, threshold):
    """Asigna cada guía al borde más próximo, sin unir orillas en los cruces."""
    rings = list(_rings(t, alpha, margin, threshold))
    if not rings:
        return
    xy = np.vstack(rings)
    tree = cKDTree(xy)
    labels = np.full(len(xy), -1)
    for n, (_, kind, line) in enumerate(guides):
        pts = sh.get_coordinates(line.segmentize(1.5))
        d, i = tree.query(pts)
        close = i[d < (84 if kind == "blue" else 54)]
        if len(close):
            near = cKDTree(xy[close]).query(xy)[0]
            labels[near < (14 if kind == "blue" else 8)] = n
    offset = 0
    for ring in rings:
        tags = labels[offset : offset + len(ring)]
        offset += len(ring)
        cuts = np.r_[0, np.where(np.diff(tags) != 0)[0] + 1, len(tags)]
        for start, end in zip(cuts, cuts[1:]):
            if tags[start] < 0 or end - start < 2:
                continue
            source, kind, _ = guides[tags[start]]
            yield source, kind, LineString(ring[start : end + 1]).simplify(0.4)


def cabin(key, textures, meshes):
    """Caseta de control de 3 × 2,6 m con atlas de seis tonos."""
    palette = [[86, 51, 36], [176, 99, 49], [29, 53, 69], [83, 151, 179], [235, 241, 246], [198, 42, 25]]
    textures[key] = _pack_texture(
        Image.fromarray(
            np.repeat(np.repeat(np.array([palette], dtype="uint8"), 64, axis=0), 64, axis=1)
        )
    )
    box, normals, uv, tri = unit_box_arrays()
    verts, coords = [], []

    def block(pos, size, color):
        verts.append(box * size + pos)
        coords.append((uv * 0.5 + 0.25 + [color, 0]) / [len(palette), 1])

    block([0, 0.1, 0], [3, 1.95, 2.6], 0)
    for i in range(6):
        block([0, 0.14 + i * 0.16, 0], [3.05, 0.145, 2.65], 1)
    block([0, 1.68, 0], [2.97, 1.28, 2.57], 3)
    for x in (-1.46, 0, 1.46):
        for z in (-1.26, 1.26):
            block([x, 1.67, z], [0.11, 1.34, 0.11], 2)
    block([0, 1.04, 0], [3.18, 0.11, 2.78], 5)
    block([-0.73, 1.1, -1.34], [0.88, 2.2, 0.12], 0)
    block([-0.73, 1.6, -1.41], [0.64, 0.82, 0.04], 3)
    block([0, 2.3, 0], [3.6, 0.2, 3.2], 2)
    block([0, 2.48, 0], [3.55, 0.17, 3.15], 4)
    n = len(verts)
    meshes[key] = _pack_mesh(
        key,
        (
            np.vstack(verts).astype("<f4"),
            np.tile(normals, (n, 1)),
            np.vstack(coords).astype("<f4"),
            (tri.reshape(1, -1) + np.arange(n)[:, None] * len(box)).astype("<i4"),
        ),
    )


def fence(path, kind, name, key, heights):
    """Un tramo local con un contacto genérico por panel.

    El contacto es vertical y cubre desde el poste más bajo hasta el remate más
    alto. Así una valla alta no sobresale lateralmente en una ladera.
    """
    origin = path[len(path) // 2]
    obj = visual(name, key, origin)
    height = heights[kind]
    box, normals, uv, triangles = unit_box_arrays()
    vertices, directions = [], []

    def beam(a, b, width, depth):
        axis = b - a
        length = np.linalg.norm(axis)
        axis /= length
        right = np.cross([0, 1, 0], axis) if abs(axis[1]) < 0.999 else np.array([1.0, 0.0, 0.0])
        right /= np.linalg.norm(right)
        basis = np.stack([right, np.cross(axis, right), axis])
        vertices.append((box * [width, depth, length]) @ basis + (a + b) / 2 - origin)
        directions.append(normals @ basis)

    up = np.array([0.0, 1.0, 0.0])
    post = POST[kind]
    for p in path:
        beam(p - 0.38 * up, p + (height + 0.07) * up, post, post)
    for i, (a, b) in enumerate(zip(path, path[1:])):
        d = b - a
        span = np.hypot(d[0], d[2])
        if kind == "wood":
            for h in np.linspace(0.28, height - 0.10, 6):
                beam(a + up * h, b + up * h, 0.075, 0.19)
        else:
            rail = 0.045 if kind == "metal" else 0.018
            rows = 2 if kind == "metal" else 10
            spacing = 0.16
            if kind in ("metal", "blue"):
                rows, rail, spacing = (7, 0.055, 0.18) if kind == "metal" else (13, 0.038, 0.34)
            for h in np.linspace(0.09, height, rows):
                band = 0.16 if kind == "blue" and h == height else rail
                beam(a + up * h, b + up * h, rail, band)
            for p in np.linspace(a, b, math.ceil(span / spacing) + 1)[1:-1]:
                beam(p + 0.09 * up, p + up * height, rail * 0.8, rail * 0.8)
        yaw = math.degrees(math.atan2(d[0], d[2]))
        # Ancho horizontal real del panel: la caja vertical no debe inclinarse
        # ni prolongarse por el desnivel entre sus extremos.
        depth = span + 0.06
        rise = abs(d[1])
        obj["colliders"][f"value-{i}"] = {
            "shape": 0,
            "surface-type": 0,
            **vector("local-position", *((a + b) / 2 + up * (height - 0.22) / 2)),
            **vector("local-rotation", 0, yaw, 0),
            **vector("local-scale", 1, 1, 1),
            **vector("size", max(0.10, post), height + 0.22 + rise, depth),
            **vector("center", 0, 0, 0),
            "radius": 0.0,
            "height": 0.0,
            "direction": 0,
            "mesh-ref": "",
        }
    obj["colliders-count"] = len(path) - 1
    count = len(vertices)
    indices = triangles.reshape(1, -1) + np.arange(count)[:, None] * len(box)
    return obj, (
        np.vstack(vertices).astype("<f4"),
        np.vstack(directions).astype("<f4"),
        np.tile(uv, (count, 1)).astype("<f4"),
        indices.astype("<i4"),
    )


def make_barriers(t, snow, cfg, runs, lifts, spawns, objects, meshes, textures):
    """Traza mallas en el borde de la nieve pisada, con accesos y casetas."""
    spec = cfg.get("barriers")
    if not spec or spec.get("enabled", True) is False:
        return {"runs": [], "cabins": [], "gates": 0}
    alpha = snow[..., 3].astype("f") / 255
    threshold = 0.45 * max(float(alpha.max()), 1e-6)
    heights = {**DEFAULT_HEIGHTS, **spec.get("heights", {})}
    unknown = set(heights) - set(DEFAULT_HEIGHTS)
    if unknown:
        raise ValueError(f"Tipo de barrera desconocido: {sorted(unknown)}")
    if any(not isinstance(h, (int, float)) or h <= 0 for h in heights.values()):
        raise ValueError("Las alturas de barrera deben ser positivas")
    margins = {"wood": 6.0, "net": 6.0, "blue": 11.0, "metal": 6.0, **spec.get("margin_m", {})}
    result = {"runs": [], "cabins": [], "gates": 0, "heights": heights}
    station_cfg = spec.get("stations", {})
    make_gates = station_cfg.get("gates", True)
    make_cabins = station_cfg.get("cabins", True)

    def surface(x, z):
        u, v = (x - t.xmin) / t.dx, (z - t.zmin) / t.dz
        snow_depth = float(map_coordinates(alpha, [[v - 0.5], [u - 0.5]], order=1)[0])
        return t.height(x, z) + snow_depth

    def ensure_texture(kind):
        key = "Fence_" + kind
        if key in textures:
            return
        rng = np.random.default_rng(12)
        grain = gaussian_filter(rng.normal(size=(64, 128)), (0.6, 6))
        rgb = np.asarray(COLORS[kind]) + grain[..., None] * (95 if kind == "wood" else 20)
        textures[key] = _pack_texture(
            Image.fromarray(rgb.clip(0, 255).astype("uint8"))
        )

    def emit(source, kind, line):
        if kind not in heights:
            raise ValueError(f"Tipo de barrera desconocido: {kind}")
        key = "Fence_" + kind
        ensure_texture(kind)
        step = 4.5 if kind == "blue" else 3.0
        coords = sh.get_coordinates(
            line.interpolate(np.linspace(0, line.length, math.ceil(line.length / step) + 1))
        )
        path = np.array([[x, surface(x, z), z] for x, z in coords])
        result["runs"].append(
            dict(source=source, kind=kind, length_m=round(line.length, 2), path=path.round(3).tolist())
        )
        for i in range(0, len(path) - 1, 14):
            name = f"{key}_{len(objects)}"
            obj, arrays = fence(path[i : i + 15], kind, name, key, heights)
            objects.append(obj)
            meshes[name] = _pack_mesh(name, arrays)

    keep = [ski_area(runs, spawns).buffer(2)]
    for zone in spec.get("clear_zones_xz", []):
        keep.append(Polygon(zone))
    for lift in lifts:
        keep.extend(p.buffer(4) for p in lift.masts)
        keep.extend(p.buffer(8 if lift.kind != "gondola" else 22) for p in lift.stations)
        keep.append(lift.line.buffer(5))

    def decorate(blocked):
        occupied = []
        sh.prepare(blocked)
        cabin_key = "Cabina"
        if make_cabins and any(l.kind == "chairlift" for l in lifts) and cabin_key not in meshes:
            cabin(cabin_key, textures, meshes)
        for lift in lifts:
            for j, p in enumerate(lift.stations):
                label = lift.name + (" · llegada" if j else " · base")
                center = np.array(p.coords[0])
                other = np.array(lift.line.coords[-2 if j else 1])
                axis = other - center
                axis /= np.linalg.norm(axis)
                side = np.array([axis[1], -axis[0]])
                level = surface(*center)
                if make_gates:
                    previous = None
                    for sign in (-1, 1):
                        options = []
                        for r in range(6, 45, 2):
                            for along in range(-30, 31, 2):
                                a = center + side * sign * r + axis * along
                                b = a + axis * 7 + side * sign * 1.8
                                options.append([a, b])
                        coords = np.array(options)
                        middle = coords.mean(axis=1) - center
                        score = np.linalg.norm(middle, axis=1) + 0.42 * np.abs(middle @ side)
                        if previous is not None:
                            score += 0.55 * np.abs(middle @ axis - previous)
                        for k in np.argsort(score):
                            line = LineString(coords[k])
                            if not t.bounds.contains(line):
                                continue
                            if blocked.intersects(line) or any(g.intersects(line) for g in occupied):
                                continue
                            y0, y1 = [surface(*q) for q in coords[k]]
                            if abs(y0 - y1) > 3.2 or abs((y0 + y1) / 2 - level) > 5:
                                continue
                            emit(label, "gate", line)
                            result["gates"] += 1
                            occupied.append(line.buffer(2))
                            previous = middle[k] @ axis
                            break
                        else:
                            raise ValueError("Sin espacio para la entrada " + label)
                if lift.kind != "chairlift" or not make_cabins:
                    continue
                candidates = []
                for r in range(9, 46, 2):
                    for angle in np.linspace(0, 2 * np.pi, 48, endpoint=False):
                        pos = center + r * np.array([np.cos(angle), np.sin(angle)])
                        site = Point(pos).buffer(2.7)
                        if not t.bounds.contains(site):
                            continue
                        if blocked.intersects(site) or any(g.intersects(site) for g in occupied):
                            continue
                        ys = [
                            surface(*(pos + [x, z]))
                            for x in (-1.5, 0, 1.5)
                            for z in (-1.3, 0, 1.3)
                        ]
                        if abs(np.mean(ys) - level) < 4 and np.ptp(ys) < 1.5:
                            candidates.append((r + 9 * np.ptp(ys), site, pos, ys))
                    if candidates and min(c[0] for c in candidates) < r + 2:
                        break
                if not candidates:
                    raise ValueError("Sin explanada plana para la caseta de " + label)
                _, site, pos, ys = min(candidates, key=lambda c: c[0])
                x, z = float(pos[0]), float(pos[1])
                y = (min(ys) + max(ys)) / 2
                obj = visual(cabin_key, cabin_key, [x, y, z])
                obj["colliders-count"] = 1
                obj["colliders"]["value-0"] = {
                    "shape": 0,
                    "surface-type": 0,
                    **vector("local-position", x, y + 0.84, z),
                    **vector("local-rotation", 0, 0, 0),
                    **vector("local-scale", 1, 1, 1),
                    **vector("size", 3.06, 3.44, 2.66),
                    **vector("center", 0, 0, 0),
                    "radius": 0.0,
                    "height": 0.0,
                    "direction": 0,
                    "mesh-ref": "",
                }
                objects.append(obj)
                occupied.append(site)
                result["cabins"].append(dict(station=label, position=[x, y, z]))
        return occupied

    occupied = decorate(union_all(keep))
    blocked = union_all(keep + occupied)
    guides = [
        (g.get("name", "guía"), g["kind"], LineString(g["coords"]))
        for g in spec.get("guides", [])
    ]
    if guides:
        groups = {}
        for guide in guides:
            kind = guide[1]
            if kind not in margins:
                raise ValueError(f"Tipo de guía desconocido: {kind}")
            groups.setdefault(margins[kind], []).append(guide)
        for margin, group in groups.items():
            for source, kind, line in edges(t, alpha, group, margin, threshold):
                for piece in sh.get_parts(line.difference(blocked)):
                    if piece.length >= 5:
                        emit(source, kind, piece)
    else:
        kind = spec.get("auto_kind", "wood")
        if kind not in margins:
            raise ValueError(f"Tipo de barrera automática desconocido: {kind}")
        for coords in _rings(t, alpha, margins[kind], threshold):
            line = LineString(coords).simplify(0.4)
            for piece in sh.get_parts(line.difference(blocked)):
                if piece.length >= 5:
                    emit("auto", kind, piece)
    return result

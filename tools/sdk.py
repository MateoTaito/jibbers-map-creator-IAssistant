"""Map Tools 0.5: serialización y recursos adaptados de jibbers-valle-nevado (MIT)."""

import base64
import gzip
import io
import math
from dataclasses import dataclass

import numpy as np
import shapely
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import map_coordinates
from shapely.geometry import LineString, Point, box


@dataclass
class Lift:
    name: str
    osm_id: int
    aerialway: str
    kind: str
    line: LineString
    masts: list[Point]
    survey: LineString

    @property
    def stations(self):
        return Point(self.line.coords[0]), Point(self.line.coords[-1])


class Terrain:
    """Unity grid: [0, 0] is the southwest vertex, not a texel centre."""

    def __init__(self, heights, extent):
        self.h = heights
        self.xmin, xmax, self.zmin, zmax = extent
        self.xmax, self.zmax = xmax, zmax
        self.bounds = box(self.xmin, self.zmin, xmax, zmax)
        self.dx = (xmax - self.xmin) / (heights.shape[1] - 1)
        self.dz = (zmax - self.zmin) / (heights.shape[0] - 1)

    def height(self, x, z):
        fx, fz = (x - self.xmin) / self.dx, (z - self.zmin) / self.dz
        if not (0 <= fx <= self.h.shape[1] - 1 and 0 <= fz <= self.h.shape[0] - 1):
            raise ValueError(f"Outside terrain: {x}, {z}")
        i, j = min(int(fx), self.h.shape[1] - 2), min(int(fz), self.h.shape[0] - 2)
        u, v = fx - i, fz - j
        a, b = self.h[j : j + 2, i : i + 2]
        return float((1 - v) * ((1 - u) * a[0] + u * a[1]) + v * ((1 - u) * b[0] + u * b[1]))

    def patch(self, geometry, radius):
        """Grid slice and world coordinates around a point or short line."""
        left, bottom, right, top = geometry.bounds
        i = max(0, math.floor((left - radius - self.xmin) / self.dx))
        j = max(0, math.floor((bottom - radius - self.zmin) / self.dz))
        end_i = min(self.h.shape[1], math.ceil((right + radius - self.xmin) / self.dx) + 1)
        end_j = min(self.h.shape[0], math.ceil((top + radius - self.zmin) / self.dz) + 1)
        z, x = np.ogrid[j:end_j, i:end_i]
        return np.s_[j:end_j, i:end_i], self.xmin + x * self.dx, self.zmin + z * self.dz


def vector(prefix, x, y, z):
    return {f"{prefix}-{key}": float(v) for key, v in zip("xyz", (x, y, z))}


def make_lift(terrain, sector, lift):
    params = {
        "chairlift": {"speed": 4.0, "slack": 0.35, "spacing": 15.0},
        "gondola": {"speed": 5.0, "slack": 0.35, "spacing": 30.0},
        "tbar": {"speed": 3.0, "slack": 0.2, "extension": 5.0, "spacing": 12.0},
        "ropetow": {"speed": 3.0, "slack": 0.01},
    }
    a, b = lift.stations
    clearance = sector.get("lift_clearances_m", {}).get(
        lift.kind, sector["lift_ground_clearance_m"]
    )
    base_y = terrain.height(a.x, a.y) + clearance
    top_y = terrain.height(b.x, b.y) + clearance
    # JsonSerializer.SerializeArray writes the count in lift, then enters
    # the "masts" block before serializing each local Vector3.
    masts = {}
    for i, p in enumerate(lift.masts):
        y = terrain.height(p.x, p.y) + sector["mast_ground_clearance_m"]
        masts.update(vector(f"value-{i}", p.x - a.x, y - base_y, p.y - a.y))
    obj = {
        "id": lift.kind,
        **vector("position", a.x, base_y, a.y),
        **vector("rotation", 0, 0, 0),
        **vector("scale", 1, 1, 1),
        "parameters": {"reversed": False, **params[lift.kind]},
        "lift": {
            **vector("end-position", b.x - a.x, top_y - base_y, b.y - a.y),
            "masts-count": len(lift.masts),
            "masts": masts,
        },
    }
    # The SDK infers parameter types from the JSON tokens: integer 12 is
    # not readable through LiftGeometry.GetFloat, while 12.0 is.
    overrides = sector.get("lift_edits", {}).get(lift.name, {}).get("parameters", {})
    for key, value in overrides.items():
        if key not in params[lift.kind]:
            raise ValueError(f"Unknown {lift.kind} parameter {key}")
        obj["parameters"][key] = float(value)
    record = {
        "name": lift.name,
        "osm_id": lift.osm_id,
        "aerialway": lift.aerialway,
        "object_id": lift.kind,
        "base": [a.x, base_y, a.y],
        "top": [b.x, top_y, b.y],
        "run_m": lift.line.length,
        "masts": len(lift.masts),
        "speed": obj["parameters"]["speed"],
        "clearance_m": clearance,
    }
    return obj, record


def spawn_on_piste(terrain, sector, name, line, distance):
    """Aim down the chosen piste, with the skis parallel to the local snow surface."""
    p = line.interpolate(distance)
    ahead = line.interpolate(distance + 20)
    yaw = math.atan2(ahead.x - p.x, ahead.y - p.y)
    x, z = p.x, p.y
    h = terrain.height
    gx = (h(x + 2, z) - h(x - 2, z)) / 4
    gz = (h(x, z + 2) - h(x, z - 2)) / 4
    pitch = math.atan(-gx * math.sin(yaw) - gz * math.cos(yaw))
    roll = math.atan((gx * math.cos(yaw) - gz * math.sin(yaw)) * math.cos(pitch))
    speed = 0.0
    forward_velocity = "exit_speeds_mps" in sector
    if "station_exits" in sector:
        # The SDK's ski soles are 0.95 m below the body pivot. Fit the
        # lowest point of both skis against the quantised surface.
        roll = 0.0  # MapExporter serializes the forward direction only.
        if forward_velocity:
            speed = float(sector["exit_speeds_mps"][name])
        else:
            speed = sector["station_exits"].get(name, {}).get("glide_mps", 0)
        y = -math.inf
        for lateral in (-0.185, 0.185):
            for longitudinal in np.linspace(-0.8, 1.0, 10):
                along = longitudinal * math.cos(pitch) - 0.95 * math.sin(pitch)
                px = x + math.sin(yaw) * along + math.cos(yaw) * lateral
                pz = z + math.cos(yaw) * along - math.sin(yaw) * lateral
                y = max(y, h(px, pz) + 0.95 * math.cos(pitch) + longitudinal * math.sin(pitch))
    else:
        y = h(x, z) + sector["spawn_height_offset_m"] * math.sqrt(1 + gx * gx + gz * gz)
    if forward_velocity and speed:
        # Jibbers takes both the initial direction and speed from this vector.
        # Pitching it with the terrain reproduces the convention of the built-in maps.
        velocity = vector(
            "velocity",
            speed * math.sin(yaw) * math.cos(pitch),
            -speed * math.sin(pitch),
            speed * math.cos(yaw) * math.cos(pitch),
        )
    else:
        velocity = (
            vector("velocity", speed * math.sin(yaw), 0, speed * math.cos(yaw))
            if speed
            else vector("velocity", 0, 0, 0)
        )
    return {
        "name": name if name == "Snowpark" else f"{name} top",
        **vector("position", x, y, z),
        **vector("rotation", math.degrees(pitch), math.degrees(yaw) % 360, math.degrees(roll)),
        **velocity,
    }


def gz_b64(data: bytes) -> str:
    return base64.b64encode(gzip.compress(data, compresslevel=9, mtime=0)).decode("ascii")


def texture_data(arr: np.ndarray) -> dict:
    # South is at the top of the PNG: BasicSnowTerrain samples (u, 1-v).
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG", optimize=True)
    return {
        "format": 4,
        "width": arr.shape[1],
        "height": arr.shape[0],
        "encoding": "png",
        "linear": True,
        "mipmaps": False,
        "compression": 0,
        "data": gz_b64(buf.getvalue()),
    }


def resize(grid, size):
    return np.asarray(Image.fromarray(grid).resize((size, size), Image.Resampling.BILINEAR))


def crossfall_degrees(terrain, line, width):
    """Measure the transverse grade over the inner 64% of a piste, every metre."""
    distances = np.arange(2, line.length - 2, 1.0)
    centres = shapely.get_coordinates(line.interpolate(distances))
    tangent = shapely.get_coordinates(line.interpolate(distances + 2)) - shapely.get_coordinates(
        line.interpolate(distances - 2)
    )
    right = tangent[:, ::-1] * [1, -1] / np.linalg.norm(tangent, axis=1)[:, None]
    half = 0.32 * width

    def sample(offset):
        x, z = (centres + offset * right).T
        return map_coordinates(
            terrain.h, [(z - terrain.zmin) / terrain.dz, (x - terrain.xmin) / terrain.dx], order=1
        )

    return np.degrees(np.arctan(np.abs(sample(half) - sample(-half)) / (2 * half)))


def snow_masks(terrain, powder, mask_w, flow_w):
    # Texture samples are at cell centres, between the four R16 vertices.
    def centres(field, size):
        cells = (field[1:, 1:] + field[1:, :-1] + field[:-1, 1:] + field[:-1, :-1]) * 0.25
        return cells if cells.shape == (size, size) else resize(cells, size)

    snow = np.zeros((mask_w, mask_w, 4), dtype=np.uint8)
    snow[..., 0] = 255
    snow[..., 3] = np.rint(255 * centres(powder, mask_w)).astype(np.uint8)
    gz, gx = np.gradient(terrain.h, terrain.dz, terrain.dx)
    # Interpolate vectors before encoding angles, to avoid seams at 0/360 degrees.
    angle = np.arctan2(-centres(gx, flow_w), -centres(gz, flow_w))
    flow = np.zeros((flow_w, flow_w, 4), dtype=np.uint8)
    flow[..., 0] = np.rint((angle / (2 * math.pi) % 1) * 255).astype(np.uint8)
    flow[..., 3] = 255
    return snow, flow


def make_map(
    cfg,
    terrain,
    base_y,
    size_y,
    raw,
    snow,
    flow,
    objects,
    spawns,
    custom_objects=None,
    mesh_library=None,
    texture_library=None,
):
    first = spawns[0]
    sx, sz = cfg["sector"]["size_m"]
    custom_objects = custom_objects or []
    mesh_library = mesh_library or {}
    chunk = {
        **vector("position", terrain.xmin, base_y, terrain.zmin),
        **vector("size", sx, size_y, sz),
        "heightmap-resolution": terrain.h.shape[0],
        "terrain-data": gz_b64(raw),
        "snow-mask": texture_data(snow),
        "snow-mask-4channel": True,
        "snow-mask-2": texture_data(flow),
        "objects-count": len(objects),
        "objects": {f"value-{i}": obj for i, obj in enumerate(objects)},
        "custom-objects-count": len(custom_objects),
        "custom-objects": {f"value-{i}": obj for i, obj in enumerate(custom_objects)},
        "tree-prototypes-count": 0,
        "tree-prototypes": {},
        "repeats": 1,
        **vector("repeat-offset", 0, 0, 0),
    }
    meta = cfg["map"]
    return {
        "id": meta["id"],
        "name": meta["name"],
        "version": meta["version"],
        "mod-version": meta["mod_version"],
        "author": meta["author"],
        "remix-authors": "",
        "remix-ids": "",
        "scale": 1.0,
        **vector(
            "cam-start-position",
            first["position-x"],
            first["position-y"] + 60,
            first["position-z"] - 20,
        ),
        "allow-background-mountains": bool(
            cfg.get("allow_background_mountains", "horizon" not in cfg)
        ),
        "override-time": False,
        "day-time": 0.0,
        "sun-angle": 0.0,
        "chunks-count": 1,
        "chunks": {"value-0": chunk},
        "spawnpoints-count": len(spawns),
        "spawnpoints": {f"value-{i}": s for i, s in enumerate(spawns)},
        "mesh-library": mesh_library,
        "texture-library": texture_library or {},
    }


def _face(vertices, order, normal, uvs=None):
    """Append one flat-shaded face with winding whose cross product is the outward normal."""
    p = np.asarray([vertices[i] for i in order], dtype=np.float64)
    n = np.asarray(normal, dtype=np.float64)
    n /= np.linalg.norm(n)
    c = np.cross(p[1] - p[0], p[2] - p[0])
    reversed_face = float(c @ n) < 0
    if reversed_face:
        order = list(reversed(order))
        p = p[::-1]
    out_v = [p[0], p[1], p[2]]
    if len(order) == 4:
        out_v.append(p[3])
    if uvs is None:
        out_uv = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], dtype=np.float64)[: len(out_v)]
    else:
        out_uv = np.asarray(uvs, dtype=np.float64)
        if reversed_face:
            out_uv = out_uv[::-1]
    return out_v, n, out_uv


def _mesh_from_faces(faces):
    verts, norms, uvs, tris = [], [], [], []
    for face_verts, normal, face_uvs in faces:
        start = len(verts)
        for p, uv in zip(face_verts, face_uvs):
            verts.append(p)
            norms.append(normal)
            uvs.append(uv)
        count = len(face_verts)
        if count == 3:
            tris.extend([start, start + 1, start + 2])
        elif count == 4:
            tris.extend([start, start + 1, start + 2, start, start + 2, start + 3])
        else:
            raise ValueError("Only triangles and quads are supported")
    return (
        np.asarray(verts, dtype="<f4"),
        np.asarray(norms, dtype="<f4"),
        np.asarray(uvs, dtype="<f4"),
        np.asarray(tris, dtype="<i4"),
    )


def _pack_mesh(name, arrays):
    verts, norms, uvs, tris = arrays
    return {
        "vertex-count": len(verts),
        "vertices": gz_b64(verts.tobytes()),
        "normals": gz_b64(norms.tobytes()),
        "tangents": None,
        "colors": None,
        "uvs": gz_b64(uvs.tobytes()),
        "uv2s": None,
        "uv3s": None,
        "uv4s": None,
        "submesh-count": 1,
        "triangles-0": gz_b64(tris.tobytes()),
    }


def unit_box_arrays():
    faces = []
    # +Z, -Z, +X, -X, +Y, -Y; each face lists the four corners, outward normal.
    faces.append(
        _face(
            [(-0.5, -0.5, 0.5), (0.5, -0.5, 0.5), (0.5, 0.5, 0.5), (-0.5, 0.5, 0.5)],
            [0, 1, 2, 3],
            (0, 0, 1),
        )
    )
    faces.append(
        _face(
            [(0.5, -0.5, -0.5), (-0.5, -0.5, -0.5), (-0.5, 0.5, -0.5), (0.5, 0.5, -0.5)],
            [0, 1, 2, 3],
            (0, 0, -1),
        )
    )
    faces.append(
        _face(
            [(0.5, -0.5, -0.5), (0.5, -0.5, 0.5), (0.5, 0.5, 0.5), (0.5, 0.5, -0.5)],
            [0, 1, 2, 3],
            (1, 0, 0),
        )
    )
    faces.append(
        _face(
            [(-0.5, -0.5, 0.5), (-0.5, -0.5, -0.5), (-0.5, 0.5, -0.5), (-0.5, 0.5, 0.5)],
            [0, 1, 2, 3],
            (-1, 0, 0),
        )
    )
    faces.append(
        _face(
            [(-0.5, 0.5, 0.5), (0.5, 0.5, 0.5), (0.5, 0.5, -0.5), (-0.5, 0.5, -0.5)],
            [0, 1, 2, 3],
            (0, 1, 0),
        )
    )
    faces.append(
        _face(
            [(-0.5, -0.5, -0.5), (0.5, -0.5, -0.5), (0.5, -0.5, 0.5), (-0.5, -0.5, 0.5)],
            [0, 1, 2, 3],
            (0, -1, 0),
        )
    )
    return _mesh_from_faces(faces)


def _part(mesh_key, position, rotation, scale, material):
    return {
        "mesh": mesh_key,
        **vector("local-position", *position),
        **vector("local-rotation", *rotation),
        **vector("local-scale", *scale),
        "materials-count": 1,
        "materials": {"value-0": dict(material)},
        "lod-group-index": -1,
        "lod-index": 0,
        "shadow-casting-mode": 1,
    }


def _pack_texture(img):
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return {
        "format": 4,
        "width": img.width,
        "height": img.height,
        "encoding": "png",
        "linear": False,
        "mipmaps": True,
        "compression": 0,
        "data": gz_b64(buf.getvalue()),
    }


def _material_dict(spec, prefix):
    color = spec.get("base_color", [1.0, 1.0, 1.0, 1.0])
    emission = spec.get("emission_color", [0.0, 0.0, 0.0, 1.0])

    def ref(key):
        name = spec.get(key)
        return prefix + name if name else ""

    base = ref("texture")
    emis = base if spec.get("emission_from_base") else ref("emission_texture")
    return {
        "base-tex": base,
        "metallic-tex": ref("metallic_texture"),
        "roughness-tex": ref("roughness_texture"),
        "normal-tex": ref("normal_texture"),
        "emission-tex": emis,
        "render-mode": 0,
        "alpha-cutoff": 0.5,
        "tiling-x": float(spec.get("tiling_x", 1.0)),
        "tiling-y": float(spec.get("tiling_y", 1.0)),
        "offset-x": float(spec.get("offset_x", 0.0)),
        "offset-y": float(spec.get("offset_y", 0.0)),
        "cull-mode": 2,
        "base-color-r": float(color[0]),
        "base-color-g": float(color[1]),
        "base-color-b": float(color[2]),
        "base-color-a": float(color[3]),
        "emission-color-r": float(emission[0]),
        "emission-color-g": float(emission[1]),
        "emission-color-b": float(emission[2]),
        "metallic": float(spec.get("metallic", 0.0)),
        "smoothness": float(spec.get("smoothness", 0.3)),
        "lit": True,
    }


def sign_image(name, grade):
    """High contrast name plate; the badge repeats the resort symbol."""
    color = grade["color"]
    metal = "#273744"
    im = Image.new("RGB", (1024, 256), metal)
    pen = ImageDraw.Draw(im)
    pen.rounded_rectangle((7, 7, 1016, 248), 25, color, "white", 7)
    pen.rounded_rectangle((37, 39, 213, 216), 15, "white")
    if grade["symbol"] == "circle":
        pen.ellipse((68, 71, 182, 185), color)
    elif grade["symbol"] == "square":
        pen.rectangle((72, 75, 178, 181), color)
    elif grade["symbol"] == "triangle":
        pen.polygon([(125, 60), (57, 183), (193, 183)], color)
    elif grade["symbol"] == "diamond":
        pen.polygon([(125, 51), (60, 127), (125, 204), (190, 127)], color)
    else:
        raise ValueError(grade)
    label = name.upper()
    font = ImageFont.load_default(size=136)
    font = ImageFont.load_default(size=max(1, min(136, int(136 * 715 / font.getlength(label)))))
    x0, y0, x1, y1 = pen.textbbox((0, 0), label, font)
    pen.text((604 - (x0 + x1) / 2, 128 - (y0 + y1) / 2), label, "white", font)
    for y in (36, 219):
        pen.ellipse((980, y - 6, 992, y + 6), "#d5e2e9", metal)
    return im


def sign_mesh():
    """One metal post and a double-sided board; the skier approaches from -Z."""
    verts, norms, uv, tri = unit_box_arrays()
    post = verts * [0.15, 3.94, 0.13] + [0, 0.47, 0]
    board = verts * [3.6, 0.90, 0.16] + [0, 2.18, 0]
    # Seen from -Z in Unity, +X is right. Reverse U on the opposite face.
    uv[:] = 0.002
    for side in (-1, 1):
        face = norms[:, 2] == side
        uv[face] = verts[face, :2] * [-side, 1] + 0.5
    return (
        np.vstack((board, post)).astype("<f4"),
        np.tile(norms, (2, 1)),
        np.vstack((uv, np.full_like(uv, 0.002))),
        np.r_[tri, tri + len(verts)],
    )


def bamboo_image(color):
    im = Image.new("RGB", (64, 256), color)
    pen = ImageDraw.Draw(im, "RGBA")
    # Fine longitudinal fibres, darker nodes and a reflective band below the tip.
    for x in range(0, 64, 3):
        pen.line((x, 0, x, 255), (255, 255, 255, (x * 7) % 32))
    for y in (38, 83, 132, 188, 235):
        pen.rectangle((0, y, 63, y + 2), (12, 25, 17, 84))
        pen.line((0, y + 3, 63, y + 3), (255, 255, 255, 88))
    pen.rectangle((0, 12, 63, 22), "#f6f9fc")
    return im


def bamboo_mesh(positions, height, diameter):
    """Batch neighbouring stalks in local coordinates for distance culling."""
    sides = 8
    radius = diameter / 2
    angle = np.arange(sides + 1) * (2 * math.pi / sides)
    ring = np.column_stack((np.cos(angle), np.zeros_like(angle), np.sin(angle)))
    bottom = radius * ring - [0, 0.42, 0]
    top = radius * 0.80 * ring + [0, height, 0]
    v = np.vstack((bottom[:-1], top[:-1], top[1:], bottom[1:], top[:-1], [0, height, 0]))
    n = ring[:-1] + ring[1:]
    n[:, 1] = 2 * math.cos(math.pi / sides) * 0.20 * radius / (height + 0.42)
    n /= np.linalg.norm(n, axis=1)[:, None]
    normals = np.vstack((np.tile(n, (4, 1)), np.tile([0, 1, 0], (sides + 1, 1))))
    uv = np.tile([0.5, 0.99], (len(v), 1))
    uv[: 4 * sides] = np.repeat([[0, 0], [0, 1], [1, 1], [1, 0]], sides, axis=0)
    i = np.arange(sides)
    tris = np.column_stack(
        (
            i,
            i + sides,
            i + 2 * sides,
            i,
            i + 2 * sides,
            i + 3 * sides,
            np.full(sides, 5 * sides),
            4 * sides + (i + 1) % sides,
            4 * sides + i,
        )
    )
    vertices = (positions[:, None, :] + v).reshape(-1, 3)
    indices = np.arange(len(positions))[:, None] * len(v) + tris.ravel()
    return (
        vertices.astype("<f4"),
        np.tile(normals, (len(positions), 1)).astype("<f4"),
        np.tile(uv, (len(positions), 1)).astype("<f4"),
        indices.astype("<i4"),
    )


def visual(mesh, texture, position, yaw=0):
    material = _material_dict({"texture": texture, "smoothness": 0.18}, "")
    part = _part(mesh, position, (0, yaw, 0), (1, 1, 1), material)
    return {
        "surface-type": 0,
        "disable-distance-culling": False,
        "timed-visibility": False,
        **vector("position", *position),
        **vector("rotation", 0, yaw, 0),
        **vector("scale", 1, 1, 1),
        "parts-count": 1,
        "parts": {"value-0": part},
        "colliders-count": 0,
        "colliders": {},
        "lod-groups-count": 0,
        "lod-groups": {},
        "lights-count": 0,
        "lights": {},
    }

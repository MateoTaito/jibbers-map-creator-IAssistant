"""Auditoría de solo lectura de objetos propios en exportaciones Map Tools 0.5."""

import argparse
import base64
import gzip
import json
import math
import struct
import sys
import zlib
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def rows(parent, key):
    # JsonSerializer.SerializeArray escribe un objeto con claves value-N.
    items = parent[key]
    require(len(items) == parent[key + "-count"], f"recuento inconsistente: {key}")
    return [items[f"value-{i}"] for i in range(len(items))]


def blob(value):
    data = base64.b64decode(value, validate=True)
    return gzip.decompress(data) if data.startswith(b"\x1f\x8b") else data


def positive_xyz(obj, prefix, label):
    xyz = tuple(obj[f"{prefix}-{axis}"] for axis in "xyz")
    require(all(math.isfinite(v) and v > 0 for v in xyz), f"{label}: {prefix}={xyz}")
    return xyz


def check_mesh(name, mesh, detail):
    n = mesh["vertex-count"]
    data = blob(mesh["vertices"])
    require(n > 0 and len(data) == 12 * n, f"{name}: vértices inconsistentes")
    vertices = memoryview(data).cast("f")
    require(all(map(math.isfinite, vertices)), f"{name}: coordenada no finita")
    triangles = 0
    for i in range(mesh["submesh-count"]):
        idx = blob(mesh[f"triangles-{i}"])
        require(
            len(idx) % 12 == 0 and all(j < n for (j,) in struct.iter_unpack("<I", idx)),
            f"{name}: índices inválidos en submalla {i}",
        )
        triangles += len(idx) // 12
    require(triangles, f"{name}: malla sin triángulos")
    if detail:
        axes = (vertices[axis::3] for axis in range(3))
        bounds = [round(max(coords) - min(coords), 5) for coords in axes]
        print(f"  {name}: {n} vértices, {triangles} triángulos, tamaño local XYZ={bounds}")


def check_part(part, meshes, textures, label):
    name = part["mesh"]
    require(name in meshes, f"{label}: malla ausente {name!r}")
    positive_xyz(part, "local-scale", label)
    materials = rows(part, "materials")
    if len(materials) != meshes[name]["submesh-count"]:
        print(f"AVISO {label}: revisar materiales por submalla en {name}", file=sys.stderr)
    for mat in materials:
        refs = [v for k, v in mat.items() if k.endswith("-tex")]
        refs.extend(p["ref"] for p in mat.get("extra-props", {}).values() if p["type"] == 3)
        for ref in filter(None, refs):
            require(ref in textures, f"{label}: textura ausente {ref!r}")


def check_collider(col, meshes, label):
    positive_xyz(col, "local-scale", label)
    shape = col["shape"]
    require(col["surface-type"] in (0, 1, 2), f"{label}: superficie desconocida")
    if shape == 0:
        return f"Box{positive_xyz(col, 'size', label)}"
    if shape in (1, 2):
        r = col["radius"]
        require(math.isfinite(r) and r > 0, f"{label}: radio inválido")
        if shape == 1:
            return f"Sphere r={r}"
        h = col["height"]
        require(
            math.isfinite(h) and h > 0 and col["direction"] in (0, 1, 2),
            f"{label}: cápsula inválida",
        )
        return f"Capsule r={r} h={h} eje={col['direction']}"
    require(shape == 3 and col["mesh-ref"] in meshes, f"{label}: collider o malla inválidos")
    return f"Mesh {col['mesh-ref']}"


def audit(data, detail):
    require(data["version"] == "0.5", "se esperaba formato 0.5")
    chunks = rows(data, "chunks")
    meshes, textures = data["mesh-library"], data["texture-library"]
    counts = {
        "chunks": len(chunks),
        "spawns": len(rows(data, "spawnpoints")),
        "native": 0,
        "custom": 0,
        "parts": 0,
        "colliders": 0,
        "jib": 0,
        "meshes": len(meshes),
        "textures": len(textures),
    }
    for name, mesh in meshes.items():
        check_mesh(name, mesh, detail)
    for name, tex in textures.items():
        require(
            tex["width"] > 0 and tex["height"] > 0 and blob(tex["data"]), f"{name}: textura vacía"
        )
    for i, chunk in enumerate(chunks):
        counts["native"] += len(rows(chunk, "objects"))
        for j, obj in enumerate(rows(chunk, "custom-objects")):
            label = f"chunk {i}, custom {j}"
            positive_xyz(obj, "scale", label)
            parts, cols = rows(obj, "parts"), rows(obj, "colliders")
            lights = rows(obj, "lights")
            require(parts or lights, f"{label}: sin partes ni luces")
            require(obj["surface-type"] in (0, 1, 2), f"{label}: superficie desconocida")
            if obj["surface-type"] == 2:
                require(
                    obj["intended-up-method"] in range(11), f"{label}: orientación Jib desconocida"
                )
            counts["custom"] += 1
            counts["parts"] += len(parts)
            counts["colliders"] += len(cols)
            for part in parts:
                check_part(part, meshes, textures, label)
            for col in cols:
                shape = check_collider(col, meshes, label)
                if col["surface-type"] == 2:
                    counts["jib"] += 1
                if detail:
                    surface = ("Generic", "Snow", "Jib")[col["surface-type"]]
                    print(f"  {label}: {surface} {shape}")
            if obj["surface-type"] == 2 and not any(c["surface-type"] == 2 for c in cols):
                print(f"AVISO {label}: raíz Jib sin contacto Jib", file=sys.stderr)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mapa", type=Path)
    parser.add_argument("--detalle", action="store_true", help="tamaños locales y contactos")
    for key in (
        "chunks",
        "spawns",
        "native",
        "custom",
        "parts",
        "colliders",
        "jib",
        "meshes",
        "textures",
    ):
        parser.add_argument("--" + key, type=int, metavar="N", help=f"total esperado: {key}")
    args = parser.parse_args()
    try:
        data = json.loads(args.mapa.read_bytes())
        counts = audit(data, args.detalle)
        print(f"{data['id']}: " + " ".join(f"{k}={v}" for k, v in counts.items()))
        for key, actual in counts.items():
            expected = getattr(args, key)
            require(
                expected is None or actual == expected,
                f"{key}: se esperaban {expected}, hay {actual}",
            )
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        EOFError,
        zlib.error,
    ) as error:
        sys.exit(f"Error al auditar {args.mapa}: {error}")


if __name__ == "__main__":
    main()

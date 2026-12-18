"""Convierte ejes revisados GeoJSON (WGS84) al sistema local del sector."""

import argparse
import json
from pathlib import Path

from pyproj import Transformer


def convert(cfg, geo):
    project = Transformer.from_crs("EPSG:4326", cfg["crs"], always_xy=True)
    east, north = cfg["origin"]
    runs, lifts = [], []
    for feature in geo["features"]:
        geom, props = feature["geometry"], feature["properties"]
        if geom["type"] != "LineString" or not props["source"].strip():
            raise ValueError("Cada elemento necesita LineString y fuente")
        points = []
        for lon, lat, *_ in geom["coordinates"]:
            x, z = project.transform(lon, lat, errcheck=True)
            points.append([round(x - east, 3), round(z - north, 3)])
        common = {"name": props["name"], "source": props["source"]}
        if props["type"] == "run":
            runs.append(
                dict(**common, grade=props["grade"], width=float(props["width"]), xz=points)
            )
        elif props["type"] == "lift" and len(points) == 2:
            lifts.append(
                dict(
                    **common,
                    kind=props["kind"],
                    base=points[0],
                    top=points[1],
                    exit=props["exit"],
                    speed=float(props["speed"]),
                )
            )
        else:
            raise ValueError("Usa run o lift; los remontes rectos requieren dos puntos")
    if not runs or not lifts:
        raise ValueError("Faltan pistas o remontes")
    return dict(cfg, runs=runs, lifts=lifts)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("base", type=Path)
    p.add_argument("geojson", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    result = convert(json.loads(args.base.read_bytes()), json.loads(args.geojson.read_bytes()))
    with args.output.open("x") as f:
        json.dump(result, f, ensure_ascii=False, allow_nan=False, indent=2)
        f.write("\n")

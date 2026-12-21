import copy
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np
from audit import blob, rows
from check import check
from PIL import Image
from routes import convert
from sdk import gz_b64

from build import build


class MapTest(unittest.TestCase):
    def setUp(self):
        self.example = Path(__file__).resolve().parents[1] / "example"
        self.cfg = json.loads((self.example / "resort.json").read_bytes())
        self.data = json.loads((self.example / "map/cerro-luz.jbrmap").read_bytes())

    def test_regeneration(self):
        with tempfile.TemporaryDirectory() as out:
            build(self.example / "resort.json", Path(out))
            generated = json.loads((Path(out) / "cerro-luz.jbrmap").read_bytes())
            self.assertEqual(check(generated, self.cfg), check(self.data, self.cfg))

    def test_bad_mask(self):
        self.data["chunks"]["value-0"]["snow-mask"]["linear"] = False
        with self.assertRaises(ValueError):
            check(self.data, self.cfg)

    def test_bad_spawn(self):
        self.data["spawnpoints"]["value-0"]["velocity-z"] = 10
        with self.assertRaises(ValueError):
            check(self.data, self.cfg)

    def test_routes(self):
        geo = json.loads((self.example / "routes.geojson").read_bytes())
        cfg = convert(self.cfg, geo)
        self.assertEqual(cfg["runs"], self.cfg["runs"])
        self.assertEqual(cfg["lifts"][1]["top"], self.cfg["lifts"][1]["top"])
        self.assertEqual(check(self.data, cfg)["spawns"], 2)

    def _object(self, prefix):
        ch = self.data["chunks"]["value-0"]
        return next(
            obj
            for obj in rows(ch, "custom-objects")
            if obj["parts"]["value-0"]["mesh"].startswith(prefix)
        )

    def test_barrier_height_and_contact(self):
        obj = self._object("Fence_wood_")
        col = obj["colliders"]["value-0"]
        col["size-y"] *= 0.5
        with self.assertRaises(ValueError):
            check(self.data, self.cfg)

    def test_rock_requires_convex_collider(self):
        obj = self._object("Roca_")
        obj["colliders"]["value-0"]["shape"] = 0
        with self.assertRaises(ValueError):
            check(self.data, self.cfg)

    def test_exposed_rock_mask(self):
        ch = self.data["chunks"]["value-0"]
        img = Image.open(io.BytesIO(blob(ch["snow-mask"]["data"]))).convert("RGBA")
        pixels = np.array(img)
        pixels[..., 0] = 255
        buf = io.BytesIO()
        Image.fromarray(pixels).save(buf, format="PNG", optimize=True)
        ch["snow-mask"]["data"] = gz_b64(buf.getvalue())
        with self.assertRaises(ValueError):
            check(self.data, self.cfg)

    def test_duplicate_background_mountains(self):
        self.data["allow-background-mountains"] = True
        with self.assertRaises(ValueError):
            check(self.data, self.cfg)

    def test_horizon_wall_required(self):
        obj = self._object("Cordillera_0")
        obj["colliders-count"] = 0
        obj["colliders"] = {}
        with self.assertRaises(ValueError):
            check(self.data, self.cfg)

    def test_optional_features_can_be_omitted(self):
        cfg = copy.deepcopy(self.cfg)
        for key in ("horizon", "off_piste", "barriers"):
            cfg.pop(key, None)
        cfg["map"]["id"] = "cerro-basico"
        for lift in cfg["lifts"]:
            lift.pop("masts_m", None)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "resort.json").write_text(json.dumps(cfg))
            shutil.copyfile(self.example / "relieve.tif", folder / "relieve.tif")
            build(folder / "resort.json", folder / "out")
            data = json.loads((folder / "out/cerro-basico.jbrmap").read_bytes())
            report = check(data, cfg)
            self.assertEqual(
                (report["custom"], report["colliders"], report["meshes"], report["textures"]),
                (8, 0, 7, 4),
            )


if __name__ == "__main__":
    unittest.main()

import json
import tempfile
import unittest
from pathlib import Path

from check import check
from routes import convert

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


if __name__ == "__main__":
    unittest.main()

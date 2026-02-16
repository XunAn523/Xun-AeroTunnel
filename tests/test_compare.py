import json
import unittest
from pathlib import Path

from tools.compare import compare


class AxleLoads(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "axle_pair.json"
        self.data = json.loads(path.read_text(encoding="utf-8"))

    def test_reference(self):
        out = compare(self.data)
        self.assertAlmostEqual(out["a"]["cd"], 0.30)
        self.assertAlmostEqual(out["a"]["cl"], 0.10)
        self.assertAlmostEqual(out["a"]["cda_m2"], 0.66)
        self.assertEqual(out["status"], "arithmetic_only")
        d = out["delta_b_minus_a"]
        for key, value in (("cd", 0.01), ("drag_n", 11.88), ("drag_power_w", 356.4),
                           ("front_load_n", -50), ("rear_load_n", 350), ("downforce_n", 300)):
            self.assertAlmostEqual(d[key], value)

    def test_center_and_axles(self):
        for moment, front, rear in ((0, 100, 100), (-270, 200, 0), (270, 0, 200)):
            with self.subTest(moment=moment):
                self.data["b"].update(fz_n=-200, my_nm=moment)
                out = compare(self.data)["b"]
                self.assertAlmostEqual(out["front_load_n"], front)
                self.assertAlmostEqual(out["rear_load_n"], rear)
                self.assertAlmostEqual(front + rear, out["downforce_n"])

    def test_identical_geometry_control(self):
        self.data["b"].update(self.data["a"], id="repeat")
        self.assertTrue(all(v == 0 for v in compare(self.data)["delta_b_minus_a"].values()))

    def test_wrong_reference(self):
        for name, val in (("setup_id", "other"), ("area_m2", 2.1), ("speed_mps", 29),
                          ("wheelbase_m", 0), ("density_kg_m3", -1), ("yaw_deg", 5),
                          ("domain", "half"), ("moment_origin", "cg"), ("axes", "x_forward")):
            with self.subTest(field=name):
                ref = self.data["b"]["reference"]
                old = ref[name]
                ref[name] = val
                with self.assertRaises(ValueError):
                    compare(self.data)
                ref[name] = old

    def test_non_numeric_and_missing(self):
        for invalid in (float("nan"), float("inf"), True, "4", None):
            self.data["a"]["my_nm"] = invalid
            with self.assertRaises(ValueError):
                compare(self.data)
        del self.data["a"]["my_nm"]
        with self.assertRaises(ValueError):
            compare(self.data)

    def test_reused_id(self):
        self.data["b"]["id"] = self.data["a"]["id"]
        with self.assertRaises(ValueError):
            compare(self.data)


if __name__ == "__main__":
    unittest.main()

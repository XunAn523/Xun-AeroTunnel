import struct
import unittest

from tools.motorbike_quality import assess, flux_check


def field(outgoing=4.0):
    def block(name, value):
        header = b"\n    " + name + b"\n    {\n type calculated;\n value nonuniform List<scalar>\n1\n("
        return header + struct.pack("<d", value) + b");\n    }"
    return (b'arch "LSB;label=32;scalar=64";\ndimensions [0 3 -1 0 0 0 0];\nboundaryField\n{'
            + block(b"inlet", -4.0) + block(b"outlet", outgoing)
            + b"\n    wall\n    {\n type calculated;\n value uniform 0;\n    }\n}")


class MotorBikeQuality(unittest.TestCase):
    def test_net_flow_and_coverage(self):
        self.assertEqual(flux_check(field(), 3)["net_m3_s"], 0)
        self.assertAlmostEqual(flux_check(field(4.001), 3)["relative_imbalance"], 0.00025)
        for phi, count in [(field(), 4), (field(float("nan")), 3), (field(-1), 3),
                           (field().replace(b"scalar=64", b"scalar=32"), 3), (field()[:110], 3)]:
            with self.assertRaises(ValueError):
                flux_check(phi, count)

    def test_residuals_and_loads_checked_separately(self):
        mesh = "Mesh OK.\nboundary patches: 3\nMax skewness = 3.8\nMesh non-orthogonality Max: 64"
        s = {k: dict(sd=0.001, drift=0.001) for k in ("Cd", "Cl", "Cl(f)", "Cl(r)")}
        s["case"] = "test"
        s["median_initial_residuals"] = {k: 1e-6 for k in ("Ux","Uy","Uz","p","k","omega")}
        s["median_initial_residuals"]["p"] = 0.001
        q = assess(s, mesh, field())
        self.assertTrue(all(q["load_window_pass"].values()))
        self.assertFalse(q["initial_residual_pass"]["p"])
        self.assertEqual(q["flux_steps_401_500"], "not_sampled_each_step")
        s["Cl(r)"]["drift"] = -0.0031
        self.assertFalse(assess(s, mesh, field())["load_window_pass"]["Cl(r)"])

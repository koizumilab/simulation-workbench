"""lib/（simthermal, simlammps）と core の共通関数（simcheck.summarize）のテスト。"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "core", "scripts"))
sys.path.insert(0, os.path.join(ROOT, "lib", "thermal"))
sys.path.insert(0, os.path.join(ROOT, "lib", "lammps"))
import simcheck  # noqa: E402
import simlammps  # noqa: E402
import simthermal  # noqa: E402

FX = os.path.join(ROOT, "tests", "fixtures")


class ThermalTest(unittest.TestCase):
    def test_hunt_phi_scaling(self):
        ratio = simthermal.hunt_g_crit(1e15, 0, 10, 0.0066) / simthermal.hunt_g_crit(1e15, 0, 10, 0.49)
        self.assertAlmostEqual(ratio * 0.617, 2.88, delta=0.05)
        self.assertEqual(simthermal.hunt_g_crit(1e15, 12, 10), 0.0)

    def test_crossings_and_history(self):
        t = [0, 1, 2, 3, 4]
        T = [300, 1800, 1700, 1500, 1400]
        c = simthermal.crossings(t, T, 1650)
        self.assertEqual([x[1] for x in c], [1, -1])
        r = simthermal.thermal_history(t, T, 1650, 1450)
        self.assertAlmostEqual(r["t_liq"], 2.25)
        self.assertGreater(r["cr_liq"], 0)
        G, R = simthermal.g_r_from_rate(100.0, R=0.5)
        self.assertEqual((G, R), (200.0, 0.5))
        self.assertEqual(simthermal.gradient_rate(10, 2), (20, 5))


class LammpsTest(unittest.TestCase):
    def test_dem_and_md_logs_parse(self):
        info = simlammps.parse_log(os.path.join(FX, "dem", "log.lammps.ok"))
        self.assertTrue(info["marker"])
        self.assertTrue(info["blocks"])
        secs = simlammps.parse_lammps_thermo(os.path.join(FX, "md", "lammps_ok", "log.lammps"))
        self.assertEqual(secs[0]["header"][0], "Step")
        with open(os.path.join(FX, "md", "lammps_bad", "log.lammps")) as f:
            scan = simlammps.lammps_scan(f.read())
        self.assertTrue(scan["errors"] or scan["nan"] or not scan["finished"])

    def test_err_rules(self):
        import re
        hit = next(r for r in simlammps.ERR_RULES if re.search(r[0], "ERROR: Lost atoms: original 10 current 9"))
        self.assertEqual((hit[1], hit[2]), ("numerical", "instability"))


class SummarizeTest(unittest.TestCase):
    def test_summarize(self):
        s = simcheck.summarize([1.0, 2.0, 3.0])
        self.assertEqual(s["n"], 3)
        self.assertAlmostEqual(s["ci95"], 4.303 * s["se"])
        self.assertIsNone(simcheck.summarize([1.0])["se"])
        self.assertEqual(simcheck.t975(100), 1.980)


if __name__ == "__main__":
    unittest.main()

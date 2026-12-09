import json
import math
import os
import tempfile
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import run_type_script

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FX = os.path.join(ROOT, "tests", "fixtures", "ca")
TYPE = os.path.join(ROOT, "types", "ca")


def run(script, *args):
    return run_type_script("ca", script, args)


def fx(*p):
    return os.path.join(FX, *p)


class DefinitionTest(unittest.TestCase):
    def test_json_files(self):
        for f in ("type.json", "thresholds.json", "schema.json", "guardrails.json"):
            with open(os.path.join(TYPE, f)) as fh:
                json.load(fh)
        with open(os.path.join(TYPE, "guardrails.json")) as fh:
            rules = json.load(fh)["rules"]
        th_keys = json.load(open(os.path.join(TYPE, "thresholds.json")))
        ids = [r["id"] for r in rules]
        self.assertEqual(len(ids), len(set(ids)))
        for r in rules:
            self.assertIn(r["gate"], ("design", "input", "check", "analyze"))
            self.assertIn(r["severity"], ("error", "warn"))
            self.assertEqual(sum(k in r["check"] for k in ("script", "manual", "builtin")), 1)
            if "builtin" in r["check"]:
                self.assertRegex(r["check"]["builtin"], r"^phys\.")
                if isinstance(r["check"].get("tol"), str):
                    self.assertIn(r["check"]["tol"], th_keys)
            if "script" in r["check"]:
                self.assertTrue(os.path.isfile(os.path.join(TYPE, "scripts", r["check"]["script"])))
        with open(os.path.join(TYPE, "thresholds.json")) as fh:
            th = json.load(fh)
        for k in th:
            self.assertRegex(k, r"^V[0-7]\.[a-z_]+$")


class CheckTest(unittest.TestCase):
    def test_ok(self):
        r = run("ca_check.py", fx("job1", "runs", "1"), "--grains", fx("grains_full.txt"),
                "--temperature", fx("tmtlcr_ok.csv"))
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn("V0: {verdict: pass", r.stdout)
        self.assertIn("V1: {verdict: pass", r.stdout)

    def test_v1_unknown_without_inputs(self):
        r = run("ca_check.py", fx("job1", "runs", "1"))
        self.assertEqual(r.returncode, 0)
        self.assertIn("V1: {verdict: unknown", r.stdout)

    def test_unsolidified(self):
        r = run("ca_check.py", fx("job1", "runs", "1"), "--grains", fx("grains_unsolid.txt"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("V1: {verdict: fail", r.stdout)
        self.assertIn("category: input", r.stdout)

    def test_bad_temperature(self):
        r = run("ca_check.py", fx("job1", "runs", "1"), "--temperature", fx("tmtlcr_bad.csv"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("V1: {verdict: fail", r.stdout)

    def test_walltime(self):
        r = run("ca_check.py", fx("job1", "runs", "2"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("category: resource", r.stdout)
        self.assertIn("subcategory: timeout", r.stdout)
        self.assertIn("action: fix-resources", r.stdout)
        r = run("ca_check.py", fx("job1", "runs", "2"), "--restartable")
        self.assertIn("action: extend", r.stdout)

    def test_crash(self):
        r = run("ca_check.py", fx("job1", "runs", "3"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("subcategory: crash", r.stdout)

    def test_marker_pattern_override(self):
        with tempfile.TemporaryDirectory() as d:
            pat = os.path.join(d, "p.json")
            with open(pat, "w") as f:
                json.dump({"finished": ["Simulation complete"]}, f)
            self.assertEqual(run("ca_check.py", fx("job1", "runs", "1"), "--patterns", pat).returncode, 0)
            r = run("ca_check.py", fx("job1", "runs", "4"), "--patterns", pat)
            self.assertEqual(r.returncode, 1)
            self.assertIn("終了マーカーなし", r.stdout)

    def test_missing_output_pattern(self):
        with tempfile.TemporaryDirectory() as d:
            pat = os.path.join(d, "p.json")
            with open(pat, "w") as f:
                json.dump({"outputs": ["*.vtk"]}, f)
            self.assertEqual(run("ca_check.py", fx("job1", "runs", "1"), "--patterns", pat).returncode, 0)
            self.assertEqual(run("ca_check.py", fx("job1", "runs", "4"), "--patterns", pat).returncode, 1)

    def test_bad_input(self):
        self.assertEqual(run("ca_check.py", fx("nonexistent")).returncode, 2)

    def test_threshold_override(self):
        r = run("ca_check.py", fx("job1", "runs", "1"), "--grains", fx("grains_unsolid.txt"),
                "--threshold", "V1.unsolidified_fraction_max=0.2")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("[cli]", r.stdout)


class ThermalTest(unittest.TestCase):
    def test_rates_and_hunt(self):
        r = run("ca_thermal.py", "rates", "--G", "5e5", "--R", "0.01", "--n0", "1e15", "--dtn", "0", "--dtc", "10")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("G*R (冷却速度) = 5000 K/s", r.stdout)
        self.assertIn("G/R = 5e+07", r.stdout)
        self.assertIn("< 617000", r.stdout)  # 0.617 * (1e15)^(1/3) * 10
        self.assertIn("equiaxed", r.stdout)

    def test_hunt_phi_scaling(self):
        sys_path = os.path.join(TYPE, "scripts")
        import sys
        sys.path.insert(0, sys_path)
        import ca_common
        ratio = ca_common.hunt_g_crit(1e15, 0, 10, 0.0066) / ca_common.hunt_g_crit(1e15, 0, 10, 0.49)
        self.assertAlmostEqual(ratio * 0.617, 2.88, delta=0.05)  # 文献の 2.9 前後
        self.assertEqual(ca_common.hunt_g_crit(1e15, 12, 10), 0.0)

    def test_convert_constant_cooling(self):
        with tempfile.TemporaryDirectory() as d:
            out, rec = os.path.join(d, "o.csv"), os.path.join(d, "rec.json")
            r = run("ca_thermal.py", "convert", "--csv", fx("hist.csv"), "--tliq", "1700", "--tsol", "1500",
                    "--freezing-range", "2000", "--record", rec, "--out", out)
            self.assertEqual(r.returncode, 0, r.stderr)
            rows = open(out).read().strip().splitlines()
            self.assertEqual(rows[0], "x,y,z,tm,tl,cr")
            self.assertEqual(len(rows), 2)  # 2 点目は液相線に達しない
            x, y, z, tm, tl, cr = map(float, rows[1].split(","))
            self.assertAlmostEqual(tm, 1400 / 1700, places=6)
            self.assertAlmostEqual(tl, 2.5)
            self.assertAlmostEqual(cr, 200.0)  # 一定冷却 200 K/s（secant と一致）
            m = json.load(open(rec))["measured"]
            self.assertEqual((m["points"], m["converted"], m["unmelted"]), (2, 1, 1))
            self.assertAlmostEqual(m["cr_max"], 200.0)

    def test_convert_sampling_too_coarse(self):
        # 出力間隔 1 s × 200 K/s / 凝固温度範囲 200 K = 1 > 0.2
        r = run("ca_thermal.py", "convert", "--csv", fx("hist.csv"), "--tliq", "1700", "--tsol", "1500")
        self.assertEqual(r.returncode, 1)
        self.assertIn("超過", r.stderr)

    def test_check(self):
        self.assertEqual(run("ca_thermal.py", "check", "--file", fx("tmtlcr_ok.csv")).returncode, 0)
        r = run("ca_thermal.py", "check", "--file", fx("tmtlcr_bad.csv"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("tm>=tl=1", r.stdout)
        self.assertEqual(run("ca_thermal.py", "check", "--file", fx("nonexistent.csv")).returncode, 2)
        # 閾値上書き（無効点 100% を許容）
        r = run("ca_thermal.py", "--threshold", "V1.temp_invalid_fraction_max=1", "check", "--file", fx("tmtlcr_bad.csv"))
        self.assertEqual(r.returncode, 0)

    def test_cfl(self):
        args = ["cfl", "--vmax", "1", "--cell-size", "1", "--dt", "0.4"]
        self.assertEqual(run("ca_thermal.py", *args).returncode, 0)
        self.assertEqual(run("ca_thermal.py", "--threshold", "V1.cfl_max=0.3", *args).returncode, 1)
        # V = 2ΔT³ + 0 + 0 + 1 at ΔT=1 -> 3
        r = run("ca_thermal.py", "cfl", "--coef", "2", "0", "0", "1", "--dT", "1", "--cell-size", "1", "--dt", "0.1")
        self.assertIn("V = 3", r.stdout)

    def test_sha256(self):
        r = run("ca_thermal.py", "sha256", fx("grains_a.txt"))
        import hashlib
        self.assertEqual(r.stdout.strip(), hashlib.sha256(open(fx("grains_a.txt"), "rb").read()).hexdigest())


class GrainsTest(unittest.TestCase):
    def j(self, *args):
        r = run("ca_grains.py", *args, "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_hand_count(self):
        o = self.j(fx("grains_a.txt"))["results"][0]
        self.assertEqual(o["n_grains"], 3)  # ID 1,2,3（0 は除外）
        d = [2 * math.sqrt(4 / math.pi)] * 2 + [2 * math.sqrt(6 / math.pi)]
        self.assertAlmostEqual(o["mean_diameter_cells"], sum(d) / 3)
        self.assertAlmostEqual(o["mean_cells_per_grain"], 14 / 3)

    def test_aspect_ratio_rectangles(self):
        o = self.j(fx("grains_rect.txt"), "--exclude", "--equiaxed-ar", "1.5")["results"][0]
        self.assertEqual(o["n_grains"], 2)
        self.assertAlmostEqual(o["mean_aspect_ratio"], 1.5, places=6)  # 4x2 → 2, 2x2 → 1
        self.assertAlmostEqual(o["equiaxed_fraction"], 4 / 12)
        self.assertAlmostEqual(o["mean_grain_area"], 6.0)

    def test_cell_size_and_drop_border(self):
        o = self.j(fx("grains_a.txt"), "--cell-size", "2")["results"][0]
        self.assertAlmostEqual(o["mean_diameter"], 2 * o["mean_diameter_cells"])
        self.assertAlmostEqual(o["mean_grain_area"], 4 * 14 / 3)
        r = run("ca_grains.py", fx("grains_rect.txt"), "--exclude", "--drop-border")
        self.assertEqual(r.returncode, 2)  # 全粒が境界に接する

    def test_multi_file_and_check(self):
        o = self.j(fx("grains_a.txt"), fx("grains_full.txt"))
        self.assertEqual(o["across"]["n"], 2)
        r = run("ca_grains.py", fx("grains_a.txt"), "--check")
        self.assertEqual(r.returncode, 1)  # 粒数 3 < V4.grains_min
        r = run("ca_grains.py", fx("grains_a.txt"), "--check", "--threshold", "V4.grains_min=3",
                "--threshold", "V2.min_cells_per_diameter=2")
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_bad_input(self):
        self.assertEqual(run("ca_grains.py", fx("nonexistent")).returncode, 2)


class PhysGuardTest(unittest.TestCase):
    def g(self, *args):
        return run("ca_guard.py", *args)

    def test_solidified(self):
        self.assertEqual(self.g("solidified", fx("grains_full.txt")).returncode, 0)
        r = self.g("solidified", fx("grains_unsolid.txt"))
        self.assertEqual(r.returncode, 1)
        self.assertTrue(r.stdout.strip())
        self.assertEqual(self.g("solidified", fx("nonexistent.txt")).returncode, 2)

    def test_cet(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "cet.json")
            prm = {"n0": 1e15, "dtn": 0, "dtc": 10}  # G_eq = 6.17e5, G_col ~ 2.88e6
            pts = [{"G": 5e6, "R": 0.01, "observed": "columnar"}, {"G": 1e5, "R": 0.01, "observed": "equiaxed"}]
            json.dump({"params": prm, "points": pts}, open(f, "w"))
            self.assertEqual(self.g("cet", f).returncode, 0)
            pts[1]["observed"] = "columnar"  # G が小さいのに柱状 → 正反対
            json.dump({"params": prm, "points": pts}, open(f, "w"))
            self.assertEqual(self.g("cet", f).returncode, 1)

    def test_orientation(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "o.txt")
            open(f, "w").write("\n".join(str(i % 10) for i in range(100)))
            self.assertEqual(self.g("orientation", f).returncode, 0)
            open(f, "w").write("\n".join("1" for _ in range(100)))
            self.assertEqual(self.g("orientation", f).returncode, 1)

    def test_epitaxy(self):
        with tempfile.TemporaryDirectory() as d:
            init, fin = os.path.join(d, "i.txt"), os.path.join(d, "f.txt")
            open(init, "w").write("1 1 2 2\n1 1 2 2\n0 0 0 0\n0 0 0 0\n")   # 行 0-1 が基板
            open(fin, "w").write("1 1 2 2\n1 1 2 2\n1 1 2 2\n1 1 2 2\n")    # 行 2 は基板を継承
            self.assertEqual(self.g("epitaxy", fin, "--initial", init, "--interface-row", "2").returncode, 0)
            open(fin, "w").write("1 1 2 2\n1 1 2 2\n7 7 8 8\n7 7 8 8\n")    # 新しい粒
            r = self.g("epitaxy", fin, "--initial", init, "--interface-row", "2")
            self.assertEqual(r.returncode, 1)
            self.assertTrue(r.stdout.strip())

    def test_grains_csv(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "s.csv")
            self.assertEqual(run("ca_grains.py", fx("grains_a.txt"), "--csv", f).returncode, 0)
            head = open(f).readline().strip().split(",")
            self.assertIn("mean_diameter_cells", head)
            self.assertIn("mean_aspect_ratio", head)


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.exp = self.tmp.name
        self.job = os.path.join(self.exp, "jobs", "j01")
        os.makedirs(self.job)
        os.makedirs(os.path.join(self.exp, "shared"))
        self.src = os.path.join(self.exp, "shared", "up.csv")
        open(self.src, "w").write("a,b\n1,2\n")
        h = run("ca_thermal.py", "sha256", self.src).stdout.strip()
        self.rec = {"source": {"depends_on_exp": "exp_cfd", "path": self.src, "sha256": h},
                    "frame": {"origin": "0,0,0", "axes": "x=scan", "length_unit": "m", "time_unit": "s", "time_origin": "t0"},
                    "interpolation": {"space": "linear", "time": "linear"},
                    "remelt": {"policy": "", "note": ""},
                    "measured": {"output_interval_max": 0.001, "cr_max": 1000.0, "freezing_range": 200.0,
                                 "points": 100, "unfinished": 0, "multi_cycle_points": 0, "cycles_max": 1}}
        self.write()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self):
        with open(os.path.join(self.job, "thermal_transfer.json"), "w") as f:
            json.dump(self.rec, f)

    def g(self, rule, d=None):
        return run("ca_guard.py", rule, d or self.job)

    def test_all_pass(self):
        for rule in ("interval", "crossing", "remelt", "provenance", "frame", "interpolation"):
            r = self.g(rule)
            self.assertEqual(r.returncode, 0, (rule, r.stdout))
            self.assertTrue(r.stdout.strip())

    def test_interval(self):
        self.rec["measured"]["output_interval_max"] = 1.0  # 1000*1/200 = 5
        self.write()
        self.assertEqual(self.g("interval").returncode, 1)

    def test_crossing(self):
        self.rec["measured"]["unfinished"] = 5
        self.write()
        self.assertEqual(self.g("crossing").returncode, 1)

    def test_remelt(self):
        self.rec["measured"]["multi_cycle_points"] = 3
        self.write()
        self.assertEqual(self.g("remelt").returncode, 1)
        self.rec["remelt"] = {"policy": "last", "note": "最後の凝固のみ。基板は引き継がない"}
        self.write()
        self.assertEqual(self.g("remelt").returncode, 0)

    def test_provenance_hash_mismatch(self):
        open(self.src, "a").write("3,4\n")
        r = self.g("provenance")
        self.assertEqual(r.returncode, 1)
        self.assertIn("不一致", r.stdout)

    def test_frame_missing(self):
        self.rec["frame"]["time_origin"] = ""
        self.write()
        self.assertEqual(self.g("frame").returncode, 1)

    def test_no_record_is_unknown(self):
        os.remove(os.path.join(self.job, "thermal_transfer.json"))
        r = self.g("interval")
        self.assertEqual(r.returncode, 2)
        self.assertTrue(r.stdout.strip())

    def test_depends(self):
        md = os.path.join(self.exp, "metadata.yaml")
        open(md, "w").write("design:\n  depends_on: []\nsystem:\n  temperature_source:\n    type: external\n    depends_on_exp: null\n")
        self.assertEqual(self.g("depends", self.exp).returncode, 1)
        open(md, "w").write("design:\n  depends_on: [exp_cfd]\nsystem:\n  temperature_source:\n    type: external\n    depends_on_exp: exp_cfd\n")
        self.assertEqual(self.g("depends", self.exp).returncode, 0)
        open(md, "w").write("system:\n  temperature_source:\n    type: analytic\n")
        self.assertEqual(self.g("depends", self.exp).returncode, 0)


if __name__ == "__main__":
    unittest.main()

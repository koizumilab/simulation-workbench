import math
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import ROOT, load_json, read_text, run_type_script, write_text  # noqa: E402

FX = os.path.join(ROOT, "tests", "fixtures", "cfd")
F3 = ["--code", "flow3d",
      "--pattern", r"step_line=STEP cycle=(?P<cycle>\d+) t=(?P<time>\S+) dt=(?P<dt>\S+)",
      "--pattern", "complete=SYNTH run complete",
      "--pattern", "pressure_nonconv=SYNTH pressure iteration not converged",
      "--pattern", "dt_limit.stability=dt limited by stability"]


def run(script, *args):
    return run_type_script("cfd", script, args)


def make_run(root, exit_status=None, pbs=None, metadata=None, files=None):
    """exp/jobs/j/runs/1 を作って run_dir を返す。"""
    rd = os.path.join(root, "jobs", "j", "runs", "1")
    os.makedirs(rd)
    if exit_status is not None:
        write_text(os.path.join(root, "jobs", "j", "job.yaml"), f"runs:\n  - run: 1\n    exit_status: {exit_status}\n")
    if pbs:
        write_text(os.path.join(rd, "pbs.log"), pbs)
    if metadata:
        write_text(os.path.join(root, "metadata.yaml"), metadata)
    for n, txt in (files or {}).items():
        write_text(os.path.join(rd, n), txt)
    return rd


class CheckTest(unittest.TestCase):
    def test_openfoam_steady_pass(self):
        r = run("cfd_check.py", os.path.join(FX, "run_ok"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("V0: {verdict: pass", r.stdout)
        self.assertIn("V1: {verdict: pass", r.stdout)
        self.assertIn("4.0桁", r.stdout)
        self.assertIn("3.3桁", r.stdout)
        self.assertIn("V1.residual_decline_min=3 桁[default]", r.stdout)

    def test_decline_threshold_override_and_failure(self):
        with tempfile.TemporaryDirectory() as d:
            src = read_text(os.path.join(FX, "run_ok", "log.simpleFoam"))
            write_text(os.path.join(d, "log.simpleFoam"), src.replace("SIMPLE solution converged in 5 iterations", ""))
            self.assertEqual(run("cfd_check.py", d).returncode, 0)
            r = run("cfd_check.py", d, "--threshold", "V1.residual_decline_min=4", "--threshold", "V1.residual_final_max=1e-6")
            self.assertEqual(r.returncode, 1)
            self.assertIn("V1: {verdict: fail", r.stdout)
            self.assertIn("category: numerical", r.stdout)
            self.assertIn("subcategory: nonconvergence", r.stdout)
            self.assertIn("[cli]", r.stdout)

    def test_metadata_threshold_override(self):
        with tempfile.TemporaryDirectory() as d:
            src = read_text(os.path.join(FX, "run_ok", "log.simpleFoam")).replace("SIMPLE solution converged in 5 iterations", "")
            rd = make_run(d, files={"log.simpleFoam": src},
                          metadata="verification:\n  thresholds:\n    V1.residual_decline_min: 4\n    V1.residual_final_max: 1.0e-6\n")
            r = run("cfd_check.py", rd)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("[metadata]", r.stdout)

    def test_fpe_fails_v0(self):
        r = run("cfd_check.py", os.path.join(FX, "run_fpe"), "--threshold", "V1.cfl_max=1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("V0: {verdict: fail", r.stdout)
        self.assertIn("Floating point exception", r.stdout)
        self.assertIn("V1: {verdict: fail", r.stdout)
        self.assertIn("category: numerical", r.stdout)
        self.assertIn("subcategory: divergence", r.stdout)

    def test_fluent(self):
        r = run("cfd_check.py", os.path.join(FX, "run_fluent"))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("continuity:1.0e+00->6.3e-04(3.2桁)", r.stdout)

    def test_pbs_timeout_takes_priority(self):
        with tempfile.TemporaryDirectory() as d:
            src = read_text(os.path.join(FX, "run_ok", "log.simpleFoam"))
            rd = make_run(d, 271, "PBS: job killed: walltime 3612 exceeded limit 3600\n", files={"log.simpleFoam": src})
            r = run("cfd_check.py", rd)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("category: resource", r.stdout)
            self.assertIn("subcategory: timeout", r.stdout)
            self.assertIn("action: extend", r.stdout)

    def test_v1_unknown_without_solver_log(self):
        with tempfile.TemporaryDirectory() as d:
            write_text(os.path.join(d, "log.blockMesh"), "Create time\n\nEnd\n")
            r = run("cfd_check.py", d)
            self.assertEqual(r.returncode, 0, r.stdout)
            self.assertIn("V0: {verdict: pass", r.stdout)
            self.assertIn("V1: {verdict: unknown", r.stdout)

    def test_no_log_and_no_dir(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(run("cfd_check.py", d).returncode, 2)
        self.assertEqual(run("cfd_check.py", "/nonexistent/run").returncode, 2)


class Flow3dCheckTest(unittest.TestCase):
    LOG = os.path.join(FX, "run_flow3d", "hd3msg.synth")

    def test_default_patterns_unconfirmed_gives_unknown(self):
        r = run("cfd_check.py", os.path.join(FX, "run_flow3d"), "--code", "flow3d", "--log", self.LOG)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("V0: {verdict: unknown", r.stdout)
        self.assertIn("V1: {verdict: unknown", r.stdout)

    def test_cli_patterns_pass(self):
        r = run("cfd_check.py", os.path.join(FX, "run_flow3d"), "--log", self.LOG, *F3)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("V0: {verdict: pass", r.stdout)
        self.assertIn("V1: {verdict: pass", r.stdout)
        self.assertIn("20 steps", r.stdout)
        self.assertIn("stability=2", r.stdout)         # cycle 7, 14
        self.assertIn("2 行 / 20 steps (10.0%)", r.stdout)

    def test_patterns_file_and_threshold(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            pf = os.path.join(d, "p.json")
            write_text(pf, json.dumps({"flow3d": {"step_line": r"STEP cycle=(?P<cycle>\d+) t=(?P<time>\S+) dt=(?P<dt>\S+)",
                                  "complete": ["SYNTH run complete"], "pressure_nonconv": ["not converged"]}}))
            args = [os.path.join(FX, "run_flow3d"), "--log", self.LOG, "--code", "flow3d", "--patterns-file", pf]
            self.assertEqual(run("cfd_check.py", *args).returncode, 0)     # 2/20 = 10% は上限ちょうど
            r = run("cfd_check.py", *args, "--threshold", "V1.pressure_nonconv_frac=0.05")
            self.assertEqual(r.returncode, 1)
            self.assertIn("subcategory: nonconvergence", r.stdout)

    def test_dt_collapse(self):
        with tempfile.TemporaryDirectory() as d:
            rows = [f"STEP cycle={i} t={i * 1e-3:.6e} dt={1e-3 * (0.5 ** i):.6e}" for i in range(1, 15)]
            p = os.path.join(d, "hd3msg.x")
            write_text(p, "\n".join(rows) + "\nSYNTH run complete\n")
            r = run("cfd_check.py", d, "--log", p, *F3)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("dt 崩壊", r.stdout)
            self.assertIn("subcategory: instability", r.stdout)

    def test_missing_complete_and_fatal_and_nan(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "hd3msg.x")
            write_text(p, "STEP cycle=1 t=1e-3 dt=1e-3\n")
            r = run("cfd_check.py", d, "--log", p, *F3)
            self.assertEqual(r.returncode, 1)
            self.assertIn("V0: {verdict: fail", r.stdout)
            write_text(p, "STEP cycle=1 t=1e-3 dt=1e-3\nFatal error: something\n")
            r = run("cfd_check.py", d, "--log", p, *F3)
            self.assertIn("category: software", r.stdout)
            write_text(p, "STEP cycle=1 t=1e-3 dt=1e-3\nT = NaN\n")
            r = run("cfd_check.py", d, "--log", p, *F3)
            self.assertIn("subcategory: nan", r.stdout)

    def test_bad_pattern_is_exit2(self):
        r = run("cfd_check.py", os.path.join(FX, "run_flow3d"), "--log", self.LOG, "--code", "flow3d", "--pattern", "complete=(")
        self.assertEqual(r.returncode, 2)
        r = run("cfd_check.py", os.path.join(FX, "run_flow3d"), "--log", self.LOG, "--code", "flow3d", "--pattern", "step_line=abc")
        self.assertEqual(r.returncode, 2)


class YplusTest(unittest.TestCase):
    def test_flat_plate(self):
        U, L, nu = 10.0, 1.0, 1.5e-5
        Re = U * L / nu
        cf = 0.026 * Re ** (-1 / 7)
        ut = U * math.sqrt(cf / 2)
        dy = 2 * nu / ut
        self.assertAlmostEqual(dy, 6.859e-5, delta=2e-8)
        r = run("cfd_yplus.py", "--U", "10", "--L", "1", "--nu", "1.5e-5", "--yplus", "1")
        self.assertIn(f"Δy={dy:.5g} m", r.stdout)
        r = run("cfd_yplus.py", "--U", "10", "--L", "1", "--nu", "1.5e-5", "--dy", str(dy))
        self.assertIn("y+ ≈ 1", r.stdout)

    def test_rho_mu(self):
        self.assertEqual(run("cfd_yplus.py", "--U", "10", "--L", "1", "--rho", "1.0", "--mu", "1.5e-5").returncode, 0)

    def test_turb(self):
        r = run("cfd_turb.py", "--U", "10", "--I", "0.05", "--l", "0.01", "--nu", "1.5e-5", "--L", "1")
        self.assertIn("k=0.375", r.stdout)
        eps = 0.09 ** 0.75 * 0.375 ** 1.5 / 0.01
        self.assertIn(f"epsilon={eps:.6g}", r.stdout)
        self.assertIn(f"omega={eps / (0.09 * 0.375):.6g}", r.stdout)
        self.assertIn("Re=666667", r.stdout)


class GridTest(unittest.TestCase):
    def test_ratio_and_gci_command(self):
        r = run("cfd_grid.py", "--cells", "125000", "1000000", "8000000", "--dim", "3", "--phi", "3.0", "2.9", "2.88")
        self.assertIn("2.000", r.stdout)
        self.assertIn("simwb.py gci --phi 2.88 2.9 3", r.stdout)
        self.assertNotIn("警告", r.stdout)

    def test_warn_small_r(self):
        self.assertIn("警告", run("cfd_grid.py", "--cells", "1000", "1200", "--dim", "3").stdout)


class SeriesTest(unittest.TestCase):
    F = os.path.join(FX, "series", "coefficient.dat")

    def test_list_and_extract(self):
        r = run("cfd_extract.py", self.F, "--list")
        self.assertIn("2\tCd", r.stdout)
        self.assertIn("4\tCl(f)", r.stdout)
        r = run("cfd_extract.py", self.F, "--col", "Cd", "--tmin", "19.9")
        lines = r.stdout.strip().splitlines()
        self.assertEqual(lines[0], "Time,Cd")
        self.assertEqual(len(lines), 3)

    def test_na_residuals(self):
        self.assertIn("1.0,1.0,", run("cfd_extract.py", os.path.join(FX, "series", "residuals.dat")).stdout)

    def test_csv_feeds_blockavg(self):
        import subprocess, sys
        simwb = os.path.join(ROOT, "core", "scripts", "simwb.py")
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "cd.csv")
            run("cfd_extract.py", self.F, "--col", "Cd", "-o", out)
            r = subprocess.run([sys.executable, simwb, "blockavg", out, "--col", "1"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("mean=", r.stdout)

    def test_steady_exact(self):
        # x_i = 2 + 0.01 i, 末尾 20% (i=80..99): p2p=0.19, drift=0.19
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "m.dat")
            write_text(p, "# Time v\n" + "".join(f"{i} {2 + 0.01 * i}\n" for i in range(100)))
            r = run("cfd_steady.py", p, "--col", "v", "--tol", "1.0")      # limit 0.1 < 0.19
            self.assertEqual(r.returncode, 1)
            self.assertIn("p2p=0.19", r.stdout)
            self.assertIn("mean=2.895", r.stdout)
            self.assertEqual(run("cfd_steady.py", p, "--col", "v", "--tol", "2.0").returncode, 0)
            self.assertEqual(run("cfd_steady.py", p, "--col", "v", "--tol", "0.02", "--rel").returncode, 1)
            r = run("cfd_steady.py", p, "--col", "v", "--tol", "1.0", "--threshold", "V1.monitor_steady_factor=0.2")
            self.assertEqual(r.returncode, 0, r.stdout)         # limit 0.2 >= 0.19

    def test_steady_converged_series(self):
        self.assertEqual(run("cfd_steady.py", self.F, "--col", "Cd", "--tol", "0.001", "--tmin", "0").returncode, 0)

    def test_strouhal(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "cl.dat")
            write_text(p, "# Time Cl\n" + "".join(
                f"{i * 0.01:g} {math.sin(2 * math.pi * 2.0 * i * 0.01)}\n" for i in range(2000)))
            r = run("cfd_strouhal.py", p, "--col", "Cl", "--L", "1", "--U", "10")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertAlmostEqual(float(r.stdout.split("f=")[1].split()[0]), 2.0, delta=0.02)
            self.assertAlmostEqual(float(r.stdout.split("St=")[1].split()[0]), 0.2, delta=0.002)


class BalanceMeshTest(unittest.TestCase):
    def test_balance(self):
        a, b = os.path.join(FX, "series", "in.dat:1"), os.path.join(FX, "series", "out.dat:sum(phi)")
        r = run("cfd_balance.py", a, b)           # 0.501% > 既定 0.5%
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("imbalance=0.501%", r.stdout)
        r = run("cfd_balance.py", a, b, "--threshold", "V5.mass_balance_rel=0.01")
        self.assertEqual(r.returncode, 0)
        r = run("cfd_balance.py", a, b, "--threshold", "V5.mass_balance_rel=0.001")
        self.assertEqual(r.returncode, 1)
        self.assertIn("subcategory: conservation", r.stdout)
        self.assertEqual(run("cfd_balance.py", a, b, "--kind", "energy").returncode, 0)   # 閾値 1%

    def test_checkmesh(self):
        f = os.path.join(FX, "mesh", "log.checkMesh")
        r = run("cfd_mesh.py", f)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("non-orthogonality max=52.3", r.stdout)
        self.assertEqual(run("cfd_mesh.py", f, "--threshold", "V2.mesh_nonorth_max=50").returncode, 1)

    def test_yplus(self):
        f = os.path.join(FX, "mesh", "log.yPlus")
        self.assertEqual(run("cfd_mesh.py", f, "--wall", "lowre", "--threshold", "V5.yplus_lowre_max=3").returncode, 0)
        r = run("cfd_mesh.py", f, "--wall", "lowre", "--threshold", "V5.yplus_lowre_max=2")
        self.assertEqual(r.returncode, 1)
        self.assertIn("y+ cyl", r.stdout)


class ThermalTest(unittest.TestCase):
    @staticmethod
    def hist(path, ncols=1, lag=0.0):
        # 300 K から 500 K/s で t=4 s まで昇温（2300 K）、以後 100 K/s で冷却。dt=0.01 s
        def T(t):
            return 300 + 500 * t if t <= 4 else 2300 - 100 * (t - 4)
        with open(path, "w") as f:
            f.write("# Time T T2\n")
            for i in range(1501):
                t = i * 0.01
                f.write(f"{t:.2f} {T(t):.6f} {T(t - lag) if t >= lag else 300 + 500 * t:.6f}\n")

    def test_crossings_and_rates(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "h.dat")
            self.hist(p)
            r = run("cfd_thermal.py", "history", p, "--col", "T", "--liquidus", "1700", "--solidus", "1600")
            self.assertEqual(r.returncode, 0, r.stderr)
            v = dict(l.split(": ") for l in r.stdout.strip().splitlines())
            self.assertAlmostEqual(float(v["t_melt"]), 2.8, places=4)     # 300+500t=1700
            self.assertAlmostEqual(float(v["t_liq"]), 10.0, places=4)     # 2300-100(t-4)=1700
            self.assertAlmostEqual(float(v["t_sol"]), 11.0, places=4)
            self.assertAlmostEqual(float(v["cr_liq"]), 100.0, places=3)
            self.assertAlmostEqual(float(v["cr_mean"]), 100.0, places=3)
            self.assertAlmostEqual(float(v["T_peak"]), 2300.0, places=3)

    def test_G_R_from_rate_and_two_probe(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "h.dat")
            self.hist(p, lag=0.5)         # 点 2 は 0.5 s 遅れて冷える
            r = run("cfd_thermal.py", "history", p, "--col", "T", "--liquidus", "1700", "--solidus", "1600", "--R", "0.02")
            v = dict(l.split(": ") for l in r.stdout.strip().splitlines())
            self.assertAlmostEqual(float(v["G"]), 5000.0, places=2)       # 100/0.02
            self.assertAlmostEqual(float(v["G_times_R"]), 100.0, places=3)
            r = run("cfd_thermal.py", "history", p, "--col", "T", "--col2", "T2", "--dist", "1e-3",
                    "--liquidus", "1700", "--solidus", "1600")
            v = dict(l.split(": ") for l in r.stdout.strip().splitlines())
            self.assertAlmostEqual(float(v["R"]), 1e-3 / 0.5, places=6)   # d/τ
            self.assertAlmostEqual(float(v["G"]), 100 * 0.5 / 1e-3, delta=1.0)   # cτ/d = 5e4 K/m
            self.assertAlmostEqual(float(v["G_times_R"]), 100.0, delta=0.01)

    def test_exaca_row(self):
        with tempfile.TemporaryDirectory() as d:
            p, o = os.path.join(d, "h.dat"), os.path.join(d, "e.csv")
            self.hist(p)
            for xyz in (("0", "0", "0"), ("1e-5", "0", "0")):
                run("cfd_thermal.py", "history", p, "--col", "T", "--liquidus", "1700", "--solidus", "1600",
                    "--xyz", *xyz, "--exaca-out", o)
            rows = read_text(o).strip().splitlines()
            self.assertEqual(rows[0], "x,y,z,tm,tl,cr")
            self.assertEqual(len(rows), 3)
            self.assertTrue(rows[1].startswith("0,0,0,2.8"))

    def test_numbers(self):
        r = run("cfd_thermal.py", "numbers", "--rho", "1000", "--cp", "4000", "--k", "0.5", "--mu", "1e-3",
                "--U", "0.1", "--L", "0.1", "--beta", "2e-4", "--dT", "10", "--dsigma_dT=-1e-4", "--Lf", "3.3e5")
        self.assertEqual(r.returncode, 0, r.stderr)
        alpha = 0.5 / 4e6
        pr = 1e-3 * 4000 / 0.5
        self.assertIn(f"alpha={alpha:.6g}", r.stdout)
        self.assertIn(f"Pr={pr:.6g}", r.stdout)
        self.assertIn(f"Pe={0.1 * 0.1 / alpha:.6g}", r.stdout)
        ra = 9.80665 * 2e-4 * 10 * 1e-3 / (1e-6 * alpha)
        self.assertIn(f"Ra={ra:.6g}", r.stdout)
        self.assertIn(f"Ste={4000 * 10 / 3.3e5:.6g}", r.stdout)
        self.assertIn(f"Ma={1e-4 * 10 * 0.1 / (1e-3 * alpha):.6g}", r.stdout)

    def test_diffusion_number_verdict(self):
        # alpha=1: Fo = dt/dx^2 = 0.1/0.25=... dx=0.5, dt=0.04 -> Fo=0.16 <= 0.5/3
        base = ["numbers", "--rho", "1", "--cp", "1", "--k", "1", "--dx", "0.5"]
        r = run("cfd_thermal.py", *base, "--dt", "0.04")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("Fo=0.16", r.stdout)
        r = run("cfd_thermal.py", *base, "--dt", "0.05")      # Fo=0.2 > 1/6
        self.assertEqual(r.returncode, 1)
        self.assertIn("subcategory: instability", r.stdout)
        self.assertEqual(run("cfd_thermal.py", *base, "--dt", "0.05", "--dim", "1").returncode, 0)   # 0.2 <= 0.5
        self.assertEqual(run("cfd_thermal.py", *base, "--dt", "0.05", "--threshold", "V1.diffusion_number_max=0.75").returncode, 0)


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.exp = self.td.name
        os.makedirs(os.path.join(self.exp, "jobs", "j", "runs", "1", "thermal"))
        self.rd = os.path.join(self.exp, "jobs", "j", "runs", "1")
        self.jd = os.path.join(self.exp, "jobs", "j")
        with open(os.path.join(self.exp, "metadata.yaml"), "w") as f:
            f.write("system:\n  fluid:\n    rho: 1\n    cp: 1\n    k: 1\n    liquidus: 1700\n    solidus: 1600\n"
                    "  turbulence:\n    wall_treatment: low-Re\n"
                    "verification:\n  exp_level:\n    V2: {verdict: pass, evidence: x}\n")

    def tearDown(self):
        self.td.cleanup()

    def hist(self, name="p1.csv", dt=0.01):
        # ThermalTest と同じ履歴（100 K/s の冷却）。dt=0.01 s → 液相線→固相線の 1 s に約 100 点
        p = os.path.join(self.rd, "thermal", name)
        with open(p, "w") as f:
            f.write("time,T\n")
            n = int(15 / dt)
            for i in range(n + 1):
                t = i * dt
                f.write(f"{t:.4f},{300 + 500 * t if t <= 4 else 2300 - 100 * (t - 4):.6f}\n")

    def test_output_interval(self):
        self.hist()
        r = run("cfd_guard.py", "output-interval", self.rd)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("凝固区間 1s に 101 点", r.stdout)
        self.hist(dt=0.2)                                  # 1 s に約 5 点
        r = run("cfd_guard.py", "output-interval", self.rd)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(run("cfd_guard.py", "output-interval", self.rd, "--threshold", "V5.thermal_output_samples_min=4").returncode, 0)

    def test_no_history_or_properties_is_exit2(self):
        self.assertEqual(run("cfd_guard.py", "output-interval", self.rd).returncode, 2)
        self.hist()
        os.remove(os.path.join(self.exp, "metadata.yaml"))
        self.assertEqual(run("cfd_guard.py", "output-interval", self.rd).returncode, 2)
        self.assertEqual(run("cfd_guard.py", "output-interval", self.rd, "--liquidus", "1700", "--solidus", "1600").returncode, 0)

    def test_full_history(self):
        self.hist()
        self.assertEqual(run("cfd_guard.py", "full-history", self.rd).returncode, 0)
        with open(os.path.join(self.jd, "job.yaml"), "w") as f:
            f.write("params:\n  passes: 3\n")
        r = run("cfd_guard.py", "full-history", self.rd)
        self.assertEqual(r.returncode, 1)
        self.assertIn("溶融回数 1 < passes 3", r.stdout)
        os.remove(os.path.join(self.jd, "job.yaml"))
        with open(os.path.join(self.rd, "thermal", "p1.csv"), "w") as f:      # 途中で切れた履歴（t=8 s で 1900 K）
            f.write("time,T\n" + "".join(f"{i * 0.1:.1f},{300 + 500 * i * 0.1 if i * 0.1 <= 4 else 2300 - 100 * (i * 0.1 - 4)}\n" for i in range(81)))
        r = run("cfd_guard.py", "full-history", self.rd)
        self.assertEqual(r.returncode, 1)
        self.assertIn("凝固完了前", r.stdout)

    def test_thermal_meta(self):
        self.hist()
        self.assertEqual(run("cfd_guard.py", "thermal-meta", self.rd).returncode, 1)
        p = os.path.join(self.rd, "thermal", "meta.yaml")
        keys = ["coordinate_system", "time_origin", "time_unit", "temperature_unit", "length_unit", "properties_ref"]
        with open(p, "w") as f:
            f.write("".join(f"{k}: v\n" for k in keys[:-1]) + "properties_ref:\n")
        r = run("cfd_guard.py", "thermal-meta", self.rd)
        self.assertEqual(r.returncode, 1)
        self.assertIn("未記入 properties_ref", r.stdout)
        with open(p, "a") as f:
            f.write("properties_ref: shared/props.yaml#sha256:abc\n")
        self.assertEqual(run("cfd_guard.py", "thermal-meta", self.rd).returncode, 0)

    def test_diffusion(self):
        with open(os.path.join(self.jd, "job.yaml"), "w") as f:
            f.write("params:\n  dt: 0.04\n  mesh_size: 0.5\n")
        self.assertEqual(run("cfd_guard.py", "diffusion", self.jd).returncode, 0)       # Fo=0.16 <= 1/6
        with open(os.path.join(self.jd, "job.yaml"), "w") as f:
            f.write("params:\n  dt: 0.05\n  mesh_size: 0.5\n")
        self.assertEqual(run("cfd_guard.py", "diffusion", self.jd).returncode, 1)       # 0.2
        self.assertEqual(run("cfd_guard.py", "diffusion", self.jd, "--dim", "1").returncode, 0)
        os.remove(os.path.join(self.jd, "job.yaml"))
        self.assertEqual(run("cfd_guard.py", "diffusion", self.jd).returncode, 2)

    def test_exp_verdict(self):
        self.assertEqual(run("cfd_guard.py", "exp-verdict", self.exp, "--level", "V2").returncode, 0)
        self.assertEqual(run("cfd_guard.py", "exp-verdict", self.exp, "--level", "V3").returncode, 1)

    def test_yplus_auto(self):
        with open(os.path.join(self.rd, "log.yPlus"), "w") as f:
            f.write(read_text(os.path.join(FX, "mesh", "log.yPlus")))
        r = run("cfd_mesh.py", os.path.join(self.rd, "log.yPlus"), "--wall", "auto")   # low-Re → y+<=1 は超過
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(run("cfd_mesh.py", os.path.join(FX, "mesh", "log.yPlus"), "--wall", "auto").returncode, 2)


class GuardrailsFileTest(unittest.TestCase):
    def test_rules_well_formed(self):
        import json
        g = load_json(os.path.join(ROOT, "types", "cfd", "guardrails.json"))
        th = load_json(os.path.join(ROOT, "types", "cfd", "thresholds.json"))
        ids = [r["id"] for r in g["rules"]]
        self.assertEqual(len(ids), len(set(ids)))
        for r in g["rules"]:
            self.assertRegex(r["id"], r"^cfd\.[a-z0-9_]+\.[a-z0-9_]+$")
            self.assertIn(r["gate"], ("design", "input", "check", "analyze"))
            self.assertIn(r["severity"], ("error", "warn"))
            self.assertIn(r.get("scope", "job"), ("exp", "job"))
            self.assertEqual(sum(k in r["check"] for k in ("script", "manual", "builtin")), 1, r["id"])
            if "builtin" in r["check"]:
                c = r["check"]
                self.assertRegex(c["builtin"], r"^phys\.(finite|range|nonneg|sum_to|balance|monotone|regime|plausible)$")
                self.assertTrue(c["file"].startswith(("{run_dir}", "{job_dir}")))
                self.assertTrue(c["columns"])
                for k in ("tol", "min_key", "max_key"):
                    if k in c:
                        self.assertIn(c[k], th, f"{r['id']}: 閾値キー {c[k]} が thresholds.json にない")
            if "script" in r["check"]:
                self.assertTrue(os.path.isfile(os.path.join(ROOT, "types", "cfd", "scripts", r["check"]["script"])))


class DataFilesTest(unittest.TestCase):
    def test_schema_and_thresholds_load(self):
        import json
        import sys
        sys.path.insert(0, os.path.join(ROOT, "core", "scripts"))
        import simcheck
        d = os.path.join(ROOT, "types", "cfd")
        th = load_json(os.path.join(d, "thresholds.json"))
        for k in th:
            if not k.startswith("_"):
                self.assertRegex(k, r"^V[0-7]\.[a-z0-9_]+$")
                self.assertIn("source", th[k])
        sch = load_json(os.path.join(d, "schema.json"))
        ok = {"code": {"name": "flow3d", "version": "2024R1"}, "physics": {"energy": True, "phase_change": True}}
        self.assertEqual(simcheck.validate_schema(ok, sch["system"]), [])
        self.assertTrue(simcheck.validate_schema({"code": {"name": "ansys", "version": "1"}}, sch["system"]))
        self.assertTrue(simcheck.validate_schema({"code": "flow3d"}, sch["system"]))   # 旧形式（文字列）は不適合
        self.assertEqual(simcheck.validate_schema({"laser_power": 200, "scan_speed": 1.0}, sch["params"]), [])
        self.assertTrue(simcheck.validate_schema({"laser_power": -1}, sch["params"]))
        self.assertIn("T_peak", sch["qoi_names"])


if __name__ == "__main__":
    unittest.main()

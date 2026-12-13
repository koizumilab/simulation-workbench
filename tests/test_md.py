import json
import math
import os
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import ROOT, load_json, read_text, run_type_script, write_text  # noqa: E402

FIX = os.path.join(ROOT, "tests", "fixtures", "md")
SIMWB = os.path.join(ROOT, "core", "scripts", "simwb.py")


def run(script, *args):
    return run_type_script("md", script, args)


def write_csv(path, header, rows):
    with open(path, "w") as f:
        f.write(",".join(header) + "\n")
        for r in rows:
            f.write(",".join(repr(x) for x in r) + "\n")


def make_run(d, log_text, pbs_log=None, exit_status=None, name="log.lammps"):
    """jobs/j01/runs/1 を作り run_dir を返す（job.yaml に exit_status を書く）。"""
    job = os.path.join(d, "experiments", "exp_x", "jobs", "j01")
    rd = os.path.join(job, "runs", "1")
    os.makedirs(rd)
    es = "null" if exit_status is None else exit_status
    Path(job, "job.yaml").write_text(f"id: j01\nruns:\n  - run: 1\n    exit_status: {es}\n")
    Path(rd, name).write_text(log_text)
    if pbs_log is not None:
        Path(rd, "pbs.log").write_text(pbs_log)
    return rd


OK_LOG = ("LAMMPS (29 Aug 2024)\nStep Temp\n0 300\n100 301\nLoop time of 1 on 1 procs for 100 steps\n"
          "Total wall time: 0:00:01\n")


def failure_of(out):
    """stdout の failure: ブロックを dict に。"""
    d = {}
    if "failure:" not in out:
        return d
    for line in out.split("failure:", 1)[1].splitlines()[1:]:
        k, _, v = line.strip().partition(": ")
        d[k] = v.strip('"')
    return d


class CheckTest(unittest.TestCase):
    def test_lammps_ok(self):
        r = run("md_check.py", os.path.join(FIX, "lammps_ok"), "--expect-step", "200")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("V0: {verdict: pass", r.stdout)
        self.assertIn("V1: {verdict: pass", r.stdout)
        self.assertIn("V1.kspace_rel_force_accuracy_max=0.0001[default]", r.stdout)
        self.assertIn("WARNING:", r.stdout)
        self.assertNotIn("failure:", r.stdout)

    def test_lammps_expect_step_fail(self):
        r = run("md_check.py", os.path.join(FIX, "lammps_ok"), "--expect-step", "1000")
        self.assertEqual(r.returncode, 1)
        self.assertIn("V0: {verdict: fail", r.stdout)
        f = failure_of(r.stdout)
        self.assertEqual((f["category"], f["action"]), ("unknown", "report"))

    def test_lammps_bad_failure_block(self):
        r = run("md_check.py", os.path.join(FIX, "lammps_bad"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("V0: {verdict: fail", r.stdout)
        self.assertIn("V1: {verdict: fail", r.stdout)
        self.assertIn("Lost atoms", r.stdout)
        self.assertIn("max iterations", r.stdout)
        f = failure_of(r.stdout)
        self.assertEqual((f["category"], f["subcategory"], f["action"]), ("numerical", "instability", "fix-input"))
        self.assertIn("log.lammps:", f["evidence"])
        self.assertIn("Lost atoms", f["evidence"])

    def test_gromacs_ok(self):
        r = run("md_check.py", os.path.join(FIX, "gromacs_ok"))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("failure:", r.stdout)

    def test_gromacs_bad_pbs_wins(self):
        # pbs.log に walltime 超過 → resource/timeout が numerical（LINCS）より上流
        r = run("md_check.py", os.path.join(FIX, "gromacs_bad"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("LINCS WARNING", r.stdout)
        self.assertIn("pbs.log", r.stdout)
        f = failure_of(r.stdout)
        self.assertEqual((f["category"], f["subcategory"], f["action"]), ("resource", "timeout", "extend"))

    def test_gromacs_app_failures(self):
        cases = [
            ("GROMACS\nStarted mdrun\nSegmentation fault\n", ("software", "crash")),
            ("GROMACS\nStarted mdrun\nStep 5\nParticles moved more than 1 nm\n".replace("Particles", "particles"),
             ("numerical", "instability")),
            ("GROMACS\nStarted mdrun\nStep 100, time 0.2 (ps)  LINCS WARNING\nFinished mdrun on rank 0\n",
             ("numerical", "instability")),
        ]
        for text, (cat, sub) in cases:
            with tempfile.TemporaryDirectory() as d:
                rd = make_run(d, text, exit_status=1, name="md.log")
                f = failure_of(run("md_check.py", rd).stdout)
                self.assertEqual((f.get("category"), f.get("subcategory")), (cat, sub), text)

    def test_lammps_app_failures(self):
        cases = [
            ("LAMMPS (1 Jan 2025)\nERROR: Cannot open file x.data: No such file or directory\n", ("input", "missing_file")),
            ("LAMMPS (1 Jan 2025)\nERROR: Unknown command: foo\n", ("input", "syntax")),
            ("LAMMPS (1 Jan 2025)\nERROR: something unexpected\n", ("unknown", None)),
            (OK_LOG.replace("Step Temp\n0 300\n100 301", "Step Temp\n0 300\n100 nan"), ("numerical", "nan")),
        ]
        for text, (cat, sub) in cases:
            with tempfile.TemporaryDirectory() as d:
                rd = make_run(d, text, exit_status=1)
                f = failure_of(run("md_check.py", rd).stdout)
                self.assertEqual(f.get("category"), cat, text)
                if sub:
                    self.assertEqual(f.get("subcategory"), sub, text)

    def test_pbs_layers(self):
        cases = [
            (271, "=>> PBS: job killed: walltime 3612 exceeded limit 3600\n", ("resource", "timeout", "extend")),
            (271, "=>> PBS: job killed: mem 9000000kb exceeded limit 8000000kb\n", ("resource", "memory", "fix-resources")),
            (-1, "", ("scheduler", "launch", "rerun")),
        ]
        for es, log, (cat, sub, act) in cases:
            with tempfile.TemporaryDirectory() as d:
                rd = make_run(d, OK_LOG, pbs_log=log, exit_status=es)   # アプリのログは正常でも PBS 層が優先
                r = run("md_check.py", rd)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn("V0: {verdict: fail", r.stdout)
                f = failure_of(r.stdout)
                self.assertEqual((f["category"], f["subcategory"], f["action"]), (cat, sub, act))

    def test_pbs_exit_status_arg_and_clean_exit(self):
        with tempfile.TemporaryDirectory() as d:
            rd = make_run(d, OK_LOG, pbs_log="=>> PBS: job killed: walltime 3612 exceeded limit 3600\n", exit_status=0)
            self.assertEqual(run("md_check.py", rd).returncode, 0)                       # Exit_status 0 は pbs.log を見ない
            r = run("md_check.py", rd, "--exit-status", "271")                           # 引数が job.yaml より優先
            self.assertEqual(failure_of(r.stdout)["subcategory"], "timeout")

    def test_unknown_v1(self):
        # 終了マーカーのみで V1 の判定対象がない LAMMPS ログ → V1 unknown（fail にしない）
        with tempfile.TemporaryDirectory() as d:
            Path(d, "log.lammps").write_text(OK_LOG)
            r = run("md_check.py", d)
            self.assertEqual(r.returncode, 0, r.stdout)
            self.assertIn("V0: {verdict: pass", r.stdout)
            self.assertIn("V1: {verdict: unknown", r.stdout)

    def test_threshold_override(self):
        base = os.path.join(FIX, "lammps_ok")          # kspace 精度 9.1e-07
        r = run("md_check.py", base, "--threshold", "V1.kspace_rel_force_accuracy_max=1e-8")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("V1: {verdict: fail", r.stdout)
        self.assertIn("V1.kspace_rel_force_accuracy_max=1e-08[cli]", r.stdout)
        f = failure_of(r.stdout)
        self.assertEqual((f["category"], f["subcategory"], f["action"]), ("input", "parameter", "fix-input"))
        # Dangerous builds: lammps_bad は 3。上限を 5 に上げれば dangerous builds 由来の fail は消える
        r = run("md_check.py", os.path.join(FIX, "lammps_bad"), "--threshold", "V1.dangerous_builds_max=5")
        self.assertIn("Dangerous builds 最大=3", r.stdout)
        self.assertNotIn("Dangerous builds 最大=3 >", r.stdout)

    def test_threshold_from_metadata(self):
        with tempfile.TemporaryDirectory() as d:
            rd = make_run(d, OK_LOG + "Dangerous builds = 2\n")
            self.assertEqual(run("md_check.py", rd).returncode, 1)
            Path(d, "experiments", "exp_x", "metadata.yaml").write_text(
                "id: x\nverification:\n  thresholds:\n    V1.dangerous_builds_max: 5\n")
            r = run("md_check.py", rd)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("[metadata]", r.stdout)

    def test_bad_input(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(run("md_check.py", d).returncode, 2)                       # ログなし
        self.assertEqual(run("md_check.py", "/nonexistent-run-dir").returncode, 2)


class ThresholdsSchemaTest(unittest.TestCase):
    def test_files(self):
        th = load_json(os.path.join(ROOT, "types", "md", "thresholds.json"))
        keys = [k for k in th if not k.startswith("_")]
        self.assertTrue(keys)
        for k in keys:
            self.assertRegex(k, r"^V[0-7]\.[a-z0-9_]+$")
            self.assertTrue(th[k].get("source"), k)
        sch = load_json(os.path.join(ROOT, "types", "md", "schema.json"))
        sys.path.insert(0, os.path.join(ROOT, "core", "scripts"))
        import simcheck
        ok = {"forcefield": {"name": "OPLS-AA"}, "code": {"name": "LAMMPS", "version": "unknown"}, "ensemble": "NPT",
              "electrostatics": None, "composition": {"natoms": 1000}}
        self.assertEqual(simcheck.validate_schema(ok, sch["system"]), [])
        self.assertTrue(simcheck.validate_schema({"code": {"name": "LAMMPS"}}, sch["system"]))          # forcefield 欠落
        self.assertTrue(simcheck.validate_schema({**ok, "ensemble": "XYZ"}, sch["system"]))
        self.assertEqual(simcheck.validate_schema({"temperature": 300, "timestep": 1.0, "box": [3, 3, 3], "seed": 1},
                                                  sch["params"]), [])
        self.assertTrue(simcheck.validate_schema({"temperature": -1}, sch["params"]))
        self.assertTrue(sch["qoi_names"])


DATA = """test
3 atoms
2 atom types
1 bond types

Masses

1 1.008 # H
2 15.999 # O

Atoms # full

1 1 1 0.5 0 0 0
2 1 2 -0.5 1 0 0
3 1 1 0.0 2 0 0

Bonds

1 1 1 2
"""
INP = """units real
atom_style full
read_data data.lmp
pair_style lj/cut/coul/long 10.0
pair_coeff 1 1 0.1 3.0
pair_coeff 2 2 0.2 3.5
bond_style harmonic
bond_coeff 1 100 1.0
variable dt index 2.0
timestep ${dt}
"""


def make_job(d, inp=INP, data=DATA, name="in.lmp", extra=None):
    j = os.path.join(d, "job")
    os.makedirs(j, exist_ok=True)
    Path(j, name).write_text(inp)
    if data is not None:
        Path(j, "data.lmp").write_text(data)
    for k, v in (extra or {}).items():
        Path(j, k).write_text(v)
    return j


def guard(sub, d, *a):
    return run_type_script("md", "md_guard.py", [sub, d, *a])


SETFL = "c1\nc2\nc3\n2 Al Fe\n2 0.1 2 0.1 5.0\n13 26.98 4.05 fcc\n1 2 3 4\n26 55.85 2.87 bcc\n1 2 3 4\n"
EAM_DATA = ("t\n2 atoms\n2 atom types\n\nMasses\n\n1 {m1} # Al\n2 {m2} # Fe\n\nAtoms # atomic\n\n1 1 0 0 0\n2 2 1 1 1\n")
EAM_IN = "units metal\natom_style atomic\nread_data data.lmp\npair_style eam/alloy\npair_coeff * * AlFe.eam.alloy {el}\n"


class FfcheckTest(unittest.TestCase):
    def ff(self, d, **kw):
        j = make_job(d, **kw)
        return run_type_script("md", "md_ffcheck.py", [os.path.join(j, "in.lmp")])

    def test_ok_with_mixing(self):
        with tempfile.TemporaryDirectory() as d:
            r = self.ff(d)
            self.assertEqual(r.returncode, 0, r.stdout)
            self.assertTrue(r.stdout.startswith("pass:"), r.stdout)
            self.assertNotIn("verification:", r.stdout)
            self.assertIn("混合則", r.stdout)

    def test_missing_pair_and_bond(self):
        with tempfile.TemporaryDirectory() as d:
            r = self.ff(d, inp=INP.replace("pair_coeff 2 2 0.2 3.5\n", "").replace("bond_coeff 1 100 1.0\n", ""))
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("fail [input/parameter]", r.stdout)
            self.assertIn("2-2", r.stdout)
            self.assertIn("bond", r.stdout)

    def test_non_mixing_style_needs_all_pairs(self):
        with tempfile.TemporaryDirectory() as d:
            r = self.ff(d, inp=INP.replace("lj/cut/coul/long 10.0", "morse 10.0"))
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("1-2", r.stdout)

    def test_eam_setfl(self):
        with tempfile.TemporaryDirectory() as d:
            mk = lambda m1, m2, el: self.ff(d, inp=EAM_IN.format(el=el), data=EAM_DATA.format(m1=m1, m2=m2),
                                            extra={"AlFe.eam.alloy": SETFL})
            r = mk("26.98", "55.85", "Al Fe")
            self.assertEqual(r.returncode, 0, r.stdout)
            r = mk("55.85", "26.98", "Al Fe")                     # 質量の取り違え
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("質量", r.stdout)
        with tempfile.TemporaryDirectory() as d:
            r = self.ff(d, inp=EAM_IN.format(el="Al Cu"), data=EAM_DATA.format(m1="26.98", m2="55.85"),
                        extra={"AlFe.eam.alloy": SETFL})
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("Cu", r.stdout)
        with tempfile.TemporaryDirectory() as d:                 # 元素のコメントと対応が逆
            r = self.ff(d, inp=EAM_IN.format(el="Fe Al"), data=EAM_DATA.format(m1="55.85", m2="26.98"),
                        extra={"AlFe.eam.alloy": SETFL})
            self.assertEqual(r.returncode, 1, r.stdout)

    def test_missing_potential_file(self):
        with tempfile.TemporaryDirectory() as d:
            r = self.ff(d, inp=EAM_IN.format(el="Al Fe"), data=EAM_DATA.format(m1="26.98", m2="55.85"))
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("fail [input/missing_file]", r.stdout)

    def test_tersoff_triples(self):
        ent = "Si Si Si " + " ".join(["1"] * 14) + "\n"
        inp = "units metal\natom_style atomic\nread_data data.lmp\npair_style tersoff\npair_coeff * * SiC.tersoff Si C\n"
        data = "t\n2 atoms\n2 atom types\n\nMasses\n\n1 28.09\n2 12.01\n"
        with tempfile.TemporaryDirectory() as d:
            r = self.ff(d, inp=inp, data=data, extra={"SiC.tersoff": ent})
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertIn("未定義 7 組", r.stdout)

    def test_bad_input_and_hybrid_unknown(self):
        self.assertEqual(run_type_script("md", "md_ffcheck.py", ["/nonexistent/in.lmp"]).returncode, 2)
        with tempfile.TemporaryDirectory() as d:
            r = self.ff(d, inp=INP.replace("pair_style lj/cut/coul/long 10.0", "pair_style hybrid lj/cut 10.0 coul/long 10.0")
                        .replace("pair_coeff 2 2 0.2 3.5\n", ""))
            self.assertEqual(r.returncode, 2, r.stdout)
            self.assertIn("判定不能", r.stdout)


class GuardTest(unittest.TestCase):
    def test_pair_coverage_exit_codes(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(guard("pair-coverage", make_job(d)).returncode, 0)
        with tempfile.TemporaryDirectory() as d:
            r = guard("pair-coverage", make_job(d, inp=INP.replace("pair_coeff 2 2 0.2 3.5\n", "")))
            self.assertEqual(r.returncode, 1)
            self.assertIn("2-2", r.stdout)
        with tempfile.TemporaryDirectory() as d:        # in.* なし → 判定不能
            os.makedirs(os.path.join(d, "j"))
            self.assertEqual(guard("pair-coverage", os.path.join(d, "j")).returncode, 2)

    def test_topology_and_element_map(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(guard("topology", make_job(d)).returncode, 0)
        with tempfile.TemporaryDirectory() as d:
            r = guard("topology", make_job(d, inp=INP.replace("bond_coeff 1 100 1.0\n", "")))
            self.assertEqual(r.returncode, 1, r.stdout)
        with tempfile.TemporaryDirectory() as d:
            r = guard("element-map", make_job(d, inp=EAM_IN.format(el="Al Fe"), data=EAM_DATA.format(m1="26.98", m2="55.85"),
                                              extra={"AlFe.eam.alloy": SETFL}))
            self.assertEqual(r.returncode, 0, r.stdout)

    def test_net_charge_threshold(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(guard("net-charge", make_job(d)).returncode, 0)
        with tempfile.TemporaryDirectory() as d:
            j = make_job(d, data=DATA.replace("2 1 2 -0.5", "2 1 2 -0.4"))
            r = guard("net-charge", j)
            self.assertEqual(r.returncode, 1)
            self.assertIn("V5.net_charge_abs_max=0.001 e[default]", r.stdout)
            self.assertEqual(guard("net-charge", j, "--threshold", "V5.net_charge_abs_max=0.2").returncode, 0)

    def test_h_timestep(self):
        with tempfile.TemporaryDirectory() as d:
            r = guard("h-timestep", make_job(d))                          # H あり・拘束なし・dt 2.0
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertEqual(guard("h-timestep", os.path.join(d, "job"), "--threshold", "V2.dt_fs_max_unconstrained_h=2.5").returncode, 0)
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(guard("h-timestep", make_job(d, inp=INP + "fix shk all shake 1.0e-4 20 0 b 1\n")).returncode, 0)
        with tempfile.TemporaryDirectory() as d:                          # H なし
            self.assertEqual(guard("h-timestep", make_job(d, data=DATA.replace("1.008", "12.011"))).returncode, 0)

    def test_berendsen(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(guard("berendsen", make_job(d)).returncode, 0)
        with tempfile.TemporaryDirectory() as d:
            r = guard("berendsen", make_job(d, inp=INP + "fix t all temp/berendsen 300 300 100\n"))
            self.assertEqual(r.returncode, 1)
        with tempfile.TemporaryDirectory() as d:
            j = os.path.join(d, "j")
            os.makedirs(j)
            Path(j, "md.mdp").write_text("tcoupl = Berendsen ; x\npcoupl = no\n")
            self.assertEqual(guard("berendsen", j).returncode, 1)

    def test_run_scope(self):
        rnd = random.Random(5)
        with tempfile.TemporaryDirectory() as d:
            run_dir = os.path.join(d, "job", "runs", "1")
            os.makedirs(run_dir)

            def setup(ens, slope=0.0, sdscale=1.0):
                Path(d, "job", "job.yaml").write_text(
                    f"id: j\nparams: {{temperature: 300, natoms: 500, ensemble: {ens}, units: real}}\n"
                    "runs:\n  - run: 1\n    exit_status: 0\n")
                sd = 300 * math.sqrt(2 / (3 * 500 - 3)) * sdscale
                write_csv(os.path.join(run_dir, "thermo.csv"), ["Time", "Temp", "TotEng"],
                          [(t * 100.0, 300 + rnd.gauss(0, sd), -5000 + slope * t * 100.0 * 1e-6 + rnd.gauss(0, 0.01))
                           for t in range(3000)])
            setup("NVE")                                                   # 傾き 0 → drift pass
            self.assertEqual(guard("energy-drift", run_dir).returncode, 0, guard("energy-drift", run_dir).stdout)
            setup("NVE", slope=5000.0)                                     # fs 単位で大きな傾き
            r = guard("energy-drift", run_dir)
            self.assertEqual(r.returncode, 1, r.stdout)
            self.assertEqual(guard("energy-drift", run_dir, "--threshold", "V2.energy_drift_kt_per_ns_dof=1e9").returncode, 0)
            self.assertEqual(guard("ensemble", run_dir).returncode, 0)     # NVE は対象外
            setup("NVT")
            self.assertEqual(guard("energy-drift", run_dir).returncode, 0)  # NVE 以外は対象外
            self.assertEqual(guard("ensemble", run_dir).returncode, 0)
            setup("NVT", sdscale=0.4)                                      # 揺らぎが小さい（Berendsen 的）
            self.assertEqual(guard("ensemble", run_dir).returncode, 1)
            os.remove(os.path.join(run_dir, "thermo.csv"))
            self.assertEqual(guard("ensemble", run_dir).returncode, 2)

    def test_metadata_rules(self):
        sys.path.insert(0, os.path.join(ROOT, "core", "scripts"))
        sys.path.insert(0, os.path.join(ROOT, "types", "md", "scripts"))
        import contextlib
        import io
        import md_guard
        with contextlib.redirect_stdout(io.StringIO()):
            ok = {"system": {"forcefield": {"name": "OPLS-AA", "version": "2005", "valid_range": {"temperature": [250, 400]}},
                             "sources": [{"path": "shared/ff.lmp", "sha256": "x"}]},
                  "design": {"fixed": {"temperature": 300}, "vary": {"pressure": [1, 100]}}}
            self.assertEqual(md_guard.eval_provenance(ok), 0)
            self.assertEqual(md_guard.eval_provenance({"system": {"forcefield": {"name": "x"}}}), 1)
            self.assertEqual(md_guard.eval_range(ok), 0)
            ok["design"]["fixed"]["temperature"] = 500
            self.assertEqual(md_guard.eval_range(ok), 1)
            ok["system"]["forcefield"]["valid_range"] = None
            self.assertEqual(md_guard.eval_range(ok), 2)

    def test_metadata_cli_without_pyyaml_uses_builtin_parser(self):
        # simcheck.load_yaml は PyYAML 無しでも読める。力場情報が無い metadata は fail（読めなければ 2）
        with tempfile.TemporaryDirectory() as d:
            Path(d, "metadata.yaml").write_text("id: x\n")
            self.assertEqual(guard("ff-provenance", d).returncode, 1)


class GuardrailsDefTest(unittest.TestCase):
    def test_definitions(self):
        g = load_json(os.path.join(ROOT, "types", "md", "guardrails.json"))
        th = load_json(os.path.join(ROOT, "types", "md", "thresholds.json"))
        ids = [r["id"] for r in g["rules"]]
        self.assertEqual(len(ids), len(set(ids)))
        subs = {"ff-provenance", "ff-range", "pair-coverage", "element-map", "topology", "net-charge", "h-timestep", "berendsen",
                "energy-drift", "ensemble"}
        used = set()
        for r in g["rules"]:
            self.assertRegex(r["id"], r"^md\.[a-z_]+\.[a-z_]+$")
            self.assertIn(r["gate"], ("design", "input", "check", "analyze"))
            self.assertIn(r["severity"], ("error", "warn"))
            self.assertIn(r.get("scope", "job"), ("exp", "job"))
            self.assertTrue(r["summary"] and r["ref"])
            c = r["check"]
            self.assertEqual(sum(k in c for k in ("script", "manual", "builtin")), 1, r["id"])
            if "builtin" in c:
                self.assertRegex(c["builtin"], r"^phys\.(finite|range|nonneg|sum_to|balance|monotone|regime|plausible)$")
                self.assertTrue(c["file"].startswith(("{run_dir}/", "{job_dir}/", "{exp_dir}/")) and c["columns"], r["id"])
                for k in ("tol", "min", "max"):                  # 文字列なら thresholds.json のキー
                    if isinstance(c.get(k), str):
                        self.assertIn(c[k], th, r["id"])
            if "script" in c:
                self.assertTrue(os.path.isfile(os.path.join(ROOT, "types", "md", "scripts", c["script"])))
                self.assertIn(c["args"][0], subs)
                self.assertEqual(c["args"][1] == "{exp_dir}", r.get("scope") == "exp", r["id"])
                self.assertIn(c["args"][1], ("{exp_dir}", "{job_dir}", "{run_dir}"))
                used.add(c["args"][0])
        self.assertEqual(used, subs)
        self.assertTrue({"V2.dt_fs_max_unconstrained_h", "V5.net_charge_abs_max", "V5.mass_match_rel_tol",
                         "V5.total_momentum_abs_max", "V6.density_plausible_min", "V6.density_plausible_max"} <= set(th))


class ExtractTest(unittest.TestCase):
    def test_lammps_and_xvg(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "t.csv")
            r = run("md_extract.py", os.path.join(FIX, "lammps_ok", "log.lammps"), "-o", out, "--cols", "Step,Temp")
            self.assertEqual(r.returncode, 0, r.stderr)
            lines = read_text(out).split()
            self.assertEqual(lines[0], "Step,Temp")
            self.assertEqual(len(lines), 4)
            r = run("md_extract.py", os.path.join(FIX, "energy.xvg"))
            self.assertTrue(r.stdout.startswith("Time (ps),Potential,Temperature"), r.stdout)

    def test_concat_via_simwb(self):
        # md_concat.py は simwb.py concat に統合済み（extract で CSV 化 → concat）
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "all.csv")
            r = subprocess.run([sys.executable, SIMWB, "concat", out, os.path.join(FIX, "run1.csv"), os.path.join(FIX, "run2.csv")],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            rows = read_text(out).split()[1:]
            self.assertEqual([x.split(",")[0] for x in rows], ["0", "100", "200", "300", "400"])
            self.assertEqual(rows[2], "200,299.5")


class AnalysisTest(unittest.TestCase):
    def test_drift(self):
        rnd = random.Random(1)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "e.csv")
            # 0.5 kcal/mol/ns の傾き、1000 原子、時間 ps 0..1000
            write_csv(p, ["t", "E"], [(t, -5000 + 0.5e-3 * t + rnd.gauss(0, 0.01)) for t in range(0, 1000, 2)])
            r = run("md_drift.py", p, "--e-col", "E", "--tunit", "ps", "--eunit", "kcal/mol", "--natoms", "1000", "--temp", "300")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("meV/atom/ns", r.stdout)
            val = float(r.stdout.split("drift = ")[1].split()[0])
            self.assertAlmostEqual(val, 0.5, delta=0.02)
            self.assertIn("kT/ns/dof", r.stdout)
            self.assertIn("V2.energy_drift_kt_per_ns_dof=0.01 kT/ns/dof[default]", r.stdout)
            r = run("md_drift.py", p, "--e-col", "E", "--tunit", "ps", "--eunit", "kcal/mol", "--natoms", "1000", "--temp", "300", "--threshold", "V2.energy_drift_kt_per_ns_dof=1e-6")
            self.assertEqual(r.returncode, 1)

    def test_msd(self):
        rnd = random.Random(2)
        D = 2.0e-9  # m^2/s
        # nm^2 / ps: D=2e-9 m^2/s = 2e-3 nm^2/ps → MSD = 6 D t
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "msd.csv")
            write_csv(p, ["t", "msd"], [(t, 6 * 2e-3 * t * (1 + rnd.gauss(0, 0.002))) for t in range(1, 1001)])
            r = run("md_msd.py", p, "--tunit", "ps", "--lunit", "nm", "--temp", "300", "--eta", "0.85", "--box", "3.0")
            self.assertEqual(r.returncode, 0, r.stderr)
            val = float(r.stdout.split("D = ")[1].split()[0])
            self.assertAlmostEqual(val / D, 1.0, delta=0.02)
            self.assertIn("Yeh", r.stdout)
            dd = float(r.stdout.split("ΔD = ")[1].split()[0])
            ref = 1.380649e-23 * 300 * 2.837297 / (6 * math.pi * 0.85e-3 * 3.0e-9)
            self.assertAlmostEqual(dd / ref, 1.0, places=3)

    def test_ensemble(self):
        rnd = random.Random(3)
        n = 500
        ndof = 3 * n - 3
        sd = 300 * math.sqrt(2 / ndof)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "t.csv")
            write_csv(p, ["Temp"], [(300 + rnd.gauss(0, sd),) for _ in range(5000)])
            self.assertEqual(run("md_ensemble.py", p, "--temp-col", "Temp", "--target-T", "300", "--natoms", str(n)).returncode, 0)
            write_csv(p, ["Temp"], [(300 + rnd.gauss(0, sd * 0.5),) for _ in range(5000)])
            r = run("md_ensemble.py", p, "--temp-col", "Temp", "--target-T", "300", "--natoms", str(n))
            self.assertEqual(r.returncode, 1, r.stdout)


if __name__ == "__main__":
    unittest.main()

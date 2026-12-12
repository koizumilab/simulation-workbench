"""simprops.py（物性値 CSV の追跡ガード）と simwb validate の design.hypothesis 挙動。"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIMPROPS = os.path.join(ROOT, "core", "scripts", "simprops.py")
SIMWB = os.path.join(ROOT, "core", "scripts", "simwb.py")
HDR = "id,property_name,value,unit,T_range,composition,method,source,locator,status,note\n"


def run(script, *args):
    return subprocess.run([sys.executable, script, *map(str, args)], capture_output=True, text=True)


def make(d, system, rows, phase="design", aim_extra="", design_extra=""):
    Path(d, "properties").mkdir(exist_ok=True)
    Path(d, "properties", "S.csv").write_text(HDR + rows)
    exp = Path(d, "experiments", "exp_20261208-p")
    exp.mkdir(parents=True)
    (exp / "jobs").mkdir()
    (exp / "README.md").write_text("# t\n## 概要\n## 目的\n## 判断ログ\n## 検証\n## 結果\n## 結論\n")
    (exp / "metadata.yaml").write_text(f"""id: 20261208-p
type: ca
kind: comparison
phase: {phase}
aim:
  question: q
  qoi: [{{name: E, unit: eV, tolerance: 0.001}}]
  decision: d
{aim_extra}system:
{system}
design:
{design_extra}  vary: {{a: [1]}}
  fixed: {{}}
  jobs: []
verification:
  required: [V0, V1]
""")
    return str(exp)


ROWS = ("S__liquidus_temperature__001,liquidus_temperature,880,K,,,DSC,10.1/x,Tab1,verified,\n"
        "S__density__001,density,2400,kg/m3,,,m,10.1/y,Fig2,candidate,\n"
        "S__foo__001,foo,1,m,,,m,10.1/z,Fig3,verified,新規名\n")
SYS = "  properties_file: properties/S.csv\n"


class Simprops(unittest.TestCase):
    def check(self, system, schema=None, rows=ROWS):
        with tempfile.TemporaryDirectory() as d:
            exp = make(d, system, rows)
            args = ["check", exp] + (["--schema", schema] if schema else [])
            return run(SIMPROPS, *args)

    def test_pass(self):
        r = self.check(SYS + "  property_refs: {T_liq: S__liquidus_temperature__001}\n  assumptions: {h: 既往の値を仮定}\n")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertTrue(r.stdout.startswith("PASS:"))

    def test_fail_not_verified_and_missing(self):
        r = self.check(SYS + "  property_refs: {rho: S__density__001, x: S__none__009}\n")
        self.assertEqual(r.returncode, 1)
        self.assertTrue(r.stdout.startswith("FAIL:"))
        self.assertIn("candidate", r.stdout)
        self.assertIn("S__none__009", r.stdout)

    def test_fail_assumption_without_reason(self):
        r = self.check(SYS + "  property_refs: {T_liq: S__liquidus_temperature__001}\n  assumptions: {h: \"\"}\n")
        self.assertEqual(r.returncode, 1)

    def test_unknown_when_nothing_recorded(self):
        r = self.check("  code: {name: x}\n")
        self.assertEqual(r.returncode, 2)
        self.assertTrue(r.stdout.startswith("UNKNOWN:"))

    def test_unknown_missing_csv_or_file_key(self):
        r = self.check("  property_refs: {T_liq: S__liquidus_temperature__001}\n")
        self.assertEqual(r.returncode, 2)
        r = self.check("  properties_file: properties/nope.csv\n  property_refs: {T_liq: S__liquidus_temperature__001}\n")
        self.assertEqual(r.returncode, 2)

    def test_assumptions_only_passes(self):
        r = self.check("  assumptions: {h: 仮定}\n")
        self.assertEqual(r.returncode, 0)

    def test_not_required_passes_with_reason(self):
        r = self.check("  properties_required: false\n  properties_waiver_reason: 収束試験で物性を使わない\n")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("収束試験", r.stdout.splitlines()[0])

    def test_not_required_without_reason_fails(self):
        self.assertEqual(self.check("  properties_required: false\n").returncode, 1)

    def test_required_not_bool_fails(self):
        self.assertEqual(self.check("  properties_required: \"no\"\n  assumptions: {h: r}\n").returncode, 1)

    def test_required_true_empty_still_unknown(self):
        self.assertEqual(self.check("  properties_required: true\n").returncode, 2)

    def test_bom_csv(self):
        r = self.check(SYS + "  property_refs: {T_liq: S__liquidus_temperature__001}\n", rows=ROWS)
        self.assertEqual(r.returncode, 0)
        with tempfile.TemporaryDirectory() as d:
            exp = make(d, SYS + "  property_refs: {T_liq: S__liquidus_temperature__001}\n", ROWS)
            Path(d, "properties", "S.csv").write_bytes(b"\xef\xbb\xbf" + (HDR + ROWS).encode())
            self.assertEqual(run(SIMPROPS, "check", exp).returncode, 0)

    def test_duplicate_id_fails(self):
        dup = ROWS + "S__liquidus_temperature__001,liquidus_temperature,900,K,,,DSC,10.1/x,Tab1,verified,\n"
        r = self.check(SYS + "  property_refs: {T_liq: S__liquidus_temperature__001}\n", rows=dup)
        self.assertEqual(r.returncode, 1)
        self.assertIn("S__liquidus_temperature__001", r.stdout)

    def test_vocabulary_warn_not_fail(self):
        with tempfile.TemporaryDirectory() as d:
            sch = os.path.join(d, "schema.json")
            Path(sch).write_text(json.dumps({"property_names": ["liquidus_temperature", "density"]}))
            exp = make(d, SYS + "  property_refs: {T_liq: S__liquidus_temperature__001}\n", ROWS)
            r = run(SIMPROPS, "check", exp, "--schema", sch)
            self.assertEqual(r.returncode, 0, r.stdout)
            lines = r.stdout.splitlines()
            self.assertTrue(lines[0].startswith("PASS:"))
            self.assertTrue(any(l.startswith("WARN") and "foo" in l for l in lines[1:]), r.stdout)
            self.assertFalse(any("density" in l for l in lines[1:]))

    def test_no_vocabulary_skips_warn(self):
        with tempfile.TemporaryDirectory() as d:
            sch = os.path.join(d, "schema.json")
            Path(sch).write_text("{}")
            exp = make(d, SYS + "  property_refs: {T_liq: S__liquidus_temperature__001}\n", ROWS)
            r = run(SIMPROPS, "check", exp, "--schema", sch)
            self.assertEqual(r.returncode, 0)
            self.assertNotIn("WARN", r.stdout)


class Hypothesis(unittest.TestCase):
    def validate(self, phase, aim_extra="", design_extra=""):
        with tempfile.TemporaryDirectory() as d:
            exp = make(d, SYS + "  assumptions: {h: r}\n", ROWS, phase=phase, aim_extra=aim_extra, design_extra=design_extra)
            r = run(SIMWB, "validate", exp, "--no-guard")
            return r.stdout + r.stderr

    def test_error_after_design(self):
        self.assertIn("design.hypothesis が空", self.validate("input"))

    def test_warn_in_design(self):
        out = self.validate("design")
        self.assertIn("design.hypothesis が空", out)
        self.assertNotIn("ERROR: design.hypothesis", out)

    def test_ok_with_hypothesis(self):
        self.assertNotIn("design.hypothesis が空", self.validate("input", design_extra="  hypothesis: h\n"))

    def test_migration_warn(self):
        self.assertIn("design.hypothesis へ移行", self.validate("design", aim_extra="  hypothesis: old\n"))


class CodeKeyMigration(unittest.TestCase):
    def validate(self, system):
        with tempfile.TemporaryDirectory() as d:
            exp = make(d, system, ROWS, phase="design", design_extra="  hypothesis: h\n")
            r = run(SIMWB, "validate", exp, "--no-guard")
            return r.stdout + r.stderr

    def test_old_keys_warn(self):
        self.assertIn("system.code_version は system.code.version へ移行", self.validate("  code: {name: flow3d}\n  code_version: '1'\n"))
        self.assertIn("system.version は system.code.version へ移行", self.validate("  code: {name: ExaCA}\n  version: '2.1.0'\n"))
        self.assertIn("system.code は {name, version}", self.validate("  code: ExaCA\n"))

    def test_new_key_no_warn(self):
        out = self.validate("  code: {name: ExaCA, version: '2.1.0'}\n")
        self.assertNotIn("system.code.version へ移行", out)
        self.assertNotIn("system.code は {name, version}", out)


if __name__ == "__main__":
    unittest.main()

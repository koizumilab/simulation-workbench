"""simwb.py migrate（旧 metadata.yaml の行ベース移行）のテスト。"""
import os
import subprocess
import sys
import tempfile
import unittest

from helpers import CORE_SCRIPTS, read_text, write_text

SIMWB = os.path.join(CORE_SCRIPTS, "simwb.py")

OLD = """id: 20240101-x
type: "{TYPE}"
phase: design
aim:
  question: "q"   # 問い
  hypothesis: "A が B を上げる"  # 根拠つき
  decision: "d"
system:
  description: ""
  code: ExaCA   # コード
  code_version: "2.1.0"
{SYS}design:
  hypothesis: ""
  vary: {{}}
"""

README = """# exp\n\n## 概要\n\n## 目的\n\n## 判断ログ\n<!-- 追記のみ -->\n- 2024-01-01 [aim] exp を作成\n\n## 検証\n\n## 結果\n\n## 結論\n"""


def make(text, typ="ca", sys_extra=""):
    ws = tempfile.mkdtemp()
    d = os.path.join(ws, "experiments", "exp_20240101-x")
    os.makedirs(d)
    write_text(os.path.join(d, "metadata.yaml"), text.replace("{TYPE}", typ).replace("{SYS}", sys_extra))
    write_text(os.path.join(d, "README.md"), README)
    return d


def migrate(d, *extra):
    return subprocess.run([sys.executable, SIMWB, "migrate", d, *extra], capture_output=True, text=True)


def old():
    return OLD.replace("{{}}", "{}")


class TestMigrate(unittest.TestCase):
    def test_dry_run_no_write(self):
        d = make(old())
        before = read_text(os.path.join(d, "metadata.yaml"))
        r = migrate(d)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("AUTO", r.stdout)
        self.assertEqual(read_text(os.path.join(d, "metadata.yaml")), before)
        self.assertEqual(os.listdir(d).count("metadata.yaml.pre-migrate"), 0)
        self.assertNotIn("migrate:", read_text(os.path.join(d, "README.md")))

    def test_apply(self):
        d = make(old())
        r = migrate(d, "--apply")
        self.assertEqual(r.returncode, 0, r.stdout)
        t = read_text(os.path.join(d, "metadata.yaml"))
        self.assertIn('  hypothesis: "A が B を上げる"  # 根拠つき', t)
        self.assertEqual(t.count("hypothesis"), 1)
        self.assertIn("  code: {name: ExaCA, version: \"2.1.0\"}", t)
        self.assertNotIn("code_version", t)
        self.assertIn("# 問い", t)
        self.assertTrue(os.path.isfile(os.path.join(d, "metadata.yaml.pre-migrate")))
        self.assertIn("migrate:", read_text(os.path.join(d, "README.md")))
        r2 = subprocess.run([sys.executable, SIMWB, "validate", d, "--no-guard"], capture_output=True, text=True)
        self.assertNotIn("へ移行", r2.stdout)

    def test_backup_numbered_and_idempotent(self):
        d = make(old())
        migrate(d, "--apply")
        r = migrate(d, "--apply")
        self.assertIn("変更なし", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(d, "metadata.yaml.pre-migrate.1")))
        # 既存バックアップがあれば連番
        d2 = make(old())
        write_text(os.path.join(d2, "metadata.yaml.pre-migrate"), "x")
        migrate(d2, "--apply")
        self.assertTrue(os.path.isfile(os.path.join(d2, "metadata.yaml.pre-migrate.1")))
        self.assertEqual(read_text(os.path.join(d2, "metadata.yaml.pre-migrate")), "x")

    def test_multiline_hypothesis(self):
        t = old().replace('  hypothesis: "A が B を上げる"  # 根拠つき\n',
                          "  hypothesis: |\n    行1\n\n    行2\n")
        d = make(t)
        migrate(d, "--apply")
        out = read_text(os.path.join(d, "metadata.yaml"))
        self.assertIn("  hypothesis: |\n    行1\n\n    行2\n  vary:", out)
        self.assertEqual(out.count("hypothesis"), 1)

    def test_conflict(self):
        d = make(old().replace('  hypothesis: ""', '  hypothesis: "既存"'))
        before = read_text(os.path.join(d, "metadata.yaml"))
        r = migrate(d, "--apply")
        self.assertEqual(r.returncode, 0)
        self.assertIn("CONFLICT", r.stdout)
        out = read_text(os.path.join(d, "metadata.yaml"))
        self.assertIn("  hypothesis: \"A が B を上げる\"", out)  # aim 側は残る
        self.assertIn('"既存"', out)
        self.assertNotEqual(before, out)  # system 側は移行される

    def test_flow_form_manual(self):
        t = old().replace('system:\n  description: ""\n  code: ExaCA   # コード\n  code_version: "2.1.0"\n',
                          'system: {code: ExaCA, code_version: "2.1.0"}\n')
        d = make(t)
        before = read_text(os.path.join(d, "metadata.yaml"))
        r = migrate(d, "--apply")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("MANUAL  system がフロー形式", r.stdout)
        self.assertIn("system: {code: ExaCA", read_text(os.path.join(d, "metadata.yaml")))
        self.assertIn("design:\n  hypothesis: \"A が B", read_text(os.path.join(d, "metadata.yaml")))
        self.assertNotEqual(before, read_text(os.path.join(d, "metadata.yaml")))

    def test_manual_by_type(self):
        d = make(old(), "ca", "  problem_type: single_melt_pool\n")
        self.assertIn("single_melt_pool", migrate(d).stdout)
        d = make(old(), "cfd", "  problem_type: single_melt_pool\n  fluid:\n    properties_ref: a.csv\n")
        out = migrate(d).stdout
        self.assertIn("properties_ref", out)
        self.assertNotIn("MANUAL  system.problem_type", out)
        d = make(old(), "dft", "  fluid:\n    properties_ref: a.csv\n")
        self.assertNotIn("MANUAL  system.fluid.properties_ref", migrate(d).stdout)

    def test_broken_yaml(self):
        d = make("id: x\naim: [unclosed\n  - : :\n")
        r = migrate(d, "--apply")
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertFalse(os.path.exists(os.path.join(d, "metadata.yaml.pre-migrate")))


if __name__ == "__main__":
    unittest.main()

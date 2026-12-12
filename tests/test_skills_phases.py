"""skill ↔ phase の整合（scripts/build.py の SKILLS と core/references/phases.md）。"""
import importlib.util
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("build", os.path.join(ROOT, "scripts", "build.py"))
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


class SkillPhases(unittest.TestCase):
    def test_phase_values(self):
        for n, ph, _ in build.SKILLS:
            self.assertTrue(ph is None or ph in build.SKILL_PHASES, n)

    def test_no_plan_experiment(self):
        self.assertNotIn("plan-experiment", [n for n, _, _ in build.SKILLS])
        self.assertFalse(os.path.exists(os.path.join(ROOT, "core", "skills", "plan-experiment")))
        for p in (os.path.join(ROOT, "plugins", pf, f"sim-{t}", "skills", "plan-experiment")
                  for pf in build.PLATFORMS for t in ("ca", "dft")):
            self.assertFalse(os.path.exists(p), p)

    def test_phase_none_only_route_record(self):
        self.assertEqual(sorted(n for n, ph, _ in build.SKILLS if ph is None), ["record-experiment", "route-experiment"])

    def test_phases_md_lists_every_phase_skill(self):
        self.assertEqual(build.lint_skill_phases(), [])

    def test_design_phase_split(self):
        ph = {n: p for n, p, _ in build.SKILLS}
        self.assertEqual((ph["design-aim"], ph["collect-properties"], ph["define-system"], ph["design-conditions"]),
                         ("aim", "system", "system", "design"))

    def test_lint_detects_skill_in_two_phases(self):
        orig = build.read
        text = orig(os.path.join(ROOT, "core", "references", "phases.md")).replace(
            "| design | design-conditions |", "| design | design-conditions, design-aim |")
        build.read = lambda p: text if p.endswith("phases.md") else orig(p)
        try:
            errs = build.lint_skill_phases()
        finally:
            build.read = orig
        self.assertTrue(any("2 phase" in e for e in errs), errs)

    def _lint_with(self, decl, dirs, common_override=None):
        import shutil
        import tempfile
        tmp = tempfile.mkdtemp()
        try:
            for n in dirs:
                os.makedirs(os.path.join(tmp, "zz", "skills", n))
                with open(os.path.join(tmp, "zz", "skills", n, "SKILL.md"), "w") as f:
                    f.write("---\nname: x\n---\n")
            orig = build.TYPES
            build.TYPES = tmp
            try:
                return build.lint_type_skills([{"type": "zz", "skills": decl}])
            finally:
                build.TYPES = orig
        finally:
            shutil.rmtree(tmp)

    def test_type_skills_ok(self):
        self.assertEqual(self._lint_with({"tune-mesh": "input", "check-foo": "none"}, ["tune-mesh", "check-foo"]), [])
        # 共通スキルの置き換えは phase 一致なら可
        self.assertEqual(self._lint_with({"verify-results": "check"}, ["verify-results"]), [])

    def test_type_skills_undeclared(self):
        errs = self._lint_with({}, ["tune-mesh"])
        self.assertTrue(any("未宣言" in e for e in errs), errs)

    def test_type_skills_invalid_phase(self):
        errs = self._lint_with({"tune-mesh": "bogus"}, ["tune-mesh"])
        self.assertTrue(any("許容値" in e for e in errs), errs)

    def test_type_skills_declared_without_file(self):
        errs = self._lint_with({"tune-mesh": "input"}, [])
        self.assertTrue(any("SKILL.md がない" in e for e in errs), errs)

    def test_type_skills_override_phase_mismatch(self):
        errs = self._lint_with({"verify-results": "analyze"}, ["verify-results"])
        self.assertTrue(any("共通側" in e for e in errs), errs)

    def test_check_ignores_pycache(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for p in ("plugins/claude/sim-x/scripts/__pycache__/a.pyc", "plugins/claude/sim-x/scripts/a.py", "plugins/b.pyc"):
                os.makedirs(os.path.dirname(os.path.join(d, p)), exist_ok=True)
                open(os.path.join(d, p), "w").close()
            self.assertEqual(build.tree(d), {"plugins/claude/sim-x/scripts/a.py"})


if __name__ == "__main__":
    unittest.main()

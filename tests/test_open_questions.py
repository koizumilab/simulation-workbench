import os
import re
import subprocess
import sys
import tempfile
import unittest

from helpers import ROOT

sys.path.insert(0, os.path.join(ROOT, "scripts"))
import open_questions as oq  # noqa: E402

SCRIPT = os.path.join(ROOT, "scripts", "open_questions.py")


def write(root, rel, text):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text)


class OpenQuestionsTest(unittest.TestCase):
    def test_check_passes(self):
        r = subprocess.run([sys.executable, SCRIPT, "--check"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_deterministic(self):
        self.assertEqual(oq.generate(ROOT), oq.generate(ROOT))

    def test_collect_tree(self):
        with tempfile.TemporaryDirectory() as d:
            write(d, "types/x/plan.md", "a\n| 列 | 要確認: 値 |\n- 要確認 b\n")
            write(d, "types/x/__pycache__/m.py", "# 要確認\n")
            write(d, "types/x/tests/t.py", "# 要確認\n")
            with open(os.path.join(d, "types/x/bin.dat"), "wb") as fh:
                fh.write(b"\xff\xfe\x00 \xe8\xa6")
            got = oq.collect(d, "types/x")
            self.assertEqual([(p, n) for p, n, _ in got], [("types/x/plan.md", 2), ("types/x/plan.md", 3)])
            self.assertEqual(oq.clean("| 列 | 要確認: 値 |"), "列 / 要確認: 値")
            self.assertEqual(oq.clean("- " + "あ" * 200).count("あ"), oq.MAXLEN)

    def test_counts_match_readme(self):
        files = oq.generate(ROOT)
        total = 0
        for k in oq.TYPES + ["shared"]:
            n = int(re.search(r"件数: (\d+)", files[f"{k}.md"]).group(1))
            self.assertEqual(n, len(re.findall(r"^- `", files[f"{k}.md"], re.M)))
            total += n
        self.assertIn(f"合計 {total} 件", files["README.md"])


if __name__ == "__main__":
    unittest.main()

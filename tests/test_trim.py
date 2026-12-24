import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import trim  # noqa: E402

FIX = Path(__file__).resolve().parents[1] / "benchmarks" / "fixtures"


class Diet(unittest.TestCase):
    def test_finds_files_and_duplicates(self):
        r = trim.diet_scan(FIX / "bloated")
        self.assertEqual(len(r["files"]), 3)
        self.assertGreater(r["total_tokens"], 500)
        self.assertGreaterEqual(len(r["duplicates"]), 1)

    def test_skips_heavy_directories(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "AGENTS.md").write_text("# real\n")
            for heavy in ("node_modules", ".venv", "__pycache__"):
                sub = root / heavy / "pkg"
                sub.mkdir(parents=True)
                (sub / "AGENTS.md").write_text("# vendored\n" * 50)
            r = trim.diet_scan(root)
            self.assertEqual([f["path"] for f in r["files"]], ["AGENTS.md"])

    def test_own_skills_stay_lean(self):
        r = trim.diet_scan(Path(__file__).resolve().parents[1] / "skills")
        self.assertLess(r["resident_description_tokens"], 200)


class Squeeze(unittest.TestCase):
    def test_pytest_keeps_failures_drops_passes(self):
        log = (FIX / "pytest-noisy.log").read_text()
        out = trim.squeeze_text(log, "pytest")
        self.assertIn("test_refund", out)
        self.assertIn("2 failed, 400 passed", out)
        self.assertNotIn("test_case_1 PASSED", out)
        self.assertLess(len(out), len(log) // 5)

    def test_git_diff_summary(self):
        diff = ("diff --git a/a.py b/a.py\n@@ -1 +1 @@\n-old\n+new\n"
                "diff --git a/b.py b/b.py\n@@ -2 +2 @@\n-x\n+y\n+z\n")
        out = trim.squeeze_text(diff, "git")
        self.assertIn("2 file(s), +3 -2", out)

    def test_git_stat_and_diff_do_not_double_count(self):
        diff = (" a.py | 2 +-\n b.py | 3 ++-\n"
                "diff --git a/a.py b/a.py\n@@ -1 +1 @@\n-old\n+new\n"
                "diff --git a/b.py b/b.py\n@@ -2 +2 @@\n-x\n+y\n+z\n")
        out = trim.squeeze_text(diff, "git")
        self.assertIn("2 file(s), +3 -2", out)

    def test_long_single_line_is_clipped(self):
        out = trim.squeeze_text("ERROR: " + "A" * 50000 + "\n", "generic")
        self.assertLess(len(out), 1000)
        self.assertIn("chars truncated", out)

    def test_ansi_stripped_and_dedup(self):
        out = trim.squeeze_text("\x1b[31mERROR boom\x1b[0m\n" * 5, "generic")
        self.assertNotIn("\x1b", out)
        self.assertIn("x5", out)


class Gate(unittest.TestCase):
    def test_catches_hallucinated_imports(self):
        r = trim.gate_check(FIX / "project", [FIX / "project"], [])
        self.assertFalse(r["ok"])
        joined = " ".join(r["problems"])
        self.assertIn("totally_made_up_lib", joined)
        self.assertIn("magic-ui-lib", joined)
        self.assertNotIn("requests", joined)

    def test_missing_path_and_symbol(self):
        r = trim.gate_check(FIX / "project", [FIX / "project" / "nope.py"],
                            [f"{FIX / 'project' / 'app.py'}:main",
                             f"{FIX / 'project' / 'app.py'}:ghost"])
        self.assertFalse(r["ok"])
        self.assertTrue(any("missing path" in p for p in r["problems"]))
        self.assertTrue(any("ghost" in p for p in r["problems"]))


if __name__ == "__main__":
    unittest.main()

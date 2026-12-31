import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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
            for heavy in ("node_modules", ".venv", "__pycache__", "target", ".next", ".cache"):
                sub = root / heavy / "pkg"
                sub.mkdir(parents=True)
                (sub / "AGENTS.md").write_text("# vendored\n" * 50)
            r = trim.diet_scan(root)
            self.assertEqual([f["path"] for f in r["files"]], ["AGENTS.md"])

    def test_missing_path_is_an_error(self):
        with self.assertRaises(FileNotFoundError):
            trim.diet_scan(Path("/nonexistent-trim-kit-path"))

    def test_symlinked_instruction_counts_once(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "CLAUDE.md").write_text("# rules\n" + "x" * 100 + "\n")
            try:
                (root / "AGENTS.md").symlink_to(root / "CLAUDE.md")
            except OSError:
                self.skipTest("symlinks unavailable")
            r = trim.diet_scan(root)
            self.assertEqual(len(r["files"]), 1)
            self.assertEqual(r["duplicates"], [])

    def test_multiline_frontmatter_description(self):
        fm = trim.parse_frontmatter(
            "---\nname: demo\ndescription: >\n  first part\n  second part\n---\nbody\n")
        self.assertEqual(fm["description"], "first part second part")

    def test_budget_guard_exit_codes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "AGENTS.md").write_text("# rules\n" + "word " * 200)
            total = trim.diet_scan(root)["total_tokens"]
            self.assertEqual(trim.main(["diet", str(root), "--max-tokens", str(total)]), 0)
            self.assertEqual(trim.main(["diet", str(root), "--max-tokens", str(total - 1)]), 1)
            self.assertEqual(trim.main(["diet", str(root), "--max-tokens", "1", "--json"]), 1)

    def test_walk_prunes_instead_of_rglob_filtering(self):
        # Regression: rglob("*") walked INTO node_modules/.venv/.git and
        # filtered afterwards. Pruning must not call rglob at all.
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "AGENTS.md").write_text("# real\n")
            (root / "app.py").write_text("import json\n")
            for heavy in (".hg", ".svn", "coverage", "htmlcov", ".yarn"):
                sub = root / heavy / "pkg"
                sub.mkdir(parents=True)
                (sub / "AGENTS.md").write_text("# vendored\n" * 50)
                (sub / "junk.py").write_text("import ghostpkg\n")
            with mock.patch.object(Path, "rglob",
                                   side_effect=AssertionError("rglob used")):
                r = trim.diet_scan(root)
                g = trim.gate_check(root, [root], [])
            self.assertEqual([f["path"] for f in r["files"]], ["AGENTS.md"])
            self.assertTrue(g["ok"], g["problems"])

    def test_own_skills_stay_lean(self):
        r = trim.diet_scan(Path(__file__).resolve().parents[1] / "skills")
        self.assertLess(r["resident_description_tokens"], 200)


class Squeeze(unittest.TestCase):
    def test_keep_regex_is_python310_compatible(self):
        src = (Path(__file__).resolve().parents[1] / "scripts" / "trim.py").read_text()
        self.assertNotIn("(?-i", src)  # flag negation needs Python 3.11+
        self.assertTrue(trim.KEEP.search("WARN something"))
        self.assertTrue(trim.KEEP.search("WARNING: careful"))
        self.assertFalse(trim.KEEP.search("warn something lowercase"))
        self.assertTrue(trim.KEEP.search("12 passed in 1.2s"))
        self.assertTrue(trim.KEEP.search("error: boom"))  # rest stays case-insensitive

    def test_keep_case_rules(self):
        # Case-sensitive tokens must not match ordinary lowercase chatter,
        # and uppercase stats summaries must survive.
        self.assertFalse(trim.KEEP.search("Step 2: building wheel..."))
        self.assertFalse(trim.KEEP.search(" e = 1"))
        self.assertTrue(trim.KEEP.search("BUILD FAILED in 3s"))
        self.assertTrue(trim.KEEP.search("E   AssertionError: boom"))
        self.assertTrue(trim.KEEP.search("3 PASSED, 1 SKIPPED"))
        self.assertTrue(trim.KEEP.search('  File "app.py", line 3'))

    def test_max_lines_zero_keeps_nothing(self):
        log = "\n".join(f"ERROR line {i}" for i in range(5)) + "\n"
        report = trim.squeeze_report(log, "pytest", max_lines=0)
        self.assertEqual(report["omitted_lines"], 5)
        self.assertNotIn("ERROR line 0", report["lines"])

    def test_go_and_cargo_kinds(self):
        self.assertEqual(trim.detect_kind(["go", "test", "./..."], ""), "go")
        self.assertEqual(trim.detect_kind(["cargo", "test"], ""), "cargo")
        self.assertEqual(trim.detect_kind([], "--- FAIL: TestX (0.00s)"), "go")
        out = trim.squeeze_text("=== RUN TestX\n--- FAIL: TestX (0.00s)\nFAIL\n", "go")
        self.assertIn("--- FAIL: TestX", out)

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

    def test_npm_and_jest_failures_survive(self):
        out = trim.squeeze_text("npm ERR! Missing script: \"x\"\n", "npm")
        self.assertIn("npm ERR!", out)
        jest = ("FAIL a.test.ts\n  ● test1\n    Expected: 1\n    Received: 2\n"
                "  ● test2\n    Expected: 3\n")
        out = trim.squeeze_text(jest, "jest")
        for needle in ("● test1", "Expected: 1", "Received: 2", "● test2"):
            self.assertIn(needle, out)

    def test_tail_summary_survives_truncation(self):
        log = "\n".join(f"ERROR line {i}" for i in range(200)) + "\n2 failed, 400 passed\n"
        out = trim.squeeze_text(log, "pytest", max_lines=20)
        self.assertIn("2 failed, 400 passed", out)
        self.assertIn("omitted", out)

    def test_squeeze_json_report(self):
        report = trim.squeeze_report("ERROR boom\nnoise\n", "generic")
        self.assertEqual(report["kind"], "generic")
        self.assertEqual(report["raw_lines"], 2)
        self.assertGreater(report["raw_tokens"], 0)
        json.dumps(report)  # must be serializable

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

    def test_declared_deps_no_comment_or_field_pollution(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "pyproject.toml").write_text(
                '[project]\nname = "demo"\ndescription = "no phantompkg"\n'
                'dependencies = ["requests>=2"]\n')
            (root / "requirements.txt").write_text("# never use ghostpkg\nflask==3\n")
            (root / "package.json").write_text("{broken json")
            py_deps, js_deps = trim.declared_deps(root)
            self.assertIn("requests", py_deps)
            self.assertIn("flask", py_deps)
            self.assertNotIn("phantompkg", py_deps)
            self.assertNotIn("ghostpkg", py_deps)
            self.assertEqual(js_deps, set())  # broken manifest: no crash

    def test_gate_root_relative_and_node_builtins(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "src").mkdir()
            (root / "src" / "app.ts").write_text(
                "import fs from 'node:fs'\nimport test from 'node:test'\n"
                "import {DatabaseSync} from 'node:sqlite'\nimport {x} from './util.js'\n"
                "export {y} from './util'\nconst z = import('./util')\n")
            (root / "src" / "util.ts").write_text("export const x = 1\n")
            (root / "src" / "main.py").write_text("import helper\n\ndef main():\n    pass\n")
            (root / "src" / "helper.py").write_text("X = 1\n")
            r = trim.gate_check(root, [Path("src/app.ts"), Path("src/main.py")],
                                ["src/main.py:main"])
            self.assertTrue(r["ok"], r["problems"])

    def test_gate_skips_venv_and_src_layout(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / ".venv" / "lib").mkdir(parents=True)
            (root / ".venv" / "lib" / "junk.py").write_text("import ghostpkg\n")
            (root / "src" / "mypkg").mkdir(parents=True)
            (root / "src" / "mypkg" / "__init__.py").write_text("")
            (root / "app.py").write_text("import mypkg\n")
            r = trim.gate_check(root, [root], [])
            self.assertTrue(r["ok"], r["problems"])

    def test_missing_path_and_symbol(self):
        r = trim.gate_check(FIX / "project", [FIX / "project" / "nope.py"],
                            [f"{FIX / 'project' / 'app.py'}:main",
                             f"{FIX / 'project' / 'app.py'}:ghost"])
        self.assertFalse(r["ok"])
        self.assertTrue(any("missing path" in p for p in r["problems"]))
        self.assertTrue(any("ghost" in p for p in r["problems"]))


SAMPLE_PYPROJECT = """
# dependencies = ["bogus-from-comment"]
[project]
name = "demo"
description = "deps [not] real # neither"
dependencies = [
  "requests[socks]>=2.0", # [bracket] don't break
  "tomli>=2.0; python_version < '3.11'",
  'pydantic_core>=2.0',
]

[project.optional-dependencies]
dev = ["pytest>=8", "ruff"]

[dependency-groups]
test = ["coverage>=7", {include-group = "dev"}]

[tool.poetry.dependencies]
python = "^3.10"
httpx = {version = "^0.25", extras = ["http2"]}

[tool.other]
dependencies = ["should-not-read"]
"""


class PyprojectFallback(unittest.TestCase):
    """Python 3.10 has no tomllib; the fallback must read the same four
    dependency sources without comment/extras/marker truncation."""

    def _deps(self, text, fallback):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "pyproject.toml"
            f.write_text(text, encoding="utf-8")
            got = set()
            if fallback:
                with mock.patch.dict(sys.modules, {"tomllib": None}):
                    trim._deps_from_pyproject(f, got)
            else:
                trim._deps_from_pyproject(f, got)
            return got

    def test_fallback_reads_all_four_sources(self):
        expected = {"requests", "tomli", "pydantic-core", "pytest",
                    "ruff", "coverage", "httpx"}
        self.assertEqual(self._deps(SAMPLE_PYPROJECT, fallback=True), expected)

    def test_fallback_inline_tables(self):
        text = ('[project]\nname = "demo"\n'
                'optional-dependencies = {dev = ["pytest>=8"]}\n'
                '[tool.poetry]\n'
                'dependencies = {python = "^3.10", flask = "^3.0"}\n')
        self.assertEqual(self._deps(text, fallback=True), {"pytest", "flask"})

    @unittest.skipIf(sys.version_info < (3, 11), "parity needs stdlib tomllib")
    def test_fallback_parity_with_tomllib(self):
        self.assertEqual(self._deps(SAMPLE_PYPROJECT, fallback=True),
                         self._deps(SAMPLE_PYPROJECT, fallback=False))

    def test_fallback_unclosed_array_does_not_crash(self):
        got = self._deps('[project]\ndependencies = ["requests', fallback=True)
        self.assertEqual(got, set())

class StandaloneSkills(unittest.TestCase):
    def test_skill_kernel_copies_in_sync(self):
        repo = Path(__file__).resolve().parents[1]
        kernel = (repo / "scripts" / "trim.py").read_bytes()
        for skill in ("context-diet", "log-squeeze", "fact-gate"):
            copy = repo / "skills" / skill / "scripts" / "trim.py"
            self.assertTrue(copy.exists(), f"{skill} missing standalone kernel")
            self.assertEqual(copy.read_bytes(), kernel, f"{skill} kernel drifted")
            self.assertIn("<skill-dir>/scripts/trim.py",
                          (repo / "skills" / skill / "SKILL.md").read_text())

    def test_standalone_copy_runs(self):
        repo = Path(__file__).resolve().parents[1]
        copy = repo / "skills" / "log-squeeze" / "scripts" / "trim.py"
        proc = subprocess.run([sys.executable, str(copy), "squeeze", "--json"],
                              input="ERROR boom\n", capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(json.loads(proc.stdout)["kind"], "generic")


class V024Regressions(unittest.TestCase):
    """v0.2.4: gate path/optional imports, squeeze CLI errors, manifests."""

    def _project(self, d, files):
        root = Path(d)
        for name, text in files.items():
            f = root / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text)
        return root

    def test_gate_relative_target_never_falls_back_to_cwd(self):
        with tempfile.TemporaryDirectory() as d:
            root = self._project(d, {"src/app.py": "import json\n"})
            # src/app.py exists under root; a missing one must stay missing
            # even if a same-named path exists relative to cwd.
            r = trim.gate_check(root, [Path("src/app.py"), Path("tests/test_trim.py")], [])
            self.assertFalse(r["ok"])
            self.assertTrue(any("missing path: tests/test_trim.py" in x
                                for x in r["problems"]))

    def test_optional_and_type_checking_imports_warn_only(self):
        with tempfile.TemporaryDirectory() as d:
            root = self._project(d, {"app.py": (
                "from typing import TYPE_CHECKING\n"
                "if TYPE_CHECKING:\n    import ghost_types\n"
                "try:\n    import ujson\nexcept ImportError:\n    import json\n"
                "try:\n    import yaml\nexcept ModuleNotFoundError:\n    yaml = None\n")})
            r = trim.gate_check(root, [root], [])
            self.assertTrue(r["ok"], r["problems"])
            joined = " ".join(r["warnings"])
            for mod in ("ghost_types", "ujson", "yaml"):
                self.assertIn(mod, joined)

    def test_hard_import_wins_over_optional_and_alias_needs_declaration(self):
        with tempfile.TemporaryDirectory() as d:
            root = self._project(d, {
                "app.py": "try:\n    import yaml\nexcept ImportError:\n    pass\nimport yaml\n",
                "requirements.txt": "pyyaml>=6\n"})
            r = trim.gate_check(root, [root], [])  # yaml -> declared pyyaml
            self.assertTrue(r["ok"], r["problems"])
            self.assertEqual(r["warnings"], [])
            (root / "requirements.txt").write_text("requests\n")
            r = trim.gate_check(root, [root], [])  # alias is not a free pass
            self.assertFalse(r["ok"])
            self.assertEqual(r["warnings"], [])  # hard wins, no warning copy

    def test_unrelated_except_does_not_make_import_optional(self):
        with tempfile.TemporaryDirectory() as d:
            root = self._project(d, {"app.py":
                "try:\n    import ghostpkg\nexcept ValueError:\n    pass\n"})
            r = trim.gate_check(root, [root], [])
            self.assertFalse(r["ok"])

    def test_requirements_include_and_egg(self):
        with tempfile.TemporaryDirectory() as d:
            root = self._project(d, {
                "requirements.txt": "-r base.txt\ngit+https://example.com/x.git#egg=cool-pkg\n",
                "base.txt": "-r requirements.txt\nflask==3\n"})  # cycle must not hang
            py_deps, _ = trim.declared_deps(root)
            self.assertIn("flask", py_deps)
            self.assertIn("cool-pkg", py_deps)
            self.assertNotIn("git", py_deps)

    def test_package_json_root_self_reference_and_workspace_filters(self):
        with tempfile.TemporaryDirectory() as d:
            root = self._project(d, {
                "package.json": json.dumps({"name": "my-lib",
                                            "workspaces": ["packages/*", "!packages/skip",
                                                           "**/nested"]}),
                "packages/a/package.json": json.dumps({"name": "@scope/a"}),
                "app.ts": "import x from 'my-lib'\nimport y from '@scope/a'\n"})
            r = trim.gate_check(root, [root], [])
            self.assertTrue(r["ok"], r["problems"])

    def test_squeeze_cli_errors(self):
        self.assertEqual(trim.main(["squeeze", "--", "no-such-cmd-trim-kit"]), 127)
        with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as f:
            f.write("ERROR boom\n")
            name = f.name
        self.assertEqual(trim.main(["squeeze", "--file", name, "--", "echo", "hi"]), 2)
        with self.assertRaises(SystemExit) as ctx:
            trim.main(["squeeze", "--max-lines", "-1"])
        self.assertEqual(ctx.exception.code, 2)

    def test_squeeze_failing_command_never_squeezes_to_silence(self):
        code = trim.main(["squeeze", "--", sys.executable, "-c",
                          "print('quiet detail one'); print('quiet detail two');"
                          "raise SystemExit(3)"])
        self.assertEqual(code, 3)
        report = trim._squeeze_report_with_fallback(
            "quiet detail one\nquiet detail two\n", "pytest", 60, 300, 3)
        self.assertIn("quiet detail two", "\n".join(report["lines"]))
        # explicit --max-lines 0 still keeps nothing
        report = trim._squeeze_report_with_fallback("quiet\n", "pytest", 0, 300, 3)
        self.assertEqual(report["lines"], [])

    def test_frontmatter_bom(self):
        fm = trim.parse_frontmatter("\ufeff---\nname: demo\ndescription: hi\n---\n")
        self.assertEqual(fm["name"], "demo")

    def test_diet_duplicates_skip_code_frontmatter_and_decorations(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            cmd = "python3 -m pip install some-very-long-package-name-here --quiet"
            (root / "AGENTS.md").write_text(
                f"```bash\n{cmd}\n```\n{'=' * 50}\n"
                "- Always run the full test suite before pushing any change.\n")
            (root / "CLAUDE.md").write_text(
                f"```bash\n{cmd}\n```\n{'=' * 50}\n"
                "1. always run the full test suite before pushing any change\n")
            r = trim.diet_scan(root)
            self.assertEqual(len(r["duplicates"]), 1)
            self.assertIn("always run the full test suite", r["duplicates"][0]["rule"])

    def test_diet_resident_tokens_counts_skill_description_only(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "AGENTS.md").write_text("word " * 200)
            skill = root / "s"
            skill.mkdir()
            (skill / "SKILL.md").write_text(
                "---\nname: demo\ndescription: short desc here\n---\n" + "body " * 200)
            r = trim.diet_scan(root)
            agents = next(f for f in r["files"] if f["path"] == "AGENTS.md")
            self.assertEqual(r["resident_tokens"],
                             agents["tokens"] + r["resident_description_tokens"])
            self.assertLess(r["resident_tokens"], r["total_tokens"])

    def test_squeeze_failed_git_diff_keeps_fatal(self):
        report = trim._squeeze_report_with_fallback(
            "fatal: ambiguous argument 'badref': unknown revision\n",
            "git", 60, 300, 128)
        self.assertIn("fatal:", "\n".join(report["lines"]))
        self.assertEqual(
            trim.detect_kind(["git", "diff", "tests/test_pytest.py"],
                             "diff --git a/x b/x\n--- FAIL"), "git")

    def test_gate_symbol_directory_or_empty_is_problem_not_crash(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "a.py").write_text("def foo():\n    pass\n")
            for spec in (".:foo", ":foo", "a.py:"):
                r = trim.gate_check(root, [], [spec])
                self.assertFalse(r["ok"], spec)
                self.assertTrue(r["problems"], spec)


class V026(unittest.TestCase):
    def test_estimate_tokens_dense_scripts(self):
        # Korean/fullwidth/emoji/CJK-ext used to count ~1/4 token each.
        for s in ("한국한국", "ＡＢＣＤ", "😀😀😀😀", "中文中文", "カタカナ"):
            self.assertEqual(trim.estimate_tokens(s), 4, s)
        self.assertEqual(trim.estimate_tokens("abcdefgh"), 2)

    def test_squeeze_git_rename_conflict_binary(self):
        out = trim.squeeze_git([
            "diff --git a/old.py b/new.py", "similarity index 90%",
            "rename from old.py", "rename to new.py",
            "diff --git a/x.py b/x.py", "<<<<<<< HEAD", "+a", "=======",
            "+b", ">>>>>>> branch",
            "diff --git a/logo.png b/logo.png",
            "Binary files a/logo.png and b/logo.png differ",
        ], 60)
        self.assertIn("old.py -> new.py", out)
        self.assertIn("conflict marker", out)
        self.assertIn("binary file", out)

    def test_gate_cli_exit_codes_and_json(self):
        # E16: gate CLI shell (argparse/exit/--json) had no coverage.
        script = Path(__file__).resolve().parents[1] / "scripts" / "trim.py"
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "a.py").write_text("import totally_made_up_lib\n")
            bad = subprocess.run([sys.executable, str(script), "gate",
                                  "--root", d, "--json", "a.py"],
                                 capture_output=True, text=True)
            self.assertEqual(bad.returncode, 2)
            self.assertFalse(json.loads(bad.stdout)["ok"])
            (root / "a.py").write_text("import os\n")
            good = subprocess.run([sys.executable, str(script), "gate",
                                   "--root", d, "--json", "a.py"],
                                  capture_output=True, text=True)
            self.assertEqual(good.returncode, 0)
            self.assertTrue(json.loads(good.stdout)["ok"])


if __name__ == "__main__":
    unittest.main()

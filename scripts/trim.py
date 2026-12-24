#!/usr/bin/env python3
"""token-trim-kit: trim before, squeeze during, verify after.

Zero-dependency, local-only, deterministic. Three subcommands:
  diet     audit always-on agent instructions (AGENTS.md / CLAUDE.md / SKILL.md)
  squeeze  compress noisy command output, keeping failures and summaries
  gate     verify imports, paths and symbols against the real project
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

VERSION = "0.1.1"
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]|\x1b\][^\x07]*\x07")


def estimate_tokens(text: str) -> int:
    """Rough, documented estimate: ~4 ASCII chars/token, ~1 token per CJK char."""
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff" or "\u3040" <= ch <= "\u30ff")
    rest = len(text) - cjk
    return cjk + (rest + 3) // 4


# ---------------------------------------------------------------- diet
DIET_NAMES = {"AGENTS.md", "CLAUDE.md", "SKILL.md", ".cursorrules", "GEMINI.md"}
SKIP_PARTS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".tox", ".mypy_cache"}


def parse_frontmatter(text: str) -> dict:
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end < 0:
        return {}
    out = {}
    for line in text[3:end].splitlines():
        m = re.match(r"^([\w-]+):\s*(.*)$", line)
        if m:
            out[m.group(1)] = m.group(2).strip().strip("\"'")
    return out


def diet_scan(root: Path) -> dict:
    files = []
    if root.is_file():
        candidates = [root]
    else:
        candidates = sorted(
            p for p in root.rglob("*")
            if p.is_file() and p.name in DIET_NAMES
            and not (set(p.relative_to(root).parts) & SKIP_PARTS)
        )
    line_owners: dict[str, set[str]] = defaultdict(set)
    for p in candidates:
        text = p.read_text(encoding="utf-8", errors="replace")
        fm = parse_frontmatter(text)
        rel = str(p.relative_to(root)) if root.is_dir() else p.name
        files.append({
            "path": rel,
            "name": fm.get("name", ""),
            "description_tokens": estimate_tokens(fm.get("description", "")),
            "lines": text.count("\n") + (1 if text else 0),
            "chars": len(text),
            "tokens": estimate_tokens(text),
        })
        for raw in text.splitlines():
            norm = re.sub(r"\s+", " ", raw.strip().lstrip("-*# ").lower())
            if len(norm) >= 40:  # only substantive rules count as duplicates
                line_owners[norm].add(rel)
    files.sort(key=lambda f: -f["tokens"])
    duplicates = [
        {"rule": rule[:120], "files": sorted(owners)}
        for rule, owners in line_owners.items() if len(owners) > 1
    ]
    duplicates.sort(key=lambda d: -len(d["files"]))
    total = sum(f["tokens"] for f in files)
    resident = sum(f["description_tokens"] for f in files)
    tips = []
    for f in files:
        if f["tokens"] > 2000:
            tips.append(f"{f['path']} is ~{f['tokens']} tokens; move detail behind a link or a skill.")
        if f["description_tokens"] > 60:
            tips.append(f"{f['path']} description is ~{f['description_tokens']} tokens; keep it to 1-2 sentences.")
    if duplicates:
        tips.append(f"{len(duplicates)} rule(s) repeat across files; keep one copy, delete the rest.")
    if not tips:
        tips.append("No bloat found: files are small, descriptions short, no repeated rules.")
    return {"files": files, "total_tokens": total, "resident_description_tokens": resident,
            "duplicates": duplicates, "tips": tips}


def cmd_diet(args) -> int:
    report = diet_scan(Path(args.path))
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0
    print(f"Always-on instruction bill: ~{report['total_tokens']} tokens "
          f"({len(report['files'])} files, descriptions ~{report['resident_description_tokens']} resident)")
    for f in report["files"]:
        label = f" [{f['name']}]" if f["name"] else ""
        print(f"  ~{f['tokens']:>6} tok  {f['lines']:>4} lines  {f['path']}{label}")
    if report["duplicates"]:
        print("Repeated rules:")
        for d in report["duplicates"][:10]:
            print(f"  x{len(d['files'])} {d['rule']}  ({', '.join(d['files'])})")
    print("Suggestions:")
    for t in report["tips"]:
        print(f"  - {t}")
    return 0


# ---------------------------------------------------------------- squeeze
KEEP = re.compile(
    r"(FAILED|ERROR|Error|error:|FAIL|✕|×|AssertionError|assert |Traceback|"
    r"^\s*E\s|warning|WARN|compiled|(?-i:(?<!\w)\d+ (?:passed|failed|skipped))|tests? (ran|passed|failed)|"
    r"Test Suites:|Tests:|Snapshots:|BUILD|✖|not ok|panic|Exception)", re.I)
NOISE = re.compile(
    r"(^\s*$|^\.+$|^\s*\d+%\||Downloading|Collecting |Requirement already|"
    r"^\s*PASS\s|^\s*✓|^\s*√|node_modules/|\(node:\d+\)|DeprecationWarning|"
    r"^\s*at\s+.*\(internal/|^\s*\d+ passing|^\s*[-=]{10,}\s*$)")


def clip_line(line: str, max_line_chars: int) -> str:
    if max_line_chars and len(line) > max_line_chars:
        return line[:max_line_chars] + f" ...[+{len(line) - max_line_chars} chars truncated]"
    return line


def squeeze_text(text: str, kind: str = "generic", max_lines: int = 60,
                 max_line_chars: int = 300) -> str:
    text = ANSI.sub("", text)
    lines = [clip_line(line, max_line_chars) for line in text.splitlines()]
    if kind == "git":
        return squeeze_git(lines, max_lines)
    kept: list[str] = []
    seen: Counter = Counter()
    context = 0
    for i, line in enumerate(lines):
        stripped = line.rstrip()
        if KEEP.search(stripped):
            context = 3  # keep a little context after a failure line
            seen[stripped] += 1
            if seen[stripped] == 1:
                kept.append(stripped)
            continue
        if NOISE.search(stripped):
            continue
        if context > 0:
            context -= 1
            if stripped not in kept[-3:]:
                kept.append(stripped)
            continue
        # generic: keep first occurrence of informative lines only
        if kind == "generic" and len(stripped) > 3 and seen[stripped] == 0:
            seen[stripped] += 1
            kept.append(stripped)
    repeated = [f"  (x{n}) {line}" for line, n in seen.items() if n > 2]
    out = kept[:max_lines]
    if len(kept) > max_lines:
        out.append(f"  ... {len(kept) - max_lines} more kept lines omitted")
    if repeated:
        out.append("Repeated lines (deduplicated):")
        out.extend(repeated[:10])
    header = f"[squeezed {len(lines)} -> {len(out)} lines]"
    return "\n".join([header] + out)


def squeeze_git(lines: list[str], max_lines: int) -> str:
    files, adds, dels, hunks = [], 0, 0, []
    seen_files: set[str] = set()

    def add_file(name: str) -> None:
        name = name.strip()
        if name and name not in seen_files:
            seen_files.add(name)
            files.append(name)

    for line in lines:
        if line.startswith("diff --git "):
            add_file(line.split(" b/", 1)[-1])
        elif line.startswith("@@"):
            hunks.append(line)
        elif line.startswith("+") and not line.startswith("+++"):
            adds += 1
        elif line.startswith("-") and not line.startswith("---"):
            dels += 1
        elif "|" in line and re.search(r"\d+\s*[+-]*\s*$", line):  # --stat row
            add_file(line.split("|", 1)[0])
    out = [f"[squeezed {len(lines)} -> summary] {len(files)} file(s), +{adds} -{dels}"]
    out.extend(f"  {f}" for f in files[:max_lines])
    if hunks:
        out.append(f"  {len(hunks)} hunk(s); first: {hunks[0]}")
    return "\n".join(out)


def detect_kind(command: list[str], text: str) -> str:
    joined = " ".join(command)
    for name in ("pytest", "jest", "vitest", "npm", "pnpm", "yarn"):
        if name in joined:
            return "npm" if name in ("npm", "pnpm", "yarn") else name
    if joined.startswith("git diff") or text.startswith("diff --git"):
        return "git"
    if "test session starts" in text or "short test summary" in text:
        return "pytest"
    if "Test Suites:" in text:
        return "jest"
    return "generic"


def cmd_squeeze(args) -> int:
    if args.command:
        proc = subprocess.run(args.command, capture_output=True, text=True)
        text, code = proc.stdout + proc.stderr, proc.returncode
        kind = args.kind or detect_kind(args.command, text)
    elif args.file:
        text, code = Path(args.file).read_text(encoding="utf-8", errors="replace"), 0
        kind = args.kind or detect_kind([], text)
    else:
        text, code = sys.stdin.read(), 0
        kind = args.kind or detect_kind([], text)
    print(squeeze_text(text, kind, args.max_lines, args.max_line_chars))
    return code  # never hide the real exit code


# ---------------------------------------------------------------- gate
PY_IMPORT = re.compile(r"^\s*(?:from|import)\s+([A-Za-z_][\w]*)", re.M)
JS_IMPORT = re.compile(r"""(?:from\s+|require\(\s*|import\s+)['"]([^'"]+)['"]""")


def declared_deps(root: Path) -> set[str]:
    deps: set[str] = set()
    pkg = root / "package.json"
    if pkg.exists():
        data = json.loads(pkg.read_text(encoding="utf-8", errors="replace"))
        for key in ("dependencies", "devDependencies", "peerDependencies"):
            deps.update((data.get(key) or {}).keys())
    for name in ("pyproject.toml", "requirements.txt", "requirements-dev.txt"):
        f = root / name
        if f.exists():
            for m in re.finditer(r"""['"]?([A-Za-z0-9_.-]+)\s*(?:[<>=!~;\['"]|$)""",
                                 f.read_text(encoding="utf-8", errors="replace"), re.M):
                deps.add(m.group(1).lower().replace("_", "-"))
    return deps


def gate_check(root: Path, targets: list[Path], symbols: list[str]) -> dict:
    deps = declared_deps(root)
    stdlib = getattr(sys, "stdlib_module_names", set())
    problems, checked = [], 0
    for target in targets:
        if not target.exists():
            problems.append(f"missing path: {target}")
            continue
        if target.is_dir():
            files = [p for p in target.rglob("*") if p.suffix in (".py", ".js", ".ts", ".tsx", ".jsx")
                     and "node_modules" not in p.parts]
        else:
            files = [target]
        for f in files:
            text = f.read_text(encoding="utf-8", errors="replace")
            if f.suffix == ".py":
                try:
                    tree = ast.parse(text)
                    mods = set()
                    for node in ast.walk(tree):
                        if isinstance(node, ast.Import):
                            mods.update(a.name.split(".")[0] for a in node.names)
                        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                            mods.add(node.module.split(".")[0])
                except SyntaxError:
                    mods = set(PY_IMPORT.findall(text))
                for mod in sorted(mods):
                    checked += 1
                    local = (root / f"{mod}.py").exists() or (root / mod).is_dir() \
                        or (f.parent / f"{mod}.py").exists()
                    if mod not in stdlib and not local and mod.lower().replace("_", "-") not in deps:
                        problems.append(f"{f}: import '{mod}' is not stdlib, local, or declared")
            else:
                for spec in JS_IMPORT.findall(text):
                    checked += 1
                    if spec.startswith((".", "/")):
                        base = (f.parent / spec)
                        if not any(base.with_suffix(s).exists() for s in (".js", ".ts", ".tsx", ".jsx", "")) \
                                and not base.exists():
                            problems.append(f"{f}: relative import '{spec}' does not exist")
                    else:
                        pkg_name = "/".join(spec.split("/")[:2]) if spec.startswith("@") else spec.split("/")[0]
                        if pkg_name not in deps:
                            problems.append(f"{f}: package '{pkg_name}' is not declared in package.json")
    for spec in symbols:
        if ":" not in spec:
            problems.append(f"bad --symbol '{spec}', expected path:name")
            continue
        path_str, name = spec.rsplit(":", 1)
        p = Path(path_str)
        if not p.exists():
            problems.append(f"missing path for symbol: {path_str}")
        elif not re.search(rf"\b(?:def|class|function|const|let|var)\s+{re.escape(name)}\b",
                           p.read_text(encoding="utf-8", errors="replace")):
            problems.append(f"symbol '{name}' not found in {path_str}")
        else:
            checked += 1
    return {"ok": not problems, "checked": checked, "problems": problems}


def cmd_gate(args) -> int:
    targets = [Path(t) for t in args.targets] or [Path(".")]
    report = gate_check(Path(args.root), targets, args.symbol or [])
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    elif report["ok"]:
        print(f"fact-gate: OK ({report['checked']} imports/symbols verified)")
    else:
        print("fact-gate: FAILED")
        for p in report["problems"]:
            print(f"  - {p}")
    return 0 if report["ok"] else 2


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="trim", description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("diet", help="audit always-on instruction files")
    p.add_argument("path", nargs="?", default=".")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_diet)

    p = sub.add_parser("squeeze", help="compress noisy output; exit code preserved")
    p.add_argument("--kind", choices=["pytest", "jest", "vitest", "npm", "git", "generic"])
    p.add_argument("--file")
    p.add_argument("--max-lines", type=int, default=60)
    p.add_argument("--max-line-chars", type=int, default=300,
                   help="clip single lines longer than this (0 = no clip)")
    p.add_argument("command", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_squeeze)

    p = sub.add_parser("gate", help="verify imports/paths/symbols are real")
    p.add_argument("--root", default=".")
    p.add_argument("--symbol", action="append")
    p.add_argument("--json", action="store_true")
    p.add_argument("targets", nargs="*")
    p.set_defaults(func=cmd_gate)

    args = parser.parse_args(argv)
    if getattr(args, "command", None) and args.command[:1] == ["--"]:
        args.command = args.command[1:]
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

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
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

VERSION = "0.2.6"
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]|\x1b\][^\x07]*\x07")


def _is_dense_token_char(ch: str) -> bool:
    """Chars that cost ~1 token each, not ~1/4: CJK (incl. Ext-A/B+ and
    compatibility), kana, Hangul, fullwidth forms and emoji. Counting
    only U+4E00-9FFF + kana undercounted Korean/fullwidth/emoji ~4x."""
    cp = ord(ch)
    return (0x3000 <= cp <= 0x30FF or 0x3400 <= cp <= 0x4DBF
            or 0x4E00 <= cp <= 0x9FFF or 0xF900 <= cp <= 0xFAFF
            or 0x1100 <= cp <= 0x11FF or 0x3130 <= cp <= 0x318F
            or 0xAC00 <= cp <= 0xD7AF or 0xFF00 <= cp <= 0xFFEF
            or 0x1F300 <= cp <= 0x1FAFF or 0x20000 <= cp <= 0x2FA1F)


def estimate_tokens(text: str) -> int:
    """Rough, documented estimate: ~4 ASCII chars/token, ~1 token per
    dense (CJK/kana/Hangul/fullwidth/emoji) char."""
    dense = sum(1 for ch in text if _is_dense_token_char(ch))
    rest = len(text) - dense
    return dense + (rest + 3) // 4


# ---------------------------------------------------------------- diet
DIET_NAMES = {"AGENTS.md", "CLAUDE.md", "SKILL.md", ".cursorrules", "GEMINI.md"}
SKIP_PARTS = {".git", ".hg", ".svn", "node_modules", ".venv", "venv",
              "__pycache__", "dist", "build", ".tox", ".nox", ".mypy_cache",
              "target", ".next", ".nuxt", ".output", "out", ".turbo",
              ".cache", ".pytest_cache", ".ruff_cache", "coverage",
              "htmlcov", ".pnpm-store", ".yarn", ".svelte-kit"}


def _walk_files(root: Path):
    """Yield files under root, pruning SKIP_PARTS dirs instead of walking
    into them and filtering afterwards (rglob still stats every file in
    node_modules/.venv/.git). Symlinked dirs are not followed."""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_PARTS)
        for name in sorted(filenames):
            yield Path(dirpath) / name


def parse_frontmatter(text: str) -> dict:
    text = text.removeprefix("\ufeff")  # UTF-8 BOM from Windows editors
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end < 0:
        return {}
    out = {}
    lines = text[3:end].splitlines()
    i = 0
    while i < len(lines):
        m = re.match(r"^([\w-]+):\s*(.*)$", lines[i])
        if not m:
            i += 1
            continue
        key, val = m.group(1), m.group(2).strip()
        if val in (">", ">-", "|", "|-"):  # folded/literal block scalar
            block = []
            i += 1
            while i < len(lines) and (lines[i].startswith((" ", "\t")) or not lines[i].strip()):
                block.append(lines[i].strip())
                i += 1
            out[key] = " ".join(x for x in block if x)
            continue
        out[key] = val.strip("\"'")
        i += 1
    return out


def diet_scan(root: Path) -> dict:
    if not root.exists():
        raise FileNotFoundError(f"no such path: {root}")
    files = []
    if root.is_file():
        candidates = [root]
    else:
        candidates = sorted(p for p in _walk_files(root)
                              if p.name in DIET_NAMES)
    line_owners: dict[str, set[str]] = defaultdict(set)
    seen_real: set[Path] = set()
    resident_total = 0
    for p in candidates:
        real = p.resolve()  # AGENTS.md -> CLAUDE.md symlinks count once
        if real in seen_real:
            continue
        seen_real.add(real)
        text = p.read_text(encoding="utf-8", errors="replace")
        fm = parse_frontmatter(text)
        rel = p.relative_to(root).as_posix() if root.is_dir() else p.name
        desc_tokens = estimate_tokens(fm.get("description", ""))
        file_tokens = estimate_tokens(text)
        files.append({
            "path": rel,
            "name": fm.get("name", ""),
            "description_tokens": desc_tokens,
            "lines": text.count("\n") + (1 if text else 0),
            "chars": len(text),
            "tokens": file_tokens,
        })
        # SKILL.md bodies load on demand; only the description is resident.
        # AGENTS/CLAUDE/GEMINI/.cursorrules are always-on in full.
        resident_total += desc_tokens if p.name == "SKILL.md" else file_tokens
        body = text.splitlines()
        if body and body[0].removeprefix("\ufeff").strip() == "---":
            for i in range(1, len(body)):  # skip YAML frontmatter
                if body[i].strip() in ("---", "..."):
                    body = body[i + 1:]
                    break
        fence = None
        for raw in body:
            stripped = raw.lstrip()
            if stripped.startswith(("```", "~~~")):
                marker = stripped[:3]
                fence = None if fence == marker else (fence or marker)
                continue
            if fence:  # shared install commands are not repeated rules
                continue
            norm = raw.strip().lower()
            norm = re.sub(r"^(?:[-*+#>]|\d+[.)])\s+", "", norm)
            norm = re.sub(r"\s+", " ", norm).strip().rstrip(".;:。；")
            if len(norm) >= 40 and re.search(r"[0-9a-z\u4e00-\u9fff\u3040-\u30ff]", norm):
                line_owners[norm].add(rel)
    files.sort(key=lambda f: -f["tokens"])
    duplicates = [
        {"rule": rule[:120], "files": sorted(owners)}
        for rule, owners in line_owners.items() if len(owners) > 1
    ]
    duplicates.sort(key=lambda d: (-len(d["files"]), d["rule"]))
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
    if not files:
        tips.append("No instruction files found under this path.")
    elif not tips:
        tips.append("No bloat found: files are small, descriptions short, no repeated rules.")
    return {"files": files, "total_tokens": total, "resident_description_tokens": resident,
            "resident_tokens": resident_total, "duplicates": duplicates, "tips": tips}


def cmd_diet(args) -> int:
    try:
        report = diet_scan(Path(args.path))
    except FileNotFoundError as exc:
        print(f"diet: {exc}", file=sys.stderr)
        return 2
    budget = getattr(args, "max_tokens", None)
    over = budget is not None and report["total_tokens"] > budget
    if budget is not None:
        report["budget"] = {"max_tokens": budget, "over_budget": over}
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 1 if over else 0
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
    if over:
        print(f"diet: OVER BUDGET ~{report['total_tokens']} > {budget} tokens")
        return 1
    if budget is not None:
        print(f"diet: within budget (~{report['total_tokens']} <= {budget} tokens)")
    return 0


# ---------------------------------------------------------------- squeeze
# Scoped case-insensitive groups only: flag negation needs Python 3.11+, and
# this kit promises 3.10+. Tokens whose lowercase form is ordinary chatter
# stay case-sensitive OUTSIDE the (?i:...) groups: WARN/WARNING/Warning:,
# "N passed" stats, pytest's "E " prefix, traceback File lines, gradle
# BUILD (\b so "building wheel" does not match), go's ^FAIL.
KEEP = re.compile(
    r"(?i:FAILED|ERROR|FAIL|✕|×|AssertionError|assert |Traceback|compiled|"
    r"tests? (ran|passed|failed)|Test Suites:|Tests:|Snapshots:|✖|not ok|"
    r"panic|Exception|npm ERR!|^\s*●\s|Expected:|Received:|--- FAIL|"
    r"error\[|test result: FAILED|^\s*✗)"
    r"|Error|error:|WARN|WARNING|Warning:|"
    r"(?<!\w)\d+ (?:passed|failed|skipped|PASSED|FAILED|SKIPPED)|"
    r"^\s*E\s|^\s*File \"|^FAIL\s|\bBUILD\b")
NOISE = re.compile(
    r"(^\s*$|^\.+$|^\s*\d+%\||Downloading|Collecting |Requirement already|"
    r"^\s*PASS\s|^\s*✓|^\s*√|node_modules/|\(node:\d+\)|DeprecationWarning|"
    r"^\s*at\s+.*\(internal/|^\s*\d+ passing|^\s*[-=]{10,}\s*$)")


def clip_line(line: str, max_line_chars: int) -> str:
    if max_line_chars and len(line) > max_line_chars:
        return line[:max_line_chars] + f" ...[+{len(line) - max_line_chars} chars truncated]"
    return line


def squeeze_report(text: str, kind: str = "generic", max_lines: int = 60,
                   max_line_chars: int = 300) -> dict:
    raw = ANSI.sub("", text)
    raw_lines = raw.splitlines()
    truncated = sum(1 for line in raw_lines
                    if max_line_chars and len(line) > max_line_chars)
    lines = [clip_line(line, max_line_chars) for line in raw_lines]
    if kind == "git":
        body = squeeze_git(lines, max_lines).splitlines()
        return {"kind": kind, "raw_lines": len(raw_lines), "kept_lines": len(body),
                "omitted_lines": squeeze_git.omitted, "truncated_lines": truncated,
                "raw_tokens": estimate_tokens(raw),
                "kept_tokens": estimate_tokens("\n".join(body)), "lines": body}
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
    omitted = 0
    max_lines = max(0, max_lines)
    if len(kept) > max_lines:  # keep head AND tail: summaries live at the end
        head = max_lines // 2
        tail = max_lines - head
        omitted = len(kept) - max_lines
        # kept[-0:] is the whole list; max_lines=0 must keep nothing
        out = (kept[:head] + [f"  ... {omitted} more kept lines omitted"]
               + (kept[-tail:] if tail else []))
    else:
        out = list(kept)
    if repeated:
        out.append("Repeated lines (deduplicated, first 10 shown in order of appearance):")
        out.extend(repeated[:10])
    return {"kind": kind, "raw_lines": len(raw_lines), "kept_lines": len(out),
            "omitted_lines": omitted, "truncated_lines": truncated,
            "raw_tokens": estimate_tokens(raw),
            "kept_tokens": estimate_tokens("\n".join(out)), "lines": out}


def squeeze_text(text: str, kind: str = "generic", max_lines: int = 60,
                 max_line_chars: int = 300) -> str:
    report = squeeze_report(text, kind, max_lines, max_line_chars)
    if kind == "git":
        return "\n".join(report["lines"])
    header = f"[squeezed {report['raw_lines']} -> {len(report['lines'])} lines]"
    return "\n".join([header] + report["lines"])


def squeeze_git(lines: list[str], max_lines: int) -> str:
    files, adds, dels, hunks = [], 0, 0, []
    seen_files: set[str] = set()
    rename_map: dict[str, str] = {}
    pending_from: str | None = None
    conflicts = binary = 0

    def add_file(name: str) -> None:
        name = name.strip()
        if name and name not in seen_files:
            seen_files.add(name)
            files.append(name)

    for line in lines:
        if line.startswith("diff --git "):
            pending_from = None
            add_file(line.split(" b/", 1)[-1])
        elif line.startswith(("rename from ", "copy from ")):
            pending_from = line.split(" from ", 1)[1].strip()
        elif line.startswith(("rename to ", "copy to ")):
            new = line.split(" to ", 1)[1].strip()
            if pending_from:
                rename_map[new] = pending_from
            pending_from = None
            add_file(new)
        elif line.startswith(("<<<<<<<", ">>>>>>>", "|||||||")) or \
                line.startswith(("diff --cc ", "* Unmerged path ")):
            conflicts += 1  # never squeeze away a merge conflict
        elif line.startswith("Binary files ") or line.startswith("GIT binary patch") or \
                ("| Bin " in line and line.rstrip().endswith("bytes")):
            binary += 1
            if "| Bin " in line:
                add_file(line.split("|", 1)[0])
        elif line.startswith("@@"):
            hunks.append(line)
        elif line.startswith("+") and not line.startswith("+++"):
            adds += 1
        elif line.startswith("-") and not line.startswith("---"):
            dels += 1
        elif "|" in line and re.search(r"\d+\s*[+-]*\s*$", line):  # --stat row
            add_file(line.split("|", 1)[0])
    max_lines = max(0, max_lines)
    squeeze_git.omitted = max(0, len(files) - max_lines)
    out = [f"[squeezed {len(lines)} -> summary] {len(files)} file(s), +{adds} -{dels}"]
    out.extend(f"  {rename_map[f]} -> {f}" if f in rename_map else f"  {f}"
               for f in files[:max_lines])
    if conflicts:
        out.append(f"  {conflicts} conflict marker(s) present")
    if binary:
        out.append(f"  {binary} binary file(s) changed")
    if squeeze_git.omitted:
        out.append(f"  ... {squeeze_git.omitted} more file(s) omitted")
    if hunks:
        out.append(f"  {len(hunks)} hunk(s); first: {hunks[0]}")
    return "\n".join(out)


def detect_kind(command: list[str], text: str) -> str:
    joined = " ".join(command)
    if re.search(r"(?:^|\s)go\s+test\b", joined):  # not "cargo test"
        return "go"
    if joined.startswith("git diff") or text.startswith("diff --git"):
        return "git"  # before filename/content substrings like "pytest"
    for name in ("pytest", "jest", "vitest", "npm", "pnpm", "yarn", "cargo"):
        if name in joined:
            return "npm" if name in ("npm", "pnpm", "yarn") else name
    if "--- FAIL" in text or "FAIL\t" in text:
        return "go"
    if "test result:" in text or "panicked at" in text:
        return "cargo"
    if "test session starts" in text or "short test summary" in text:
        return "pytest"
    if "Test Suites:" in text:
        return "jest"
    return "generic"


def _squeeze_report_with_fallback(text, kind, max_lines, max_line_chars, code):
    """A failing command must never squeeze to silence: when nothing was
    kept (and the user did not ask for 0 lines), show the tail instead."""
    report = squeeze_report(text, kind, max_lines, max_line_chars)
    if code != 0 and kind == "git" and max_lines > 0:
        # A failed git diff (bad ref) has no diff to summarize; never
        # swallow its fatal: line behind an empty summary.
        tail = [clip_line(line.rstrip(), max_line_chars)
                for line in ANSI.sub("", text).splitlines()
                if line.strip() and not line.startswith(
                    ("diff --git", "@@", "+", "-", "index ", "---", "+++"))]
        tail = [line for line in tail[-15:] if line not in report["lines"]]
        if tail:
            report["lines"] = report["lines"] + tail
            report["kept_lines"] = len(report["lines"])
            report["kept_tokens"] = estimate_tokens("\n".join(report["lines"]))
    if code != 0 and kind != "git" and max_lines > 0 and not report["lines"]:
        tail = [clip_line(line.rstrip(), max_line_chars)
                for line in ANSI.sub("", text).splitlines() if line.strip()]
        if tail:
            tail = tail[-15:]
            report["lines"] = (["[no failure lines matched; showing last "
                                f"{len(tail)} line(s)]"] + tail)
            report["kept_lines"] = len(report["lines"])
            report["kept_tokens"] = estimate_tokens("\n".join(report["lines"]))
    return report


def cmd_squeeze(args) -> int:
    if args.file and args.command:
        print("squeeze: --file and a command are mutually exclusive", file=sys.stderr)
        return 2
    if args.command:
        try:
            proc = subprocess.run(args.command, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace")
        except OSError as exc:  # command not found / not executable
            print(f"squeeze: cannot run {args.command[0]!r}: {exc.strerror or exc}",
                  file=sys.stderr)
            return 127
        text, code = proc.stdout + proc.stderr, proc.returncode
        kind = args.kind or detect_kind(args.command, text)
    elif args.file:
        if not Path(args.file).exists():
            print(f"squeeze: no such file: {args.file}", file=sys.stderr)
            return 2
        text, code = Path(args.file).read_text(encoding="utf-8", errors="replace"), 0
        kind = args.kind or detect_kind([], text)
    else:
        buffer = getattr(sys.stdin, "buffer", None)
        text = (buffer.read().decode("utf-8", "replace") if buffer is not None
                else sys.stdin.read())
        code = 0
        kind = args.kind or detect_kind([], text)
    report = _squeeze_report_with_fallback(text, kind, args.max_lines,
                                           args.max_line_chars, code)
    if args.json:
        report["exit_code"] = code
        print(json.dumps(report, indent=2, ensure_ascii=False))
    elif kind == "git":
        print("\n".join(report["lines"]))
    else:
        print("\n".join([f"[squeezed {report['raw_lines']} -> "
                          f"{len(report['lines'])} lines]"] + report["lines"]))
    return code  # never hide the real exit code


# ---------------------------------------------------------------- gate
PY_IMPORT = re.compile(r"^\s*(?:from|import)\s+([A-Za-z_][\w]*)", re.M)
JS_IMPORT = re.compile(
    r"""(?:from\s+|require\(\s*|import\s*\(\s*|import\s+)['"]([^'"]+)['"]""")
NODE_BUILTINS = {
    "assert", "async_hooks", "buffer", "child_process", "cluster", "console",
    "constants", "diagnostics_channel",
    "crypto", "dgram", "dns", "domain", "events", "fs", "http", "http2",
    "https", "inspector", "module", "net", "os", "path", "perf_hooks",
    "process", "punycode", "querystring", "readline", "repl", "stream",
    "sea", "sqlite", "string_decoder", "sys", "test", "timers", "tls",
    "trace_events", "tty", "url", "util", "v8", "vm", "wasi",
    "worker_threads", "zlib",
}
JS_SUFFIXES = (".js", ".ts", ".tsx", ".jsx", ".mjs", ".cjs", ".mts", ".cts", ".json")


def _py_dep_name(spec: str) -> str:
    m = re.match(r"\s*([A-Za-z0-9_.-]+)", spec)
    return m.group(1).lower().replace("_", "-") if m else ""


def _deps_from_package_json(pkg: Path, js_deps: set[str], depth: int = 0) -> None:
    try:
        data = json.loads(pkg.read_text(encoding="utf-8", errors="replace"))
    except (json.JSONDecodeError, OSError):
        return  # a broken manifest must not crash the gate
    if not isinstance(data, dict):
        return
    if isinstance(data.get("name"), str):
        # root package self-reference and workspace siblings are importable
        js_deps.add(data["name"])
    for key in ("dependencies", "devDependencies", "peerDependencies",
                "optionalDependencies", "bundledDependencies"):
        value = data.get(key)
        if isinstance(value, dict):
            js_deps.update(value.keys())
        elif isinstance(value, list):
            js_deps.update(str(v) for v in value)
    if depth == 0:  # npm/yarn workspaces: sibling names + their deps count
        ws = data.get("workspaces")
        patterns = ws if isinstance(ws, list) else (
            ws.get("packages", []) if isinstance(ws, dict) else [])
        for pattern in patterns:
            if not isinstance(pattern, str) or pattern.startswith("!") \
                    or "**" in pattern or "node_modules" in Path(pattern).parts:
                continue  # negations / recursive globs would scan node_modules
            for child in sorted(pkg.parent.glob(pattern.rstrip("/") + "/package.json")):
                _deps_from_package_json(child, js_deps, depth=1)


def _scan_toml_tokens(text: str) -> list:
    """Minimal TOML tokenizer for the Python 3.10 fallback: strings (all
    four forms), # comments, []{}.,= punctuation and bare keys. Anything
    else (numbers, dates, operators) is skipped - dependency names only
    ever live in strings or bare keys."""
    tokens, i, n = [], 0, len(text)
    while i < n:
        ch = text[i]
        if ch in " \t\r":
            i += 1
        elif ch == "#":
            nl = text.find("\n", i)
            i = n if nl < 0 else nl
        elif ch == "\n":
            tokens.append(("NL", "\n"))
            i += 1
        elif ch in "[]{},=.":
            tokens.append((ch, ch))
            i += 1
        elif text[i:i + 3] in ('"""', "'''"):
            q = text[i:i + 3]
            i += 3
            buf = []
            while i < n and text[i:i + 3] != q:
                if q == '"""' and text[i] == "\\" and i + 1 < n:
                    buf.append(text[i + 1])
                    i += 2
                else:
                    buf.append(text[i])
                    i += 1
            if i < n:  # unterminated string: drop it, do not pollute deps
                i += 3
                tokens.append(("STR", "".join(buf)))
        elif ch in ('"', "'"):
            q = ch
            i += 1
            buf = []
            while i < n and text[i] not in (q, "\n"):
                if q == '"' and text[i] == "\\" and i + 1 < n:
                    buf.append(text[i + 1])
                    i += 2
                else:
                    buf.append(text[i])
                    i += 1
            if i < n and text[i] == q:
                i += 1
                tokens.append(("STR", "".join(buf)))
        elif ch.isalnum() or ch in "_-":
            j = i
            while j < n and (text[j].isalnum() or text[j] in "_-"):
                j += 1
            tokens.append(("BARE", text[i:j]))
            i = j
        else:
            i += 1
    return tokens


def _deps_from_pyproject_fallback(text: str, py_deps: set[str]) -> None:
    """Python 3.10 (no tomllib): section state machine over TOML tokens,
    reading exactly the four dependency sources the tomllib branch reads:
    [project] dependencies, [project.optional-dependencies] groups,
    [dependency-groups] groups and [tool.poetry.dependencies] keys.
    Comments, extras brackets (requests[socks]) and quoted markers
    (python_version < '3.11') cannot truncate or pollute the result."""
    toks = _scan_toml_tokens(text)
    i, n, section = 0, len(toks), ""

    def skip_value(i):
        depth = 0
        while i < n and (depth > 0 or toks[i][0] != "NL"):
            if toks[i][0] in ("[", "{"):
                depth += 1
            elif toks[i][0] in ("]", "}"):
                depth = max(0, depth - 1)
            i += 1
        return i

    def collect_array(i):
        # toks[i] == "[": dep specs are the strings at depth 1; nested
        # tables like {include-group = "dev"} sit deeper and are skipped
        depth, i = 1, i + 1
        while i < n and depth > 0:
            kind, val = toks[i]
            if kind in ("[", "{"):
                depth += 1
            elif kind in ("]", "}"):
                depth -= 1
            elif depth == 1 and kind == "STR" and (name := _py_dep_name(val)):
                py_deps.add(name)
            i += 1
        return i

    while i < n:
        kind, val = toks[i]
        if kind == "NL":
            i += 1
            continue
        if kind == "[":  # [section] header; [[array-of-tables]] reads nothing
            if i + 1 < n and toks[i + 1][0] == "[":
                section = ""
                i = skip_value(i)
                continue
            i += 1
            parts = []
            while i < n and toks[i][0] not in ("]", "NL"):
                if toks[i][0] in ("BARE", "STR"):
                    parts.append(toks[i][1])
                i += 1
            section = ".".join(parts)
            i = skip_value(i)
            continue
        if kind in ("BARE", "STR"):
            parts = [val]
            i += 1
            while i + 1 < n and toks[i][0] == "." and toks[i + 1][0] in ("BARE", "STR"):
                parts.append(toks[i + 1][1])
                i += 2
            if i >= n or toks[i][0] != "=":
                i = skip_value(i)
                continue
            i += 1  # skip '='
            if section == "tool.poetry.dependencies" and len(parts) == 1:
                if parts[0].lower() != "python":
                    py_deps.add(parts[0].lower().replace("_", "-"))
                i = skip_value(i)
            elif (section in ("project.optional-dependencies", "dependency-groups")
                    or (section == "project" and parts == ["dependencies"])):
                i = collect_array(i) if i < n and toks[i][0] == "[" else skip_value(i)
            elif section == "project" and parts == ["optional-dependencies"] \
                    and i < n and toks[i][0] == "{":
                # inline form: optional-dependencies = {dev = ["pytest"]}
                stack, i = ["{"], i + 1
                while i < n and stack:
                    k2, v2 = toks[i]
                    if k2 in ("[", "{"):
                        stack.append(k2)
                    elif k2 in ("]", "}"):
                        stack.pop()
                    elif stack == ["{", "["] and k2 == "STR" \
                            and (name := _py_dep_name(v2)):
                        py_deps.add(name)
                    i += 1
            elif (parts == ["tool", "poetry", "dependencies"]
                    or (section == "tool.poetry" and parts == ["dependencies"])) \
                    and i < n and toks[i][0] == "{":
                # inline form: dependencies = {requests = "^2.31"}
                depth, i = 1, i + 1
                while i < n and depth > 0:
                    k2, v2 = toks[i]
                    if k2 in ("[", "{"):
                        depth += 1
                    elif k2 in ("]", "}"):
                        depth -= 1
                    elif depth == 1 and k2 in ("BARE", "STR") \
                            and i + 1 < n and toks[i + 1][0] == "=" \
                            and v2.lower() != "python":
                        py_deps.add(v2.lower().replace("_", "-"))
                    i += 1
            else:
                i = skip_value(i)
            continue
        i += 1


def _deps_from_pyproject(f: Path, py_deps: set[str]) -> None:
    text = f.read_text(encoding="utf-8", errors="replace")
    try:
        import tomllib
    except ModuleNotFoundError:  # Python 3.10: TOML subset state machine
        _deps_from_pyproject_fallback(text, py_deps)
        return
    try:
        data = tomllib.loads(text)
    except Exception:
        return
    project = data.get("project") or {}
    specs = list(project.get("dependencies") or [])
    for group in (project.get("optional-dependencies") or {}).values():
        specs.extend(group or [])
    for group in (data.get("dependency-groups") or {}).values():
        specs.extend(x for x in (group or []) if isinstance(x, str))
    poetry = ((data.get("tool") or {}).get("poetry") or {}).get("dependencies") or {}
    py_deps.update(k.lower().replace("_", "-") for k in poetry if k.lower() != "python")
    for spec in specs:
        if isinstance(spec, str) and (name := _py_dep_name(spec)):
            py_deps.add(name)


def _deps_from_requirements(f: Path, py_deps: set[str], seen: set) -> None:
    """requirements file: follow -r includes (cycle-safe), honour #egg=
    names on VCS/URL lines, ignore comments and other options."""
    try:
        real = f.resolve()
    except OSError:
        return
    if real in seen or not f.exists():
        return
    seen.add(real)
    for raw in f.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        egg = re.search(r"#egg=([A-Za-z0-9_.-]+)", line)
        if egg:  # git+https://...#egg=name declares name, not "git"
            py_deps.add(egg.group(1).lower().replace("_", "-"))
            continue
        line = line.split(" #", 1)[0].strip()
        if not line or line.startswith("#"):
            continue
        inc = re.match(r"(?:-r|--requirement)[= ]\s*(\S+)", line)
        if inc:
            _deps_from_requirements(f.parent / inc.group(1), py_deps, seen)
            continue
        if line.startswith("-"):
            continue  # -e/--index-url/... without #egg= declare nothing
        if dep := _py_dep_name(line):
            py_deps.add(dep)


def declared_deps(root: Path) -> tuple[set[str], set[str]]:
    """(python deps, js deps) declared in manifests directly under root."""
    py_deps: set[str] = set()
    js_deps: set[str] = set()
    pkg = root / "package.json"
    if pkg.exists():
        _deps_from_package_json(pkg, js_deps)
    if (root / "pyproject.toml").exists():
        _deps_from_pyproject(root / "pyproject.toml", py_deps)
    for name in ("requirements.txt", "requirements-dev.txt"):
        f = root / name
        if f.exists():
            _deps_from_requirements(f, py_deps, set())
    return py_deps, js_deps


def _deps_for_file(f: Path, root: Path, cache: dict) -> tuple[set[str], set[str]]:
    """Manifests from the file's directory up to root (monorepo subpackages)."""
    py_deps, js_deps = set(), set()
    dirs = []
    root = root.resolve()
    d = f.resolve().parent
    while True:
        dirs.append(d)
        if d == root or root not in d.parents:
            break
        d = d.parent
    for d in dirs:
        if d not in cache:
            cache[d] = declared_deps(d)
        py_deps |= cache[d][0]
        js_deps |= cache[d][1]
    return py_deps, js_deps


def _resolve_under(root: Path, target: Path) -> Path:
    # Relative targets are always under --root; never fall back to cwd,
    # or `gate --root elsewhere src/app.py` silently checks the wrong tree.
    return target if target.is_absolute() else root / target


def _is_local_py(mod: str, f: Path, root: Path) -> bool:
    bases = [root, root / "src", root / "scripts", f.parent, f.parent / "src"]
    d = f.parent
    while root in d.parents:  # ancestors up to root, incl. their src/ layouts
        bases += [d, d / "src", d / "scripts"]
        d = d.parent
    return any((b / f"{mod}.py").exists() or (b / mod).is_dir() for b in bases)


def _js_target_exists(base: Path) -> bool:
    if base.exists() and base.is_file():
        return True
    candidates = [base.with_suffix(sfx) for sfx in JS_SUFFIXES]
    if base.suffix in (".js", ".mjs", ".cjs"):  # TS ESM: ./foo.js means foo.ts
        candidates += [base.with_suffix(sfx) for sfx in (".ts", ".tsx", ".mts")]
    candidates += [base / f"index{sfx}" for sfx in JS_SUFFIXES]
    return any(c.exists() for c in candidates)


# Import name -> distribution name(s); mapping only, the distribution must
# still be declared (an alias is never a free pass).
PY_IMPORT_ALIASES = {
    "yaml": {"pyyaml"}, "cv2": {"opencv-python", "opencv-python-headless"},
    "pil": {"pillow"}, "sklearn": {"scikit-learn"},
    "bs4": {"beautifulsoup4"}, "dotenv": {"python-dotenv"},
    "dateutil": {"python-dateutil"},
}
_IMPORT_ERROR_NAMES = {"ImportError", "ModuleNotFoundError", "Exception",
                       "BaseException"}


def _py_declared(mod: str, py_deps: set[str]) -> bool:
    norm = mod.lower().replace("_", "-")
    return norm in py_deps or bool(PY_IMPORT_ALIASES.get(mod.lower(), set()) & py_deps)


def _is_type_checking(test) -> bool:
    return (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or \
        (isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING")


def _handler_catches_import_error(handler) -> bool:
    if handler.type is None:  # bare except:
        return True
    names = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    return any((isinstance(n, ast.Name) and n.id in _IMPORT_ERROR_NAMES) or
               (isinstance(n, ast.Attribute) and n.attr in _IMPORT_ERROR_NAMES)
               for n in names)


def _collect_py_imports(tree) -> tuple[set[str], set[str]]:
    """(hard, optional) top-level import names. Imports guarded by
    try/except ImportError (or broader) or under `if TYPE_CHECKING:` are
    optional: undeclared ones warn instead of failing the gate. A hard
    import of the same module anywhere wins over the optional one."""
    hard, optional = set(), set()

    def visit(node, is_optional):
        if isinstance(node, ast.Import):
            (optional if is_optional else hard).update(
                a.name.split(".")[0] for a in node.names)
            return
        if isinstance(node, ast.ImportFrom):
            if node.module and node.level == 0:
                (optional if is_optional else hard).add(node.module.split(".")[0])
            return
        if isinstance(node, ast.Try):
            guarded = is_optional or any(
                _handler_catches_import_error(h) for h in node.handlers)
            for child in node.body:
                visit(child, guarded)
            for handler in node.handlers:
                for child in handler.body:
                    visit(child, guarded)
            for child in node.orelse + node.finalbody:
                visit(child, is_optional)
            return
        if isinstance(node, ast.If) and _is_type_checking(node.test):
            for child in node.body:
                visit(child, True)
            for child in node.orelse:
                visit(child, is_optional)
            return
        for child in ast.iter_child_nodes(node):
            visit(child, is_optional)

    visit(tree, False)
    return hard, optional - hard


def gate_check(root: Path, targets: list[Path], symbols: list[str]) -> dict:
    stdlib = getattr(sys, "stdlib_module_names", set())
    problems, warnings, checked = [], [], 0
    cache: dict = {}
    for raw_target in targets:
        target = _resolve_under(root, raw_target)
        if not target.exists():
            problems.append(f"missing path: {raw_target}")
            continue
        if target.is_dir():
            files = sorted(p for p in _walk_files(target)
                           if p.suffix in (".py", ".js", ".ts", ".tsx",
                                           ".jsx", ".mjs", ".cjs"))
        else:
            files = [target]
        for f in files:
            py_deps, js_deps = _deps_for_file(f, root, cache)
            text = f.read_text(encoding="utf-8", errors="replace")
            if f.suffix == ".py":
                try:
                    hard, optional = _collect_py_imports(ast.parse(text))
                except (SyntaxError, ValueError):
                    hard, optional = set(PY_IMPORT.findall(text)), set()
                for mod in sorted(hard | optional):
                    checked += 1
                    if (mod in stdlib or _is_local_py(mod, f, root)
                            or _py_declared(mod, py_deps)):
                        continue
                    if mod in optional:
                        warnings.append(
                            f"{f}: optional import '{mod}' is not stdlib, "
                            "local, or declared (warning only)")
                    else:
                        problems.append(
                            f"{f}: import '{mod}' is not stdlib, local, or declared")
            else:
                for spec in JS_IMPORT.findall(text):
                    checked += 1
                    if spec.startswith("."):
                        if not _js_target_exists(f.parent / spec):
                            problems.append(f"{f}: relative import '{spec}' does not exist")
                    elif spec.startswith("/"):
                        if not _js_target_exists(root / spec.lstrip("/")):
                            problems.append(f"{f}: import '{spec}' does not exist under root")
                    else:
                        bare = spec[5:] if spec.startswith("node:") else spec
                        if bare.split("/")[0] in NODE_BUILTINS:
                            continue
                        pkg_name = "/".join(spec.split("/")[:2]) if spec.startswith("@") else spec.split("/")[0]
                        if pkg_name not in js_deps:
                            problems.append(f"{f}: package '{pkg_name}' is not declared in package.json")
    for spec in symbols:
        if ":" not in spec:
            problems.append(f"bad --symbol '{spec}', expected path:name")
            continue
        path_str, name = spec.rsplit(":", 1)
        if not path_str or not name:
            problems.append(f"bad --symbol '{spec}', expected path:name")
            continue
        p = _resolve_under(root, Path(path_str))
        if not p.is_file():
            problems.append(f"missing or non-file path for symbol: {path_str}")
        elif not re.search(rf"\b(?:def|class|function|const|let|var)\s+{re.escape(name)}\b",
                           p.read_text(encoding="utf-8", errors="replace")):
            problems.append(f"symbol '{name}' not found in {path_str}")
        else:
            checked += 1
    return {"ok": not problems, "checked": checked, "problems": problems,
            "warnings": sorted(set(warnings))}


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
    if not args.json:
        for w in report.get("warnings", []):
            print(f"  ! warning: {w}")
    return 0 if report["ok"] else 2


def _non_negative_int(value: str) -> int:
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError(f"must be >= 0, got {number}")
    return number


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="trim", description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("diet", help="audit always-on instruction files")
    p.add_argument("path", nargs="?", default=".")
    p.add_argument("--json", action="store_true")
    p.add_argument("--max-tokens", type=_non_negative_int, default=None,
                   help="exit 1 when the always-on instruction bill exceeds N tokens")
    p.set_defaults(func=cmd_diet)

    p = sub.add_parser("squeeze", help="compress noisy output; exit code preserved")
    p.add_argument("--kind", choices=["pytest", "jest", "vitest", "npm", "go", "cargo", "git", "generic"])
    p.add_argument("--file")
    p.add_argument("--max-lines", type=_non_negative_int, default=60)
    p.add_argument("--json", action="store_true",
                   help="structured report: kind, exit_code, line/token counts, lines")
    p.add_argument("--max-line-chars", type=_non_negative_int, default=300,
                   help="clip single lines longer than this (0 = no clip)")
    p.add_argument("command", nargs=argparse.REMAINDER,
                   help="command to run; squeeze flags must come before --")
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

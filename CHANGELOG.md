# Changelog

## 0.2.1
- fix Python 3.10 crash: KEEP regex no longer uses (?-i:...) flag
  negation (3.11+ only); WARN/stats stay case-sensitive as before
- gate: recognize modern Node builtins (node:test, node:sqlite,
  constants, diagnostics_channel, sea)
- diet/gate: skip target/.next/.nuxt/.output/out/.turbo/.cache and
  pytest/ruff cache directories
- diet: --max-tokens N budget guard (exit 1 over budget, budget verdict
  in --json too) for CI/pre-commit use
- skill docs: log-squeeze trigger mentions go/cargo, fact-gate shows
  the --json command

## 0.2.0
- standalone skills: each skill folder ships its own kernel copy and
  anchors commands to <skill-dir>; a test keeps copies in sync
- squeeze --json: structured kind/exit_code/line+token counts/lines
- squeeze: keep npm ERR!, jest/vitest failure blocks, go/cargo failures;
  head+tail truncation so the summary survives; lowercase warnings no
  longer crowd out failures
- gate: declared_deps rewritten (tomllib pyproject, clean requirements
  parsing, workspaces, broken manifests no longer crash, python/js deps
  no longer cross-validate); skip heavy dirs; --root resolves relative
  targets/symbols; src-layout and Node builtins recognized; export-from
  and dynamic imports checked
- diet: missing path is an error, symlinked instruction files count
  once, empty result says so, multiline frontmatter descriptions parse
- skill docs: shared tail sections replaced with skill-specific ones

## 0.1.1
- diet: skip node_modules/.venv/__pycache__/dist/build and other heavy directories
- squeeze: clip single lines over 300 chars by default (--max-line-chars, 0 disables)
- squeeze git: --stat rows no longer double-count files also present as diff --git

## 0.1.0
- context-diet: instruction token bill, ranking, duplicate-rule detection
- log-squeeze: pytest/jest/vitest/npm/git/generic output compression, exit code preserved
- fact-gate: import/package/path/symbol verification against manifests
- benchmarks with reproducible README numbers; self-audit resident ~87 tokens

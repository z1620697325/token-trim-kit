# Changelog

## 0.2.2
- diet/gate: prune heavy directories with os.walk instead of walking the
  whole tree with rglob and filtering afterwards; skip list gains
  .hg/.svn/.nox/coverage/htmlcov/.pnpm-store/.yarn/.svelte-kit
- squeeze: KEEP case rules fixed - "building wheel" and " e = 1" no
  longer kept as failures, uppercase "3 PASSED, 1 SKIPPED" summaries
  are kept again; --max-lines 0 keeps nothing (was: kept everything);
  git summary reports omitted file count
- squeeze: go/cargo are real kinds now (detect_kind + --kind choices),
  as the skill docs already claimed
- docs: README install command + exit-code table + a symbol example
  that actually passes; context-diet shows --max-tokens; log-squeeze
  and fact-gate wording matches the implementation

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

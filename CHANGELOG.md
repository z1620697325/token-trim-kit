# Changelog

## 0.2.6
- estimate_tokens: Hangul, fullwidth forms, emoji and CJK
  extension/compatibility chars now count ~1 token each (was ~1/4,
  undercounting Korean/fullwidth/emoji text up to ~4x)
- squeeze git: renames/copies show `old -> new` (original path was
  dropped), merge-conflict markers and binary-file changes are
  counted in the summary instead of squeezed away
- tests: gate CLI shell covered (exit codes + --json ok/problems)

## 0.2.5
- diet: duplicate-rule scan skips YAML frontmatter and fenced code
  blocks, strips ordered-list/quote markers and trailing punctuation,
  and ignores pure-decoration lines (shared install commands and
  `====` separators no longer reported as repeated rules);
  duplicates sort deterministically
- diet: new `resident_tokens` in scan/`--json` (SKILL.md counts its
  description only, AGENTS/CLAUDE/GEMINI/.cursorrules count in full);
  existing keys unchanged
- squeeze: a failed `git diff` keeps its `fatal:` line instead of
  squeezing to an empty summary; `git diff` is detected before
  filename/content substrings like `pytest`
- gate: `--symbol` with a directory, empty path or empty name is a
  clean problem (exit 2), not an IsADirectoryError traceback

## 0.2.4
- gate: relative targets/symbols always resolve under --root (no silent
  cwd fallback that checked the wrong tree)
- gate: optional imports - try/except ImportError (or broader) and
  `if TYPE_CHECKING:` imports warn instead of failing; a hard import of
  the same module anywhere still fails; warnings in text + --json,
  `ok` depends on problems only. Common aliases (yaml->pyyaml,
  cv2->opencv-python, PIL->pillow, sklearn->scikit-learn,
  bs4->beautifulsoup4, dotenv->python-dotenv, dateutil->python-dateutil)
  map to their distribution, which must still be declared
- gate: requirements `-r` includes followed (cycle-safe), `#egg=name`
  on VCS lines declares name (not "git"); package.json root name is
  self-importable; workspace `!` negations and `**` globs no longer
  scan node_modules; manifest lookup resolves symlinked paths
- squeeze: unknown command exits 127 with a clean message (was a
  traceback); --file plus a command is a usage error (exit 2);
  --max-lines/--max-line-chars/--max-tokens reject negatives (exit 2);
  a failing command whose output matches nothing now shows its last
  15 lines instead of squeezing to silence (--max-lines 0 still keeps
  nothing); subprocess/stdin decode as UTF-8 with replacement
- diet: UTF-8 BOM before frontmatter parses; paths print with /
- CI: least-privilege permissions; gate self-check on scripts+tests
  (benchmark fixtures intentionally contain invented packages)
- docs: README version, install mkdir/smoke test, diet --json and
  gate --root examples, exit-code table, limits

## 0.2.3
- gate: Python 3.10 pyproject fallback rewritten as a TOML subset
  state machine (no tomllib on 3.10). It now reads the same four
  sources as the tomllib branch - [project] dependencies,
  optional-dependencies, dependency-groups, poetry dependencies,
  including inline-table forms - and comments, extras brackets
  (requests[socks]) and quoted markers no longer truncate or
  pollute the declared set. Parity with tomllib is unit-tested.
- CI: GitHub Actions matrix on Python 3.10/3.12/3.13 running the
  unit tests, the skill-kernel copy diff and the benchmark
- benchmark: run_bench.py now asserts the README claims (both
  failures kept, >=90% reduction, 1 repeated rule, both invented
  packages caught, resident < 200) and exits 1 if one breaks;
  README states the estimate heuristic and synthetic fixtures
  next to the numbers, and what 93 resident vs 1406 total means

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

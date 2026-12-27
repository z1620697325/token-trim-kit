# token-trim-kit

**Trim before, squeeze during, verify after.**

Three thin agent skills, one zero-dependency Python kernel. (v0.2.5) Stop paying
tokens for bloated instructions, noisy logs, and hallucinated packages.

## Measured on the bundled fixtures

| Stage | Before | After | Result |
|---|---|---|---|
| `log-squeeze` on a 410-line pytest log | ~7,265 tokens | ~129 tokens | **98.2% smaller**, both failures kept |
| `context-diet` on bloated instructions | ~2,557 tokens always-on | ranked bill + 1 repeated rule found | know the bill before you type |
| `fact-gate` on a project with 2 invented packages | "looks done" | exit 2, both named | `totally_made_up_lib`, `magic-ui-lib` caught |

Token counts use the kit's own documented heuristic (~4 ASCII
chars/token, ~1 token per CJK char), not a model tokenizer, and the
fixtures are synthetic. `run_bench.py` asserts the claims above -
both failures kept, >=90% reduction, 1 repeated rule, both invented
packages caught - and exits 1 if any stops holding.

Reproduce: `python3 benchmarks/run_bench.py`

Self-audit, same tool on this repo's own skills:

```
$ python3 scripts/trim.py diet skills
Always-on instruction bill: ~1406 tokens (3 files, descriptions ~93 resident)
Suggestions:
  - No bloat found: files are small, descriptions short, no repeated rules.
```

Resident cost of the whole suite: **~93 tokens** of descriptions (< 200) -
that is the always-on part; the ~1406 total is the full SKILL.md bodies,
loaded only when a skill triggers.
Each `SKILL.md` is under 65 lines. Zero dependencies, local only, no model calls.

## The three skills

| Stage | Skill | Pain it kills |
|---|---|---|
| Before | [`context-diet`](skills/context-diet/SKILL.md) | Fixed token tax from AGENTS.md / CLAUDE.md / skill sprawl |
| During | [`log-squeeze`](skills/log-squeeze/SKILL.md) | Test/build/diff output flooding the context window |
| After | [`fact-gate`](skills/fact-gate/SKILL.md) | Invented packages, missing files, unproven "done" claims |

Install one, or all three. Each triggers on its own; none drags the
others into context. Every skill folder carries its own copy of the
kernel (`scripts/trim.py` inside the skill), so copying a single
skill directory anywhere still works; the copies are kept identical
to the root kernel by a test.

```bash
git clone https://github.com/z1620697325/token-trim-kit
SKILLS_DIR=~/.claude/skills   # or your agent's skills dir
mkdir -p "$SKILLS_DIR"
cp -r token-trim-kit/skills/log-squeeze "$SKILLS_DIR/"        # one skill
cp -r token-trim-kit/skills/* "$SKILLS_DIR/"                  # or all three
python3 "$SKILLS_DIR/log-squeeze/scripts/trim.py" --version   # smoke test
```

## Quick start

```bash
python3 scripts/trim.py diet .                      # instruction bill
python3 scripts/trim.py diet . --json               # structured bill
python3 scripts/trim.py diet . --max-tokens 2000    # budget guard, exit 1 if over
python3 scripts/trim.py squeeze -- pytest -q        # failures only, exit code kept
python3 scripts/trim.py squeeze -- git diff         # diff as a summary
python3 scripts/trim.py squeeze --json -- pytest -q # structured counts + lines
python3 scripts/trim.py gate .                      # imports/paths/symbols real?
python3 scripts/trim.py gate --root . src/app.py    # targets resolve under --root
python3 scripts/trim.py gate scripts --symbol scripts/trim.py:main
```

## Exit codes

| Code | Meaning |
|---|---|
| `0` | OK: within budget / squeezed command passed / gate green |
| `1` | `diet --max-tokens` budget exceeded |
| `2` | `gate` found undeclared/missing imports, paths or symbols; also bad path/file/flag arguments |
| `127` | `squeeze` could not run the wrapped command (not found / not executable) |
| other | `squeeze` preserves the wrapped command's exact exit code |

Python 3.10+, standard library only. Token numbers are documented
estimates (~4 ASCII chars/token, ~1 token per CJK char) — a bill for
comparing before/after, not an invoice.

## Layout

```
skills/       three thin SKILL.md entry points
scripts/      trim.py — the whole deterministic kernel
benchmarks/   fixtures + run_bench.py (README numbers, reproducible)
tests/        unittest suite
docs/         research notes on prior art
```

## Limits

- Heuristics, not a tokenizer or a real dependency resolver.
- `fact-gate` checks declaration and existence, not API correctness.
  Optional imports (`try/except ImportError`, `TYPE_CHECKING`) warn
  instead of failing; common import aliases (yaml->pyyaml, PIL->pillow,
  ...) still need the distribution declared.
- On Python 3.10 (no `tomllib`) pyproject parsing is a TOML-subset state
  machine reading the same four dependency sources.
- Nothing here edits your files or calls a model; you decide the cuts.

MIT. See [docs/research.md](docs/research.md) for prior art and how this differs.

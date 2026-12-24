---
name: log-squeeze
description: Compress noisy test/build/diff output (pytest/jest/go/cargo) before reading it, keeping failures, summaries and the real exit code.
---

# log-squeeze — squeeze during

Squeeze while work runs.
Zero deps. Local only. Python 3.10+.

## When to use

- Running pytest, jest, vitest, go test, cargo test, npm/pnpm build, or git diff
- A command is about to dump hundreds of passing lines into context
- Re-running a failing suite and only needing what changed
- Reading a log file someone pasted or CI produced

## Do this

1. Wrap the command instead of running it bare.
2. Read the squeezed output: failures and summary are kept.
3. Trust the exit code; squeeze preserves it exactly.
4. If a failure needs full context, re-run that single test bare.
5. Report counts (passed/failed) from the summary line, not memory.

## Commands

`<skill-dir>`: this file's folder.

```bash
python3 <skill-dir>/scripts/trim.py squeeze -- pytest -q
python3 <skill-dir>/scripts/trim.py squeeze -- npm run build
python3 <skill-dir>/scripts/trim.py squeeze -- git diff
python3 <skill-dir>/scripts/trim.py squeeze --file ci.log
python3 <skill-dir>/scripts/trim.py squeeze --json -- pytest -q
```

## Rules

- Never hide a failure to save tokens; failures and summaries are kept first (over --max-lines, middle lines are omitted with a count).
- Never claim tests passed without the summary line and exit code.
- Lines repeated more than twice are deduplicated and counted (top 10 listed).

## Reading the output

- Failures, summaries and the exit code are kept first; passing noise is dropped.
- `--json` adds kind, line/token counts and exit_code. It does not
  restore dropped lines; re-run one failing test bare for full context.

## Limits

- Heuristic filtering; when in doubt, the summary line is the evidence.
- No model calls. No network.

## Checklist

- [ ] Wrapped the command instead of running it bare
- [ ] Compared before/after numbers
- [ ] Failures and exit code visible in the report

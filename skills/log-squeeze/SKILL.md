---
name: log-squeeze
description: Compress noisy test/build/diff output before reading it, keeping failures, summaries and the real exit code.
---

# log-squeeze — squeeze during

Squeeze while work runs.
Zero deps. Local only. Python 3.10+.

## When to use

- Running pytest, jest, vitest, npm/pnpm build, or git diff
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

```bash
python3 scripts/trim.py squeeze -- pytest -q
python3 scripts/trim.py squeeze -- npm run build
python3 scripts/trim.py squeeze -- git diff
python3 scripts/trim.py squeeze --file ci.log
```

## Rules

- Never hide a failure to save tokens; failures always survive.
- Never claim tests passed without the summary line and exit code.
- Deduplicated repeats are counted, not silently dropped.

## Reading the output

- Token counts are estimates.
- Compare before/after, not invoices.
- Odd output? Re-run with `--json`.
- Never paste secrets into reports.
- Keep raw evidence for humans.

## Limits

- Rankings beat exact counts.
- It never edits files itself.
- No model calls. No network.

## Checklist

- [ ] Ran it on the real project
- [ ] Compared before/after numbers
- [ ] Failures and exit codes visible
- [ ] No success claim without output


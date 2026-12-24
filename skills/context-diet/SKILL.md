---
name: context-diet
description: Audit always-on agent instructions (AGENTS.md, CLAUDE.md, SKILL.md) for token cost, repeated rules and bloat before starting work.
---

# context-diet — trim before

Trim before work starts.
Zero deps. Local only. Python 3.10+.

## When to use

- Starting a session in a repo with AGENTS.md / CLAUDE.md / many skills
- The agent feels slow or expensive before any real work happens
- Adding a new skill or rule file and wanting its resident cost
- Two instruction files may be repeating the same rules

## Do this

1. Run the diet scan on the project root.
2. Read the ranked bill: biggest files first.
3. Check repeated rules; keep one copy, delete or link the rest.
4. Shorten any description over ~60 tokens to 1-2 sentences.
5. Move long detail out of always-on files into on-demand skills/docs.
6. Re-run and report the before/after token bill.

## Commands

`<skill-dir>`: this file's folder.

```bash
python3 <skill-dir>/scripts/trim.py diet .
python3 <skill-dir>/scripts/trim.py diet . --json
python3 <skill-dir>/scripts/trim.py diet . --max-tokens 2000  # exit 1 if over budget
```

## Rules

- Do not delete rules silently; show the bill and the proposed cuts.
- Descriptions are resident cost; bodies are pay-per-use. Budget both.
- A rule repeated in three files is paid three times every session.

## Reading the output

- Token counts are estimates; compare before/after, not invoices.
- `--json` gives the same bill structured, for scripts and hooks.
- Symlinked instruction files count once; heavy dirs are skipped.

## Limits

- Rankings beat exact counts. It never edits files; you decide the cuts.
- No model calls. No network.

## Checklist

- [ ] Ran it on the real project root
- [ ] Compared before/after token bill
- [ ] No rule deleted without showing the bill first

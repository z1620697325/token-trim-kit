---
name: fact-gate
description: Verify new imports, packages, paths and symbols really exist in the project before claiming work is done.
---

# fact-gate — verify after

Verify before delivery.
Zero deps. Local only. Python 3.10+.

## When to use

- About to deliver code that added imports or dependencies
- The model named a package, file or function from memory
- Reviewing a diff for hallucinated APIs before merging
- Writing a done-claim that needs evidence, not vibes

## Do this

1. Run the gate on the changed files or the whole project.
2. Fix every flagged import: declare it, replace it, or remove it.
3. Check named symbols with --symbol path:name when citing them.
4. Re-run until exit code 0, then quote that output as evidence.
5. If a package is real but undeclared, add it to the manifest first.

## Commands

`<skill-dir>`: this file's folder.

```bash
python3 <skill-dir>/scripts/trim.py gate .
python3 <skill-dir>/scripts/trim.py gate --root . src/app.py
python3 <skill-dir>/scripts/trim.py gate . --json
python3 <skill-dir>/scripts/trim.py gate . --symbol src/app.py:main
```

## Rules

- Exit 2 means not done; do not deliver on a red gate.
- Stdlib and local modules pass; everything else must be declared.
- A package existing on the internet is not proof it is declared here; gate checks manifests, not installation.

## Reading the output

- Exit 0 plus the checked count is the evidence; quote it when delivering.
- `--json` gives ok/checked/problems structured, for CI and hooks.

## Limits

- Checks declaration and existence, not API correctness.
- No model calls. No network.

## Checklist

- [ ] Gate ran on the changed files or whole project
- [ ] Every flagged import declared, replaced, or removed
- [ ] No done-claim without a green gate

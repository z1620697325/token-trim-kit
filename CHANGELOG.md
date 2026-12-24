# Changelog

## 0.1.1
- diet: skip node_modules/.venv/__pycache__/dist/build and other heavy directories
- squeeze: clip single lines over 300 chars by default (--max-line-chars, 0 disables)
- squeeze git: --stat rows no longer double-count files also present as diff --git

## 0.1.0
- context-diet: instruction token bill, ranking, duplicate-rule detection
- log-squeeze: pytest/jest/vitest/npm/git/generic output compression, exit code preserved
- fact-gate: import/package/path/symbol verification against manifests
- benchmarks with reproducible README numbers; self-audit resident ~87 tokens

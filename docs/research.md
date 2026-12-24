# Prior art — what we learned, what we did differently

Surveyed via GitHub search (2026-12-24): token saver / context compression /
log compression / AGENTS.md token count / hallucinated package checker.
Stars are search-time snapshots. Ideas only — no code or copy reused.

| Project | Stars | Idea worth learning | How token-trim-kit differs |
|---|---:|---|---|
| ojuschugh1/sqz | 686 | Compress tool output before it reaches the model; dedup repeats | We compress deterministically with rules, no refs/memory layer |
| Context-Engine-AI/Context-Engine | 400 | MCP compression suite | No MCP, no server: three thin skills + one script |
| Siddhant-K-code/distill | 202 | Persistent memory with dedup | We keep no state at all |
| Supercompress/Supercompress | 157 | Query-aware compression, ~65% cuts | Query-free; failures/summaries always survive |
| microsoft/acon | 143 | Research on context compression | Product, not paper; measured fixtures in-repo |
| Rtur2003/Claude-Code-Promts-Skills | 62 | Checks invented packages and unproven claims | Same pain, but one gate command with exit codes |
| dean0x/skim | 32 | AST-aware context engine, command rewriting | No AST engine; line rules anyone can audit |
| Supersynergy/agent-token-saver-skill-router | 5 | Load only the skills a task needs | We split into 3 skills so routing is built in |
| Hyhyhyyy/Token_Saver | 4 | Token accounting + dashboard | CLI bill only; no dashboard to feed |
| illuwa/ctx-diet | 3 | Hook compressing tool output, measured savings | Explicit wrapper, not a hook; exit code preserved |
| abhijitbansal/cartoon | 1 | Per-runner adapters (pytest/jest/vitest) | One rule set, kind auto-detected |
| kamilkaczmareksolutions/agent-context-tax | 0 | Count tokens burned before typing | Same bill, plus duplicate-rule detection |
| farryq/agentstat | 0 | Repo inventory incl. SKILL.md counts | We rank by token cost and suggest cuts |
| kalyanrj16/slopsquatting-lab | 0 | Hallucinated-package attack demo + checker | Gate checks declaration in your manifests |
| Luissalet/BabelsHoard | 0 | Local API index vs hallucinated APIs | Existence/declaration only; API check is future work |

## Conclusions

1. Everyone compresses the middle (tool output); few bill the start
   (always-on instructions) or gate the end (invented facts). The
   three-stage loop is the differentiator.
2. Heavy engines (MCP, AST, memory) win benchmarks but cost resident
   context themselves. Thin skills + zero-dependency script is the
   credible "we practice what we preach" position — proven by
   self-audit in the README.
3. Measured numbers on reproducible fixtures beat feature lists.

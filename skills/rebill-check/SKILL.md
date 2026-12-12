---
name: rebill-check
description: "Find context your coding agent paid for twice: cache misses after long pauses and prompt rewrites, from Claude Code session transcripts. Use when asked why a session cost so much, to audit token spend, or after changing hooks, MCP servers or settings that might rewrite the prompt. Based on arXiv:2612.11850."
---

# rebill-check

Each Claude Code request should read the previous prompt from the cache and
write only what is new. When it does not, context is billed again at the
cache-write price (arXiv:2612.11850).

## Procedure

1. Run `python3 rebill_check.py` (next to this file) in the project; add
   `--all` for every project.
2. Read the two totals: **expired** (the session sat idle longer than the
   cache lifetime) and **rewrite** (no pause, so something changed earlier
   text in the prompt).
3. For rewrites, look at what changed around the listed times: hooks that
   inject changing text early, MCP servers whose tool list changes, settings
   or CLAUDE.md edits mid-session.
4. For expired context, the fix is behavioural: resume long-paused work in a
   fresh session with a short summary instead of the full history.

## Example

```text
107 transcripts, 10,441 requests.
Context billed again: 17,077,308 tokens after the cache expired, 1,396 tokens rewritten without a pause.
Extra cost: 8.0% of what these sessions cost in input.
```

## Validation

After a fix, run it again on new sessions: the rewrite total should be near
zero.

## If something goes wrong

- "no transcripts found": pass the folder, e.g. `~/.claude/projects/<name>`.
- Numbers look too high after `/compact`: compactions are excluded; a
  restarted conversation in the same file can look like a rewrite.

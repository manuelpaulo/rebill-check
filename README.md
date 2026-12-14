# rebill-check

[![ci](https://github.com/manuelpaulo/rebill-check/actions/workflows/ci.yml/badge.svg)](https://github.com/manuelpaulo/rebill-check/actions/workflows/ci.yml)
[![arXiv](https://img.shields.io/badge/arXiv-2612.11850-b31b1b.svg)](https://arxiv.org/abs/2612.11850)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**Find the context your coding agent paid for twice.**

## In plain words

**The problem.** AI coding assistants send a lot of text to the model on
every step. To save money, that text is kept in a short-term cache, so the
same part is not paid for twice. When something breaks the cache, you pay
for the same text again without knowing.

**Why it matters.** It shows up only as a bigger bill. The paper found
several hidden causes of this in a real coding assistant.

**What this repo does.** It reads the records Claude Code already keeps on
your computer and tells you how much text was paid for twice, and why: either
you took a long break (the cache expired, which is normal) or something
changed the earlier text (a defect worth fixing).

**What we saw.** On 107 real sessions (10,441 requests), Claude Code itself
was almost perfect: one small rewrite. Paying twice came from breaks: 8% of
the input cost, mostly after pauses of more than 8 hours.

**Who it is for.** People who pay for Claude Code usage and want to know
where the money goes. It only reads your local records; it changes nothing
and sends nothing anywhere.

## For developers

*Where the Tokens Go* (Torun and Yılmaz,
[arXiv:2612.11850](https://arxiv.org/abs/2612.11850)) measured cost from inside
a production coding agent. Among its findings: four classes of harness defects
silently re-billed context already paid for, and *two numbers in every usage
report expose them*. The paper published no code for this check.

In Claude Code those two numbers are in every assistant record of your
session transcripts: `cache_read_input_tokens` and
`cache_creation_input_tokens`. An agent's prompts are almost append-only, so
each request should read the whole previous prompt from the cache. When it
reads less, and the prompt did not shrink (a compaction), the difference was
written and billed again:

- **expired**: more time passed than the cache lifetime (5 minutes or 1 hour);
- **rewrite**: no long pause, so something changed earlier text in the prompt.
  That is the defect worth hunting.

## Use

```bash
python3 skills/rebill-check/rebill_check.py          # this project's sessions
python3 skills/rebill-check/rebill_check.py --all    # every project
python3 skills/rebill-check/rebill_check.py ~/.claude/projects/<name> --json
```

Costs are in input-token equivalents with Anthropic's documented multipliers
(cache read 0.1x, 5-minute write 1.25x, 1-hour write 2x), so they hold for
any model. Compactions are excluded; duplicated records of one message are
counted once. Zero dependencies, Python 3.8+. Install as a skill so your agent
can run it:

```bash
npx skills add manuelpaulo/rebill-check
```

## A real run

All 107 Claude Code transcripts on one machine (10,441 requests, Opus, Sonnet
and Haiku, 6-12 December 2026):

```text
107 transcripts, 10,441 requests.
Context billed again: 17,077,308 tokens after the cache expired, 1,396 tokens rewritten without a pause.
Extra cost: 8.0% of what these sessions cost in input.
```

- **Claude Code itself was almost perfectly append-only**: one rewrite of
  1,396 tokens in 10,441 requests. No harness defect of the paper's kind.
- **Pauses cost 8% of input spend.** Of the 17.1M re-billed tokens, 3.2M came
  after pauses of 1-2 hours, 4.4M after 2-8 hours and 9.5M after more than 8
  hours: long sessions resumed the next day re-pay their whole history. A
  short summary in a fresh session is cheaper than resuming a long one after a
  long break.

## Credit

The finding is from the paper. Cite it:

```bibtex
@article{torun2026tokens,
  title   = {Where the Tokens Go: Decision Models and Harness Optimizations in a Production Coding Agent},
  author  = {Torun, Hakan and Y{\i}lmaz, Ali},
  journal = {arXiv preprint arXiv:2612.11850},
  year    = {2026}
}
```

Not affiliated with the authors. MIT licence.

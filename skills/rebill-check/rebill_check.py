#!/usr/bin/env python3
"""rebill-check: find context your coding agent paid for twice.

Torun and Yilmaz, "Where the Tokens Go: Decision Models and Harness
Optimizations in a Production Coding Agent" (arXiv:2612.11850), found four
classes of harness defects that silently re-billed context already paid for,
and that two numbers in every usage report expose them. In Claude Code those
numbers are in every assistant record of the session transcript:
cache_read_input_tokens and cache_creation_input_tokens.

An agent's prompts are almost append-only: each request is the previous one
plus new text, so it should read the previous prompt from the cache and write
only the new part. When a request reads less than the previous prompt and the
prompt did not shrink (no compaction), the difference was written to the cache
again and billed at the cache-write price instead of the cache-read price.

  - expired: more time passed than the cache lifetime (5 min or 1 h);
  - rewrite: no long pause, so something changed earlier text in the prompt
    (a harness or configuration defect worth finding).

  rebill_check.py                    # this project's Claude Code sessions
  rebill_check.py --all              # every project
  rebill_check.py path/to/session.jsonl --json

Costs are shown in input-token equivalents using Anthropic's documented
multipliers (cache read 0.1x, 5-minute write 1.25x, 1-hour write 2x the base
input price), so they hold for any model. Zero dependencies. Python 3.8+.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
from datetime import datetime

READ, W5, W1H = 0.1, 1.25, 2.0
SHRINK = 0.7      # a prompt below 70% of the previous one is a compaction or a new thread
TOLERANCE = 0.02  # ignore misses under 2% of the previous prompt (small reorderings)
MIN_TOKENS = 1024


def project_dir(cwd: str) -> str:
    return os.path.expanduser("~/.claude/projects/" + re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(cwd)))


def ts(s):
    try:
        return datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def requests(path: str):
    seen, out = set(), []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            m = d.get("message") or {}
            u = m.get("usage") if d.get("type") == "assistant" else None
            if not u or d.get("isSidechain") and "/subagents/" not in path:
                continue
            key = m.get("id") or d.get("requestId") or d.get("uuid")
            if key in seen:
                continue
            seen.add(key)
            cc = u.get("cache_creation") or {}
            out.append({"t": ts(d.get("timestamp")), "model": m.get("model"),
                        "input": u.get("input_tokens", 0) or 0,
                        "write": u.get("cache_creation_input_tokens", 0) or 0,
                        "read": u.get("cache_read_input_tokens", 0) or 0,
                        "ttl": 3600 if (cc.get("ephemeral_1h_input_tokens") or 0) > 0 else 300 if (cc.get("ephemeral_5m_input_tokens") or 0) > 0 else None})
    return out


def analyse(reqs) -> dict:
    res = {"requests": len(reqs), "prompt_tokens": 0, "read": 0, "write": 0,
           "rebilled": {"expired": 0, "rewrite": 0}, "extra_cost": {"expired": 0.0, "rewrite": 0.0}, "events": []}
    prev = None
    ttl = 300
    for r in reqs:
        total = r["input"] + r["write"] + r["read"]
        res["prompt_tokens"] += total
        res["read"] += r["read"]
        res["write"] += r["write"]
        if r["ttl"]:
            ttl = r["ttl"]
        if prev is not None:
            p = prev["total"]
            missed = p - r["read"]
            if total >= SHRINK * p and missed > max(MIN_TOKENS, TOLERANCE * p):
                gap = (r["t"] - prev["t"]) if r["t"] and prev["t"] else 0
                cause = "expired" if gap > ttl else "rewrite"
                res["rebilled"][cause] += missed
                res["extra_cost"][cause] += missed * ((W1H if ttl == 3600 else W5) - READ)
                res["events"].append({"cause": cause, "tokens": missed, "gap_s": round(gap), "at": r["t"], "model": r["model"]})
        prev = {"total": total, "t": r["t"]}
    base = res["read"] * READ + res["write"] * W1H + sum(x["input"] for x in reqs)
    res["input_cost_equiv"] = round(base)
    res["extra_share"] = round(sum(res["extra_cost"].values()) / base, 4) if base else 0
    return res


def files_for(args):
    if args.paths:
        out = []
        for p in args.paths:
            out += glob.glob(os.path.join(p, "**", "*.jsonl"), recursive=True) if os.path.isdir(p) else [p] if os.path.isfile(p) else []
        return out
    root = os.path.expanduser("~/.claude/projects") if args.all else project_dir(os.getcwd())
    return glob.glob(os.path.join(root, "**", "*.jsonl"), recursive=True)


def fmt(n):
    return "{:,}".format(int(n))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="rebill-check", description=__doc__.split("\n")[0])
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--top", type=int, default=5)
    a = ap.parse_args(argv)
    files = files_for(a)
    if not files:
        print("rebill-check: no transcripts found", file=sys.stderr)
        return 2
    per = []
    for f in files:
        reqs = requests(f)
        if len(reqs) >= 2:
            r = analyse(reqs)
            r["file"] = f
            per.append(r)
    tot = {"sessions": len(per), "requests": sum(r["requests"] for r in per),
           "rebilled": {k: sum(r["rebilled"][k] for r in per) for k in ("expired", "rewrite")},
           "extra_cost": {k: round(sum(r["extra_cost"][k] for r in per)) for k in ("expired", "rewrite")},
           "input_cost_equiv": sum(r["input_cost_equiv"] for r in per)}
    tot["extra_share"] = round(sum(tot["extra_cost"].values()) / tot["input_cost_equiv"], 4) if tot["input_cost_equiv"] else 0
    if a.json:
        print(json.dumps({"total": tot, "sessions": per}, indent=1))
        return 0
    print("%d transcripts, %s requests." % (tot["sessions"], fmt(tot["requests"])))
    print("Context billed again: %s tokens after the cache expired, %s tokens rewritten without a pause."
          % (fmt(tot["rebilled"]["expired"]), fmt(tot["rebilled"]["rewrite"])))
    print("Extra cost: %.1f%% of what these sessions cost in input (expired %s, rewrite %s input-token equivalents)."
          % (100 * tot["extra_share"], fmt(tot["extra_cost"]["expired"]), fmt(tot["extra_cost"]["rewrite"])))
    ev = sorted(((e, r["file"]) for r in per for e in r["events"] if e["cause"] == "rewrite"), key=lambda x: -x[0]["tokens"])
    if ev:
        print("\nLargest rewrites (no pause, so not an expired cache):")
        for e, f in ev[:a.top]:
            when = datetime.fromtimestamp(e["at"]).strftime("%Y-%m-%d %H:%M") if e["at"] else "?"
            print("  %s  %8s tokens  after %ss  %s  %s" % (when, fmt(e["tokens"]), e["gap_s"], e["model"], os.path.relpath(f, os.path.expanduser("~/.claude/projects"))[:70]))
    return 0


if __name__ == "__main__":
    sys.exit(main())

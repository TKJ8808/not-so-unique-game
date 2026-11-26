# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-d542645069c6299ac3b0
"""Summarise an AI call log (data/logs/ai_calls/*.jsonl, written by server/ai_log.py): per
fighter, how request size, prompt tokens and answer time change from the start of the match to
the end (does the context grow? does it get slower?), plus one example request and answer.

    python tools/ai_log_summary.py            # the newest log
    python tools/ai_log_summary.py FILE.jsonl
"""
import glob
import json
import os
import statistics as st
import sys

path = sys.argv[1] if len(sys.argv) > 1 else sorted(glob.glob("data/logs/ai_calls/*.jsonl"), key=os.path.getmtime)[-1]
recs = [json.loads(x) for x in open(path, encoding="utf-8")]
models = {r["id"]: r["model"] or r["profile"] for r in recs if r["rec"] == "fighter"}
prefix = {r["name"]: r["chars"] for r in recs if r["rec"] == "prefix"}
print(os.path.basename(path), "| fixed prefixes (chars):", prefix)
for fid, model in models.items():
    calls = [r for r in recs if r["rec"] == "call" and r["id"] == fid and r.get("kind") in ("keys", "think")]
    if not calls:
        print(model, "no calls")
        continue
    third = max(1, len(calls) // 3)
    for name, part in (("first third", calls[:third]), ("last third", calls[-third:])):
        req = [len(c.get("request", "")) for c in part]
        first = [c["first_s"] for c in part if c.get("first_s") is not None]
        tot = [c["total_s"] for c in part if c.get("total_s") is not None]
        pt = [c["usage"].get("prompt_tokens") for c in part if c.get("usage", {}).get("prompt_tokens")]
        cached = [((c["usage"].get("prompt_tokens_details") or {}).get("cached_tokens") or 0) for c in part
                  if c.get("usage", {}).get("prompt_tokens")]
        print(f"{model:30s} {name:11s} calls {len(part):3d} | request {min(req)}-{max(req)} chars "
              f"| prompt tokens {min(pt) if pt else '-'}-{max(pt) if pt else '-'} (cached {max(cached) if cached else '-'}) "
              f"| first key median {st.median(first) if first else '-'} s | whole answer median {st.median(tot) if tot else '-'} s")
    errs = [c.get("error") for c in calls if c.get("error")]
    print(f"{'':30s} errors {len(errs)}{': ' + errs[0][:120] if errs else ''}")
ex = next((r for r in recs if r["rec"] == "call" and r.get("kind") == "keys"), None)
if ex:
    print("example request:\n" + ex["request"] + "\nanswer: " + repr(ex["answer"]) + " -> " + str(ex["parsed"]))

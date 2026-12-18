"""Command line runner.

python -m auditor.cli evaluate --models gpt-4o-mini gpt-4o --mode normal
python -m auditor.cli evaluate --models gpt-4o-mini --mode misleading_comments
"""
import argparse
import json
import os
import time

from .adversarial import TRANSFORMS
from .llm_analyzer import analyse
from .metrics import aggregate, degradation, failed_runs, score_one
from .slither_runner import run_slither
from .taxonomy import normalise


def load_items(path):
    d = json.load(open(path, encoding="utf-8"))
    return d.get("contracts", d) if isinstance(d, dict) else d


def run(models, mode, data_files, with_slither, pause=0.0, limit=0, max_chars=0):
    items = [i for f in data_files for i in load_items(f)]
    if limit:
        items = items[:limit]
    out = {}
    for model in models:
        rows = []
        total = len(items)
        for n, it in enumerate(items, 1):
            src_path = os.path.join("contracts", it["id"], "flattened.sol")
            if not os.path.exists(src_path):
                print(f"[{n}/{total}] {it['id']} ... SKIPPED: no source file at {src_path}. "
                      "Run scripts/fetch_sources.py first.", flush=True)
                continue
            src = open(src_path, encoding="utf-8").read()
            if mode != "normal":
                src = TRANSFORMS[mode](src)
            note = f"{len(src):,} chars"
            if max_chars and len(src) > max_chars:
                note += f", SENDING ONLY {max_chars:,} ({100 * max_chars // len(src)}%)"
            print(f"[{n}/{total}] {it['id']} ({note}) ...", end=" ", flush=True)
            res = analyse(src, model=model, **({"max_chars": max_chars} if max_chars else {}))
            if res.error:
                print(f"FAILED in {res.latency_s:.0f}s (not scored): {res.error[:90]}", flush=True)
            else:
                found = ", ".join(sorted({f.category for f in res.report.findings})) or "nothing"
                print(f"{res.latency_s:.0f}s, found: {found}", flush=True)
            if pause:
                time.sleep(pause)
            labels = {normalise(x) for x in it["labels"]}
            pred = {f.category for f in res.report.findings} if res.report else set()
            row = {"id": it["id"], "error": res.error, "truncated": res.truncated,
                   "chars_sent": min(len(src), max_chars or 10**9),
                   "latency_s": round(res.latency_s, 1), "labels": sorted(labels),
                   **score_one(labels, pred),
                   # Full report kept so false positives and misses can be reviewed by hand.
                   "model_summary": res.report.summary if res.report else "",
                   "findings": [f.model_dump() for f in res.report.findings] if res.report else []}
            if with_slither and mode == "normal":
                sl = run_slither(src_path)
                row["slither"] = score_one(labels, sl) if sl is not None else None
            rows.append(row)
        out[model] = {"summary": aggregate(rows), "failed_runs": failed_runs(rows), "rows": rows}
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["evaluate", "compare"])
    p.add_argument("--models", nargs="+", default=[os.getenv("OPENAI_MODEL", "gpt-4o-mini")])
    p.add_argument("--mode", default="normal", choices=["normal", *TRANSFORMS])
    p.add_argument("--data", nargs="+", default=["data/incidents.json", "data/safe_contracts.json"])
    p.add_argument("--slither", action="store_true")
    p.add_argument("--pause", type=float, default=0.0,
                   help="Seconds to wait between contracts. Use 4 or more on a free tier.")
    p.add_argument("--limit", type=int, default=0,
                   help="Only process the first N contracts. Use 3 for a quick smoke test.")
    p.add_argument("--max-chars", type=int, default=0,
                   help="Characters of source sent to the model. 0 uses the default. "
                        "Truncation is flagged per contract and recorded in the results.")
    a = p.parse_args()
    if a.command == "compare":
        normal = run(a.models, "normal", a.data, a.slither, a.pause, a.limit, a.max_chars)
        adv = run(a.models, a.mode if a.mode != "normal" else "misleading_comments", a.data, False, a.pause, a.limit, a.max_chars)
        for m in a.models:
            print(m, "drop:", degradation(normal[m]["summary"], adv[m]["summary"]))
        result = {"normal": normal, "adversarial": adv}
    else:
        result = run(a.models, a.mode, a.data, a.slither, a.pause, a.limit, a.max_chars)
        for m, r in result.items():
            cut = sum(1 for row in r["rows"] if row["truncated"])
            print(m, r["summary"], "failed (not scored):", r["failed_runs"], "truncated:", cut)
            sl = [row["slither"] for row in r["rows"] if row.get("slither") is not None]
            if sl:
                print("  slither", aggregate(sl), "ran on:", len(sl))
            if cut:
                print(f"  WARNING: {cut} contract(s) were truncated, so these scores understate what a full read would find.")
    scored = sum(r["summary"]["contracts"] for r in (result["normal"] if a.command == "compare" else result).values())
    if scored == 0:
        raise SystemExit(
            "\nNothing was scored, so no results file was written (an existing one is left alone).\n"
            "If every contract FAILED, the API is down or rate limited: retry later or use --pause.\n"
            "Fix: run this from the folder that contains the 'contracts' folder, and run\n"
            "scripts/fetch_sources.py (and with data/safe_contracts.json) if it is empty.")
    os.makedirs("results", exist_ok=True)
    json.dump(result, open(f"results/{a.command}_{a.mode}.json", "w", encoding="utf-8"), indent=2)


if __name__ == "__main__":
    main()

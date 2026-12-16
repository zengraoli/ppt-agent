"""Summarise DeepSeek search / fetch usage from data/search_calls.jsonl (for credit accounting).

usage: python scripts/search_usage.py [--by conversation|day|tool] [--since 2026-12-01] [--until 2026-12-31] [--file PATH] [--json]
Columns: search / fetch = DeepSeek calls made (including failed ones), failed = DeepSeek calls that did not return 200,
billable = successful DeepSeek calls (search + fetch), own_fetch = pages we read ourselves when DeepSeek's fetch failed
(endpoint fetch_direct / fetch_proxy; not DeepSeek calls, never billable). Each DeepSeek record also has its trace id.
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except ValueError:
                pass  # a half-written line; skip
    return out


def summarize(records: list[dict], by: str = "conversation", since: str | None = None, until: str | None = None) -> list[dict]:
    rows: dict[str, dict] = defaultdict(lambda: {"search": 0, "fetch": 0, "failed": 0, "billable": 0, "own_fetch": 0})
    for r in records:
        day = (r.get("t") or "")[:10]
        if (since and day < since) or (until and day > until):
            continue
        key = {"conversation": r.get("conversation_id"), "day": day, "tool": r.get("tool")}[by] or "(无)"
        row = rows[key]
        if r.get("endpoint") not in ("search", "fetch"):  # fetch_direct / fetch_proxy: our own requests
            row["own_fetch"] += 1
            continue
        row[r["endpoint"]] += 1
        if r.get("ok"):
            row["billable"] += 1
        else:
            row["failed"] += 1
    return [{"key": k, **v} for k, v in sorted(rows.items())]


def main():
    def arg(name, default=None):
        return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default
    path = Path(arg("--file") or ROOT / "data" / "search_calls.jsonl")
    by = arg("--by", "conversation")
    if by not in ("conversation", "day", "tool"):
        sys.exit("--by 只能是 conversation、day 或 tool")
    rows = summarize(load(path), by, arg("--since"), arg("--until"))
    if "--json" in sys.argv:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return
    total = {k: sum(r[k] for r in rows) for k in ("search", "fetch", "failed", "billable", "own_fetch")}
    print(f"{by:<20} {'search':>7} {'fetch':>7} {'failed':>7} {'billable':>9} {'own_fetch':>10}")
    for r in rows:
        print(f"{str(r['key'])[:20]:<20} {r['search']:>7} {r['fetch']:>7} {r['failed']:>7} {r['billable']:>9} {r['own_fetch']:>10}")
    print(f"{'合计':<18} {total['search']:>7} {total['fetch']:>7} {total['failed']:>7} {total['billable']:>9} {total['own_fetch']:>10}")


if __name__ == "__main__":
    main()

"""Print one block per finished run (all out/<model>/<S>_r<N>/result.json), for the report tables.

usage: python experiments/06-deepseek-agent/summarize_runs.py
"""
import glob
import json
from pathlib import Path

from common import OUT

for f in sorted(glob.glob(str(OUT / "*" / "S*_r*" / "result.json"))):
    d = json.loads(Path(f).read_text(encoding="utf-8"))
    q, p, o, s = d.get("quality") or {}, d.get("pptx") or {}, d.get("outline") or {}, d.get("stability") or {}
    tag = Path(f).parent.name
    t = d["tokens"]
    print(f"{d['model']:16} {tag:12} done={d['completed']} stuck={d.get('stuck_at')} outline={d.get('outline_s')} gen={d.get('generate_s')} "
          f"in={t['input_tokens']} out={t['output_tokens']} reas={t['reasoning_tokens']} req={t['requests']} maxreq={d['max_requests_in_turn']} "
          f"cost=${d['cost_usd_est']} tmpl={d.get('template_id')} nudges={d.get('nudges')}")
    if q:
        print(f"   pages={q['pages']} content={q['content_pages']} pptx_chars={p.get('avg_content_chars')} json_chars={q['avg_content_chars_json']} "
              f"kinds={q['content_layout_kinds']} overflow={q['overflow_pages']} bad={q['bad_titles']} src={q['source_pages']} "
              f"untraced={q['untraced_sources']} ph={q['placeholders']} notes={q['notes_pages']}/{q['pages']} ov={d.get('overview')}")
    if o:
        print(f"   outline searched={o.get('searched_before_outline')}({o.get('searches_before_outline')}) sources={o.get('sources')} "
              f"points={o.get('content_points')} meta={all(o.get('meta_filled', {}).values())}")
    print(f"   rej={[r['error'][:12] + ' ' + r['problems'][:160] for r in s.get('write_slides_rejected', [])]} badjson={s.get('bad_json_args')} "
          f"unk={s.get('unknown_tool')} unav={s.get('unavailable_tool')} wsb={s.get('write_slides_before_approval')} ask={s.get('ask_user_calls_before_approval')} "
          f"after={s.get('after_propose_outline_same_turn')} ovf={s.get('overflow_reports')} thin={s.get('too_little_reports')} "
          f"toolerr={[e['tool'] + ':' + e['error'][:40] for e in s.get('tool_errors', [])]} errors={[e[:50] for e in s.get('errors', [])]}")
    for st in d.get("s4_steps") or []:
        print("   S4", {k: st.get(k) for k in ("text", "changed", "unexpected_changes", "page4_layout", "page6_body_px", "titles", "seconds")})

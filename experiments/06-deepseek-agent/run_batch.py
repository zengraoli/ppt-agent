"""Run several scenarios one after another, with the cost guard (task doc rule 6).

usage: python experiments/06-deepseek-agent/run_batch.py MODEL "S1:1 S2:2 S3:1 S4:1@CONV" [--data NAME --port N --tag T]
Stops before the next run once the DeepSeek balance has dropped by more than LIMIT_CNY since the experiment started.
"""
import json
import subprocess
import sys

from common import EXP, OUT, balance

START_CNY = 56.30  # balance when the experiment started (2026-12-13)
LIMIT_CNY = 35.0   # about 5 USD


def main():
    model, plan = sys.argv[1], sys.argv[2].split()
    extra = sys.argv[3:]
    for item in plan:
        scen, rest = item.split(":")
        rnum, _, src = rest.partition("@")
        if model != "gpt":
            b = float(balance()["balance_infos"][0]["total_balance"])
            spent = START_CNY - b
            print(f"== balance {b:.2f} CNY, spent {spent:.2f}", flush=True)
            if spent > LIMIT_CNY:
                print("== cost limit reached, stopping", flush=True)
                return
        cmd = [sys.executable, str(EXP / "run_scenario.py"), model, scen, rnum, *(["--from", src] if src else []), *extra]
        tag = "_".join(x for x in (model, scen, extra[extra.index("--tag") + 1] if "--tag" in extra else "", f"r{rnum}") if x)
        with (OUT / f"log_{tag}.txt").open("w", encoding="utf-8") as f:
            p = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
        line = next((l for l in (OUT / f"log_{tag}.txt").read_text(encoding="utf-8").splitlines() if l.startswith("RESULT")), "RESULT {}")
        r = json.loads(line[7:])
        print(f"== {tag}: exit {p.returncode} completed={r.get('completed')} stuck_at={r.get('stuck_at')} outline_s={r.get('outline_s')} "
              f"generate_s={r.get('generate_s')} cost={r.get('cost_usd_est')} conv={r.get('conv')}", flush=True)


if __name__ == "__main__":
    main()

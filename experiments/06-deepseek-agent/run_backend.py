"""Start an experiment backend (task doc section 3).

usage: python experiments/06-deepseek-agent/run_backend.py deepseek-flash|deepseek-v4-pro|gpt [--port N]
       [--effort-plan low|medium|high] [--data NAME] [--compact-tokens N]

deepseek-*: DeepSeek is the main model. The key is read from .env and passed to the child process through its
environment only (never on a command line, never printed).
gpt: control group with the normal .env OpenAI settings, but its own data dir, so data/app.db and the :8000 instance
are untouched; image generation is blocked (IMAGE_CALL_LIMIT=1 plus one seed line in that dir's image_calls.jsonl).

Data goes to data/exp/<NAME> (default: the model name). Logs go to experiments/06-deepseek-agent/out/.
"""
import os
import subprocess
import sys

from common import OUT, PORTS, ROOT, env_value

SEED = '{"purpose": "experiment seed: blocks image generation (IMAGE_CALL_LIMIT=1)"}\n'


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def main():
    model = sys.argv[1]
    port = int(arg("--port", PORTS[model]))
    data = arg("--data", model)
    env = dict(os.environ)
    for k in ("OPENAI_BASE_URL", "OPENAI_API_KEY", "OPENAI_TEXT_MODEL", "OPENAI_PROXY_URL"):
        env.pop(k, None)
    env.update({"DATA_DIR": f"./data/exp/{data}", "PYTHONIOENCODING": "utf-8"})
    if model == "gpt":
        d = ROOT / "data" / "exp" / data
        d.mkdir(parents=True, exist_ok=True)
        calls = d / "image_calls.jsonl"
        if not calls.exists():
            calls.write_text(SEED, encoding="utf-8")
        env["IMAGE_CALL_LIMIT"] = "1"
    else:
        key = env_value("DEEPSEEK_API_KEY")
        if not key:
            sys.exit("DEEPSEEK_API_KEY missing in .env")
        env.update({"OPENAI_BASE_URL": "https://api.deepseek.com", "OPENAI_API_KEY": key,
                    "OPENAI_TEXT_MODEL": model, "OPENAI_PROXY_URL": ""})
    if arg("--effort-plan"):
        env["OPENAI_REASONING_EFFORT_PLAN"] = arg("--effort-plan")
    if arg("--compact-tokens"):
        env["CONTEXT_COMPACT_TOKENS"] = arg("--compact-tokens")
    OUT.mkdir(parents=True, exist_ok=True)
    log = OUT / f"backend_{data}_{port}.log"
    print(f"starting {model} on :{port}, data/exp/{data}, log {log.relative_to(ROOT)}", flush=True)
    with log.open("a", encoding="utf-8") as f:
        p = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)],
                             cwd=ROOT / "backend", env=env, stdout=f, stderr=subprocess.STDOUT)
        try:
            sys.exit(p.wait())
        except KeyboardInterrupt:
            p.terminate()


if __name__ == "__main__":
    main()

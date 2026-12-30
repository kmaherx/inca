"""Give one agent the medium and the prompt, and save what it makes in runs/<name>/.

    sudo python3 harness/run.py <name> <model in settings.yaml>
"""
import json
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import yaml

import prime_agent

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = yaml.safe_load((ROOT / "settings.yaml").read_text())
PROMPT = (ROOT / "prompts/solo.md").read_text().strip()
FOLDER = prime_agent.HOME / "run"


def main(name, model_name):
    out = ROOT / "runs" / name
    out.mkdir(parents=True)
    prepare()
    started, process = time.time(), prime_agent.start(name, SETTINGS["models"][model_name], out / "prime_agent.log")
    ended = "error"
    try:
        ended = run_agent(SETTINGS["models"][model_name])
    finally:
        process.terminate()
        summary = {"model": model_name, "effort": SETTINGS["effort"], "prompt": PROMPT, "ended": ended, "seconds": round(time.time() - started)}
        save(out, summary)


def prepare():
    """A fresh folder that holds only the medium. The agent cannot read this repo."""
    prime_agent.clear()
    shutil.rmtree(FOLDER, ignore_errors=True)
    shutil.copytree(ROOT / "medium", FOLDER / "work/medium", ignore=shutil.ignore_patterns("__pycache__"))
    subprocess.run(["chown", "-R", "player:player", str(FOLDER)], check=True)
    shutil.copy(ROOT / "harness/no_internet.py", "/usr/local/lib/no_internet.py")


def run_agent(model):
    """Send the prompt and wait until the agent is done. Returns why it ended."""
    client, watcher = prime_agent.Client(), prime_agent.Client()
    session, replies = client.create(FOLDER, model, SETTINGS["effort"]), []
    ask = lambda: replies.append(client.ask("prompt_and_wait", activeSessionId=session, message=PROMPT))
    threading.Thread(target=ask, daemon=True).start()
    began = busy_at = time.time()
    while time.time() - began < SETTINGS["minutes"] * 60:
        time.sleep(1)
        if not replies or watcher.is_busy():
            busy_at = time.time()
        if time.time() - busy_at > SETTINGS["idle_seconds"]:
            return "finished" if replies[0].get("success") else f"failed: {replies[0].get('error')}"
    return "out of time"


def save(out, summary):
    """Keep the agent's folder and transcript, and export its film."""
    for part in ("work", "session"):
        if (FOLDER / part).exists():
            shutil.copytree(FOLDER / part, out / part, symlinks=True)
    export = [sys.executable, str(ROOT / "medium/export.py"), str(out / "work/film.npy"), str(out / "film.mp4")]
    summary["exported"] = subprocess.run(export, check=False).returncode == 0
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main(*sys.argv[1:])

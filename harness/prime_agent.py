"""Start Prime Agent as the user `player`, with no internet except the relay, and talk to it."""
import json
import os
import pwd
import shutil
import socket
import subprocess
import time
from pathlib import Path

HOME = Path("/home/player")
AGENT = HOME / ".prime/agent"
INSTALLED = ("kernel-python", "kernel-venv", "models", "auth.json")    # what stays between runs
SOCKET = HOME / "prime.sock"
PORT = 47811                                                          # the relay
APIS = {"openai": ("openai-responses", "/v1"), "anthropic": ("anthropic-messages", ""), "google": ("google-generative-ai", "/v1beta")}
ENVIRONMENT = {
    "HOME": str(HOME),
    "USER": "player",
    "LANG": "C.UTF-8",
    "PATH": f"{AGENT}/kernel-venv/bin:{HOME}/.local/bin:/usr/local/bin:/usr/bin:/bin",
    **{f"{name}_API_KEY": "held-by-the-relay" for name in ("OPENAI", "ANTHROPIC", "GEMINI")},
    "PI_OFFLINE": "1",
    "RLM_MAX_DEPTH": "0",                                             # no subagents
}


# ============================================================================
# Start and clear
# ============================================================================

def clear():
    """Stop anything `player` is running and remove earlier sessions, so that a run starts fresh."""
    subprocess.run(["pkill", "-9", "-u", "player"], check=False)
    SOCKET.unlink(missing_ok=True)
    for path in AGENT.iterdir():
        if path.name not in INSTALLED:
            shutil.rmtree(path) if path.is_dir() else path.unlink()


def start(run, model, log):
    """Start Prime Agent and wait until it answers."""
    write_model(run, model)
    lock = ["/usr/bin/python3", "/usr/local/lib/no_internet.py", str(PORT)]
    agent = [str(HOME / ".local/bin/prime-agent"), "--mode", "daemon", "--daemon-socket", str(SOCKET), "--offline"]
    as_player = ["setpriv", "--reuid=player", "--regid=player", "--clear-groups"]
    process = subprocess.Popen(as_player + lock + agent, env=ENVIRONMENT, cwd=HOME, stdout=log.open("w"), stderr=subprocess.STDOUT)
    for _ in range(150):
        if SOCKET.exists():
            return process
        time.sleep(0.2)
    process.kill()
    raise RuntimeError(f"prime-agent did not start; see {log}")


def write_model(run, model):
    """Tell Prime Agent about the one model, and to reach it through the relay."""
    api, path = APIS[model["provider"]]
    levels = {"off": None, "minimal": None, **{level: level for level in ("low", "medium", "high")}}
    entry = {
        "id": model["id"], "name": model["name"], "api": api, "reasoning": True, "thinkingLevelMap": levels, "input": ["text", "image"],
        "cost": {"input": model["input"], "output": model["output"], "cacheRead": model["cache_read"], "cacheWrite": model["cache_write"]},
        "contextWindow": model["context"], "maxTokens": model["max_output"],
    }
    file = AGENT / "models.json"
    file.write_text(json.dumps({"providers": {model["provider"]: {"baseUrl": f"http://127.0.0.1:{PORT}/{run}{path}", "models": [entry]}}}))
    shutil.chown(file, "player", "player")


# ============================================================================
# Talk
# ============================================================================

class Client:
    """One connection to Prime Agent."""

    def __init__(self):
        self.socket, self.asked = socket.socket(socket.AF_UNIX), 0
        os.seteuid(pwd.getpwnam("player").pw_uid)                     # it only answers its own user
        try:
            self.socket.connect(str(SOCKET))
        finally:
            os.seteuid(0)
        self.lines = self.socket.makefile("rw")
        self.lines.readline()                                         # its greeting

    def ask(self, command, **details):
        """Send one command and wait for its reply."""
        self.asked += 1
        message = {"type": "command", "id": str(self.asked), "protocol": {"name": "prime-agent.daemon", "version": 7}, "command": {"type": command, **details}}
        self.lines.write(json.dumps(message) + "\n")
        self.lines.flush()
        for line in self.lines:
            reply = json.loads(line)
            if reply.get("type") == "response" and reply.get("id") == str(self.asked):
                return reply
        raise RuntimeError(f"prime-agent closed the connection during {command}")

    def create(self, folder, model, effort):
        """Start a session in folder/work and return its id."""
        config = {"cwd": f"{folder}/work", "sessionDir": f"{folder}/session", "provider": model["provider"], "model": model["id"], "thinking": effort, "subagentEffort": "off"}
        reply = self.ask("create", name="agent", config=config, launchEnv=ENVIRONMENT, telemetryDisabled=True)
        if not reply.get("success"):
            raise RuntimeError(reply)
        session = reply["data"]["activeSessionId"]
        self.ask("set_rlm_max_depth", activeSessionId=session, maxDepth=0)
        return session

    def is_busy(self):
        return any(session.get("activity") != "idle" for session in self.ask("list")["data"]["sessions"])

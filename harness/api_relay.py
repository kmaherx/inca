"""Pass the agent's requests on to its model's API, so the agent never holds a key and cannot overspend.

Runs as a user the agent cannot read. Keys come from ../.env. Every request is noted in spending.jsonl.
"""
import http.client
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

import yaml

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = yaml.safe_load((ROOT / "settings.yaml").read_text())
MODELS = {model["id"]: model for model in SETTINGS["models"].values()}
LOG = ROOT / "spending.jsonl"
PORT = 47811

HOSTS = {"openai": "api.openai.com", "anthropic": "api.anthropic.com", "google": "generativelanguage.googleapis.com"}
KEY_NAMES = {"openai": ["OPENAI_API_KEY"], "anthropic": ["ANTHROPIC_API_KEY"], "google": ["GEMINI_API_KEY", "GOOGLE_API_KEY"]}
PATHS = {
    "openai": re.compile(r"/v1/responses"),
    "anthropic": re.compile(r"/v1/messages(/count_tokens)?"),
    "google": re.compile(r"/v1beta/models/(?P<model>[^/:]+):(streamGenerateContent|generateContent)"),
}
PASSED_ON = ("accept", "openai-beta", "anthropic-beta")
PASSED_BACK = ("content-type", "retry-after", "x-request-id", "request-id")


# ============================================================================
# What a request is, and whether it may go through
# ============================================================================

def route(path):
    """/<run>/<api path> -> (run, provider or None, api path)"""
    _, run, rest = path.split("/", 2)
    provider = next((name for name, allowed in PATHS.items() if allowed.fullmatch("/" + rest)), None)
    return run, provider, "/" + rest


def model_of(provider, path, body):
    return PATHS["google"].fullmatch(path)["model"] if provider == "google" else body.get("model")


def refusal(provider, model, body, spent):
    """Why a request may not go through, or None."""
    if provider is None:
        return "this address is not available"
    if MODELS.get(model, {}).get("provider") != provider:
        return f"model {model} is not available"
    if body.get("mcp_servers") or not all(is_local(provider, tool) for tool in body.get("tools") or []):
        return "tools that run on the provider's servers are not available"
    if spent >= SETTINGS["dollars_per_run"]:
        return "this run has spent its budget"
    return None


def is_local(provider, tool):
    """A tool that runs on the agent's own computer, and not one like web search."""
    if provider == "google":
        return set(tool) <= {"functionDeclarations", "function_declarations"}
    return tool.get("type", "custom") in ("function", "custom")


# ============================================================================
# Money
# ============================================================================

def dollars(model, usage):
    """What a request cost, from the usage its provider reports."""
    price = MODELS[model]
    fresh, cached, written, output = {"openai": openai_tokens, "anthropic": anthropic_tokens, "google": google_tokens}[price["provider"]](usage)
    long = price.get("long") and fresh + cached + written > 272_000
    read = fresh * price["input"] + cached * price["cache_read"] + written * price["cache_write"]
    return (read * (2 if long else 1) + output * price["output"] * (1.5 if long else 1)) / 1e6


def openai_tokens(usage):
    details = usage.get("input_tokens_details") or {}
    cached, written = details.get("cached_tokens") or 0, details.get("cache_write_tokens") or 0
    return usage.get("input_tokens", 0) - cached - written, cached, written, usage.get("output_tokens", 0)


def anthropic_tokens(usage):
    hour = (usage.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
    written = (usage.get("cache_creation_input_tokens") or 0) + 0.6 * hour     # an hour's write costs 1.6 times as much
    return usage.get("input_tokens", 0), usage.get("cache_read_input_tokens") or 0, written, usage.get("output_tokens", 0)


def google_tokens(usage):
    cached = usage.get("cachedContentTokenCount") or 0
    output = (usage.get("candidatesTokenCount") or 0) + (usage.get("thoughtsTokenCount") or 0)
    return (usage.get("promptTokenCount") or 0) - cached, cached, 0, output


class Spending:
    """What each run has spent, kept in spending.jsonl."""

    def __init__(self):
        self.lock = threading.Lock()
        lines = [json.loads(line) for line in LOG.read_text().splitlines()] if LOG.exists() else []
        self.by_run = {}
        for line in lines:
            self.add(line["run"], line["dollars"])

    def add(self, run, amount):
        self.by_run[run] = self.by_run.get(run, 0) + amount

    def note(self, run, amount, **details):
        with self.lock:
            self.add(run, amount)
            with LOG.open("a") as log:
                log.write(json.dumps({"time": round(time.time()), "run": run, "dollars": amount, **details}) + "\n")


# ============================================================================
# Reading the usage out of an answer as it goes by
# ============================================================================

def usage_in(event):
    """The usage in one piece of an answer, whichever provider sent it."""
    holders = (event, event.get("response"), event.get("message"))
    found = [holder.get(name) for holder in holders if isinstance(holder, dict) for name in ("usage", "usageMetadata")]
    return {key: value for usage in found if usage for key, value in usage.items() if value is not None}


def parse(line):
    """One line of an answer: a piece of a stream, or nothing."""
    try:
        event = json.loads(line.removeprefix(b"data:"))
    except ValueError:
        return {}
    return event if isinstance(event, dict) else {}


# ============================================================================
# The relay
# ============================================================================

def read_keys():
    lines = (ROOT.parent / ".env").read_text().splitlines()
    env = {name.strip(): value.strip().strip("\"'") for name, _, value in (line.partition("=") for line in lines)}
    return {provider: next((env[name] for name in names if name in env), None) for provider, names in KEY_NAMES.items()}


def headers_for(provider, key, asked):
    secret = {"openai": {"Authorization": f"Bearer {key}"}, "anthropic": {"x-api-key": key, "anthropic-version": "2023-06-01"}, "google": {"x-goog-api-key": key}}
    return {"Content-Type": "application/json", **{name: asked[name] for name in PASSED_ON if asked[name]}, **secret[provider]}


class Relay(BaseHTTPRequestHandler):
    keys, spending = {}, None

    def do_POST(self):
        raw = self.rfile.read(int(self.headers["Content-Length"]))
        body, address = json.loads(raw), urlsplit(self.path)
        run, provider, path = route(address.path)
        model = model_of(provider, path, body)
        reason = refusal(provider, model, body, self.spending.by_run.get(run, 0))
        if reason:
            self.spending.note(run, 0, model=model, refused=reason)
            return self.refuse(reason)
        query = urlencode([(name, value) for name, value in parse_qsl(address.query) if name != "key"])
        self.pass_on(run, provider, model, path, query, raw)

    def pass_on(self, run, provider, model, path, query, raw):
        """Send the request, hand the answer back as it arrives, and note what it cost."""
        status, usage = None, {}
        connection = http.client.HTTPSConnection(HOSTS[provider], timeout=600)
        try:
            connection.request("POST", path + ("?" + query if query else ""), raw, headers_for(provider, self.keys[provider], self.headers))
            answer = connection.getresponse()
            status = answer.status
            self.start(status, {name: answer.getheader(name) for name in PASSED_BACK})
            usage = self.hand_back(answer)
        finally:
            connection.close()
            counts_only = path.endswith("/count_tokens")
            self.spending.note(run, 0 if counts_only else dollars(model, usage), model=model, status=status, usage=usage)

    def hand_back(self, answer):
        """Copy the answer to the agent, and return the usage it reported."""
        if "event-stream" not in (answer.getheader("content-type") or ""):
            whole = answer.read()
            self.wfile.write(whole)
            return usage_in(parse(whole))
        usage = {}
        while line := answer.readline():
            self.wfile.write(line)
            self.wfile.flush()
            usage |= usage_in(parse(line))
        return usage

    def refuse(self, reason):
        self.start(400, {"content-type": "application/json"})
        self.wfile.write(json.dumps({"type": "error", "error": {"type": "invalid_request_error", "message": reason}}).encode())

    def start(self, status, headers):
        self.send_response(status)
        for name, value in headers.items():
            if value:
                self.send_header(name, value)
        self.end_headers()

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    Relay.keys, Relay.spending = read_keys(), Spending()
    ThreadingHTTPServer(("127.0.0.1", PORT), Relay).serve_forever()

"""The relay lets through only the agent's own model, only local tools, and only within budget."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "harness"))
import api_relay as relay  # noqa: E402

SOL, SONNET, NEON = "gpt-6.2-sol", "claude-sonnet-5-6", "gemini-4-neon"


def test_routes():
    assert relay.route("/a/v1/responses") == ("a", "openai", "/v1/responses")
    assert relay.route("/a/v1/messages")[1] == "anthropic"
    path = f"/v1beta/models/{NEON}:streamGenerateContent"
    assert relay.route("/a" + path) == ("a", "google", path) and relay.model_of("google", path, {}) == NEON
    assert relay.route("/a/v1/files")[1] is None


@pytest.mark.parametrize("provider, model, body, spent, allowed", [
    ("openai", SOL, {"tools": [{"type": "function"}]}, 0, True),
    ("openai", SOL, {"tools": [{"type": "web_search"}]}, 0, False),
    ("openai", SONNET, {}, 0, False),
    ("anthropic", SONNET, {"tools": [{"name": "python"}]}, 0, True),
    ("anthropic", SONNET, {"tools": [{"type": "web_search_20250305"}]}, 0, False),
    ("anthropic", SONNET, {"mcp_servers": [{}]}, 0, False),
    ("google", NEON, {"tools": [{"functionDeclarations": []}]}, 0, True),
    ("google", NEON, {"tools": [{"googleSearch": {}}]}, 0, False),
    ("google", NEON, {}, 8, False),
    (None, SOL, {}, 0, False),
])
def test_what_may_go_through(provider, model, body, spent, allowed):
    assert (relay.refusal(provider, model, body, spent) is None) == allowed


def test_costs():
    assert relay.dollars(SOL, {"input_tokens": 200_000, "input_tokens_details": {"cached_tokens": 100_000}, "output_tokens": 10_000}) == pytest.approx(0.31)
    assert relay.dollars(SOL, {"input_tokens": 300_000, "output_tokens": 10_000}) == pytest.approx(1.35)
    hour = {"input_tokens": 0, "cache_creation_input_tokens": 1_000_000, "cache_creation": {"ephemeral_1h_input_tokens": 1_000_000}}
    assert relay.dollars(SONNET, hour) == pytest.approx(4)
    assert relay.dollars(NEON, {"promptTokenCount": 100_000, "candidatesTokenCount": 5_000, "thoughtsTokenCount": 5_000}) == pytest.approx(0.45)

"""Optional, explicit Groq compatibility probe; no Vhin data or paid fallback.

A successful result only verifies the tested Responses API operations, not
Codex, Omnigent integration, or the account's free-plan billing status.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

ENDPOINT = "https://api.groq.com/openai/v1/responses"
DEFAULT_MODEL = "openai/gpt-oss-20b"
TOOL = {
    "type": "function",
    "name": "get_fixture_total",
    "description": "Returns a synthetic fixture total. No real data.",
    "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    "strict": True,
}


class RejectRedirect(urllib.request.HTTPRedirectHandler):
    """Do not forward a bearer credential to another endpoint."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(key: str, payload: dict):
    # Never print the bearer token, response body, or model reasoning.
    req = urllib.request.Request(
        ENDPOINT, data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        return urllib.request.build_opener(RejectRedirect()).open(req, timeout=45)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"Groq HTTP {error.code}; response withheld") from None
    except urllib.error.URLError as error:
        raise RuntimeError(f"Groq connection failed: {type(error.reason).__name__}") from None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="send synthetic requests to Groq")
    parser.add_argument("--model", choices=[DEFAULT_MODEL, "openai/gpt-oss-120b"], default=DEFAULT_MODEL)
    args = parser.parse_args()
    if not args.run:
        print(f"Candidate: {args.model}; no network request was sent.")
        print("Run with --run only after verifying your Groq account's free-plan limits.")
        return 0
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        print("GROQ_API_KEY is absent. Configure it locally; no request was sent.", file=sys.stderr)
        return 2
    user_input = {"role": "user", "content": "Call get_fixture_total once, then answer with its value."}
    payload = {
        "model": args.model,
        "input": [user_input],
        "tools": [TOOL],
        "tool_choice": "required",
        "max_output_tokens": 512,
    }
    try:
        with request(key, payload) as response:
            first = json.load(response)
        call = next(
            (item for item in first.get("output", [])
             if item.get("type") == "function_call" and item.get("name") == TOOL["name"]),
            None,
        )
        if not call or not call.get("call_id"):
            raise RuntimeError("Responses did not return the requested fixture function call")
        print("PASS: non-streaming Responses function call")
        # Resend input history rather than depending on previous_response_id.
        followup = {
            "model": args.model,
            "input": [user_input, call, {
                "type": "function_call_output", "call_id": call["call_id"], "output": "42",
            }],
            "tools": [TOOL],
            "tool_choice": "none",
            "max_output_tokens": 512,
            "stream": True,
        }
        public_text = []
        completed = False
        with request(key, followup) as response:
            for line in response:
                if not line.startswith(b"data:"):
                    continue
                data = line[5:].strip()
                if data == b"[DONE]":
                    break
                event = json.loads(data)
                kind = event.get("type")
                if kind == "response.output_text.delta":
                    public_text.append(event.get("delta", ""))
                elif kind == "response.completed":
                    completed = True
                elif kind in {"error", "response.failed", "response.incomplete"}:
                    raise RuntimeError(f"stream ended with {kind}")
        if not completed or "42" not in "".join(public_text):
            raise RuntimeError("stream did not complete with the synthetic tool result")
        print("PASS: streamed follow-up with synthetic tool result")
        print("Codex compatibility and harness security are still unverified.")
        return 0
    except (RuntimeError, ValueError, KeyError, TypeError) as error:
        print(f"Probe failed: {type(error).__name__}: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

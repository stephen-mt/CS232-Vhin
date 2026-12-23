"""Verify real Omnigent create/get/list-items across a loopback server restart.

Run from Vhin with the locked Omnigent environment already installed. No model
request, external agent execution, credentials or telemetry are needed.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from omnigent_client import OmnigentClient


AGENT = """spec_version: 1
name: vhin-session-probe
description: Isolated session metadata smoke test
executor:
  type: omnigent
  config:
    harness: codex
    web_search: false
    disable_native_tools: true
prompt: Reply briefly. Do not invoke tools.
async: false
timers: false
"""


def start_server(root: Path, port: int, env: dict[str, str], log) -> subprocess.Popen:
    process = subprocess.Popen(
        [
            str(Path(sys.executable).parent / "omnigent"),
            "server", "--host", "127.0.0.1", "--port", str(port),
            "--database-uri", f"sqlite:///{root / 'state/chat.db'}",
            "--artifact-location", str(root / "state/artifacts"),
            "--agent", str(root / "agent"), "--no-open",
        ],
        env=env, cwd=root, stdout=log, stderr=subprocess.STDOUT,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        with httpx.Client(trust_env=False, timeout=1) as client:
            for _ in range(45):
                if process.poll() is not None:
                    raise RuntimeError("Omnigent exited before readiness")
                try:
                    if client.get(f"{base}/v1/info").is_success:
                        return process
                except httpx.HTTPError:
                    pass
                time.sleep(1)
        raise RuntimeError("Omnigent did not become ready")
    except BaseException:
        stop_server(process)
        raise


def stop_server(process: subprocess.Popen) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


async def create(base: str) -> str:
    async with httpx.AsyncClient(trust_env=False, timeout=5) as http:
        response = await http.get(f"{base}/v1/agents")
        response.raise_for_status()
    agent = next(a for a in response.json()["data"] if a["name"] == "vhin-session-probe")
    assert agent["harness"] == "codex", agent["harness"]
    async with OmnigentClient(base_url=base, timeout=20) as client:
        session = await client.sessions.create_from_agent_id(
            agent["id"], title="Vhin isolated smoke"
        )
        assert session.agent_id == agent["id"] and session.harness == "codex"
        print("PASS: registered Codex-harness session created")
        return session.id


async def reopen(base: str, session_id: str) -> None:
    async with OmnigentClient(base_url=base, timeout=20) as client:
        session = await client.sessions.get(session_id)
        assert session.id == session_id and session.title == "Vhin isolated smoke"
        items = await client.sessions.list_items(session_id)
        assert items.data == [], "new session unexpectedly contains items"
        print("PASS: persisted session reopened after restart; no items")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, default=Path(".local"))
    args = parser.parse_args()
    args.state_dir.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="omnigent-smoke-", dir=args.state_dir)).resolve()
    for folder in ("agent", "state", "config"):
        (root / folder).mkdir()
    (root / "agent/config.yaml").write_text(AGENT, encoding="utf-8")
    (root / "config/config.yaml").write_text("telemetry: false\n", encoding="utf-8")
    env = dict(os.environ)
    env.update(
        OMNIGENT_DATA_DIR=str(root / "state"),
        OMNIGENT_CONFIG_HOME=str(root / "config"),
        OMNIGENT_DISABLE_TELEMETRY="1",
        OMNIGENT_NO_UPDATE_CHECK="1",
        DO_NOT_TRACK="1",
    )
    # Check the exact upstream opt-out before starting a server that could
    # otherwise reach its telemetry configuration service.
    subprocess.run(
        [sys.executable, "-c",
         "from omnigent.telemetry import init_client,is_disabled; "
         "from omnigent.telemetry.client import get_client; "
         "assert is_disabled(); init_client(config={'telemetry': False}); "
         "assert get_client() is None"],
        env=env, check=True, cwd=root,
    )
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    with (root / "server.log").open("w", encoding="utf-8") as log:
        process = start_server(root, port, env, log)
        try:
            session_id = asyncio.run(create(base))
        finally:
            stop_server(process)
        process = start_server(root, port, env, log)
        try:
            asyncio.run(reopen(base, session_id))
        finally:
            stop_server(process)
    print("Local state and logs:", root)


if __name__ == "__main__":
    main()

"""Run the pinned Unity Catalog server and initialize its local sample catalog.

The upstream launcher owns the JVM and schema upgrades. Vhin only coordinates
bootstrap, native permission grants, snippet sync and local token renewal.
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import tempfile
import time
from pathlib import Path

import httpx

from vhin.config import Config
from vhin.ontology import client


def atomic_token(path: Path, token: str) -> None:
    if not token.strip():
        raise RuntimeError("Unity Catalog returned an empty token")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,delete=False) as out:
        temporary=Path(out.name)
        out.write(token.strip() + "\n")
    try:temporary.replace(path)
    finally:temporary.unlink(missing_ok=True)


def mint_tokens(cfg: Config, home: Path, demo: Path) -> None:
    if cfg.admin_token_file is None:
        raise RuntimeError("Missing local operator token path")
    admin = subprocess.check_output(
        [str(cfg.unity_root / "bin/uc-admin-token")], cwd=home, text=True
    )
    atomic_token(cfg.admin_token_file, admin)
    # The native DevToken utility issues short-lived (24 h) local sample
    # analyst credentials. Never print them or put their value in CLI arguments.
    cp = (cfg.unity_root / "server/target/classpath").read_text().strip()
    analyst = subprocess.check_output(
        ["java", "-cp", cp, str(demo / "setup/DevToken.java"), cfg.analyst],
        cwd=home, text=True,
    )
    atomic_token(cfg.token_file, analyst)


def bootstrap(cfg: Config, demo: Path) -> None:
    # Reuse the pinned Unity sample loader, dataset generator, and source
    # connector, not a second catalog or knowledge index.
    from generate_retail import generate_retail
    from load_catalog import load_catalog, ensure_source

    admin = client(cfg, True)
    load_catalog(admin, generate_retail(cfg.retail_root))
    with httpx.Client(base_url=cfg.uc_url, timeout=30, trust_env=False,
                      headers={"Authorization": "Bearer " + cfg.token(True)}) as http:
        response = http.post(
            "/api/1.0/unity-control/scim2/Users",
            json={"displayName": "Analyst", "emails": [{"value": cfg.analyst, "primary": True}]},
        )
        if not response.is_success and not (
            response.status_code in {400, 409} and "already" in response.text.lower()
        ):
            raise RuntimeError(f"Unity analyst creation failed (HTTP {response.status_code})")
    for kind, resource, privilege in (
        ("catalog", "acme", "USE CATALOG"), ("schema", "acme.sales", "USE SCHEMA"),
        ("table", "acme.sales.orders", "SELECT"), ("table", "acme.sales.customers", "SELECT"),
    ):
        admin.request("PATCH", f"/permissions/{kind}/{resource}", json={
            "changes": [{"principal": cfg.analyst, "add": [privilege], "remove": []}],
        })
    source = ensure_source(admin, "Acme wiki")
    connector = Path(sys.executable).with_name("uc-knowledge")
    subprocess.run([
        str(connector), "sync", "markdown_folder", "--source", source,
        "--option", f"root={demo / 'wiki'}", "--option", "base_url=https://wiki.acme.example",
        "--uri", cfg.uc_url,
    ], env={"PATH": os.environ["PATH"], "HOME": str(cfg.state), "LANG": "C.UTF-8",
            "UC_TOKEN": cfg.token(True)}, check=True)
    # The sample grants read only orders and customers; no refund access.
    expected = {"acme.sales.orders", "acme.sales.customers"}
    from vhin.ontology import tables
    visible = {t["id"] for t in tables(cfg)}
    if not expected <= visible or "acme.sales.refunds" in visible:
        raise RuntimeError("Initial sample catalog permissions could not be verified")


def main() -> None:
    cfg = Config.load()
    demo = cfg.unity_root / "examples/knowledge-demo"
    home = Path(os.environ["UC_DEMO_DATA_DIR"]).resolve() / "home"
    ready = cfg.state / "catalog.ready"
    initialized = home.parent / "sample-initialized"
    ready.unlink(missing_ok=True)
    sys.path[:0] = [str(demo / "setup"), str(demo / "data")]
    from uc_server import start_server, _stop_process

    stopping = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stopping.set())
    signal.signal(signal.SIGINT, lambda *_: stopping.set())
    process = None
    try:
        process = start_server(home, int(os.environ["UC_PORT"]), auth=True, repo=cfg.unity_root)
        mint_tokens(cfg, home, demo)
        if not initialized.exists():
            bootstrap(cfg, demo)
            initialized.touch()
        # Native read verifies token acceptance, even if operator changed grants.
        list(client(cfg).list_domains())
        ready.touch()
        print("Unity Catalog ready", flush=True)
        renew_at = time.monotonic() + 12 * 3600
        while not stopping.wait(2):
            if process.poll() is not None:
                raise RuntimeError("Unity Catalog process exited")
            if time.monotonic() >= renew_at:
                mint_tokens(cfg, home, demo)
                renew_at = time.monotonic() + 12 * 3600
    finally:
        ready.unlink(missing_ok=True)
        if process is not None:
            _stop_process(process)
        (home / "server.pid").unlink(missing_ok=True)


if __name__ == "__main__":
    main()

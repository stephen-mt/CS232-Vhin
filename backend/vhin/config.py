"""Local, single-owner Vhin configuration. No secret is returned by the API."""
from __future__ import annotations
import os
from pathlib import Path
from urllib.parse import urlsplit
from dataclasses import dataclass

ROOT = Path(__file__).resolve().parents[2]

def local_url(value: str) -> str:
    u = urlsplit(value)
    if u.scheme != "http" or u.hostname not in {"localhost", "127.0.0.1"} or u.username or u.password or u.path not in {"", "/"} or u.query or u.fragment:
        raise ValueError("Service URLs must be plain loopback HTTP origins")
    return value.rstrip("/")

def local_model_url(value: str, container=False) -> str:
    expected="http://model:18090/v1" if container else "http://127.0.0.1:18090/v1"
    if value!=expected:
        raise ValueError("Model URL must be the configured private local endpoint")
    return value

@dataclass(frozen=True)
class Config:
    state: Path
    unity_root: Path
    retail_root: Path
    uc_url: str
    omni_url: str
    token_file: Path
    admin_token_file: Path | None
    analyst: str
    inference: bool
    model: str
    provider: str
    docling_python: Path
    docling_artifacts: Path
    catalog: str = "acme"
    upload_schema: str = "vhin"
    harness: str = "codex"
    model_url: str | None = None

    @classmethod
    def load(cls):
        state = Path(os.getenv("VHIN_STATE", ROOT/".local/vhin")).resolve()
        admin = os.getenv("VHIN_UC_ADMIN_TOKEN_FILE")
        harness=os.getenv("VHIN_HARNESS","codex")
        if harness not in {"codex","openai-agents"}:raise ValueError("Unsupported harness")
        inference=os.getenv("VHIN_ENABLE_INFERENCE")=="1"
        if inference and not os.getenv("VHIN_PROVIDER"):raise ValueError("Inference requires explicit provider configuration")
        configured_model=os.getenv("VHIN_LOCAL_MODEL_URL")
        model_url=local_model_url(configured_model,os.getenv("VHIN_CONTAINER")=="1") if configured_model else None
        return cls(state, Path(os.getenv("VHIN_UNITY_ROOT",ROOT/".local/unitycatalog")).resolve(),
            Path(os.getenv("VHIN_RETAIL_ROOT",ROOT/".local/uc-auth-state/retail")).resolve(),
            local_url(os.getenv("VHIN_UC_URL","http://127.0.0.1:18080")),
            local_url(os.getenv("VHIN_OMNI_URL","http://127.0.0.1:16767")),
            Path(os.getenv("VHIN_UC_TOKEN_FILE",ROOT/".local/uc-auth-state/analyst.token")).resolve(),
            Path(admin).resolve() if admin else None, os.getenv("VHIN_ANALYST","analyst@acme.example"),
            inference, os.getenv("VHIN_MODEL","openai/gpt-oss-20b"),
            os.getenv("VHIN_PROVIDER",""), Path(os.getenv("VHIN_DOCLING_PYTHON",ROOT/".local/docling-venv/bin/python")).absolute(),
            Path(os.getenv("VHIN_DOCLING_ARTIFACTS",ROOT/".local/docling-models")).resolve(),
            os.getenv("VHIN_CATALOG","acme"),os.getenv("VHIN_UPLOAD_SCHEMA","vhin"),harness,model_url)

    def token(self, admin=False):
        p = self.admin_token_file if admin else self.token_file
        if not p or not p.is_file():
            raise ValueError("Required local Unity token file is not configured")
        token = p.read_text().strip()
        if not token:
            raise ValueError("Empty Unity token file")
        return token

    def ensure(self):
        for folder in ("agents","bundles","results","charts","uploads","documents"):
            (self.state/folder).mkdir(parents=True,exist_ok=True)

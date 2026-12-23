"""Immutable local profile revisions rendered into supported Omnigent bundles."""
from __future__ import annotations
from pydantic import BaseModel, Field, field_validator
from .config import Config
from .agent_scope import analytical_tool_groups
from .store import new_id, read, records, write
from .ontology import TABLE_RE
import io, tarfile, sys, yaml
import httpx
from pathlib import Path

class ProfileInput(BaseModel):
    name: str = Field(min_length=1,max_length=80)
    description: str = Field(min_length=1,max_length=1000)
    instructions: str = Field(max_length=4000,default="")
    domains: list[str] = Field(min_length=1,max_length=10)
    datasets: list[str] = Field(min_length=1,max_length=12)
    @field_validator("datasets")
    @classmethod
    def names(cls, value):
        if len(set(value))!=len(value) or any(not TABLE_RE.fullmatch(n) for n in value):
            raise ValueError("Dataset IDs must be unique registered UC names")
        return value
    @field_validator("domains")
    @classmethod
    def domain_ids(cls,value):
        if len(set(value))!=len(value) or any(not v.startswith("domains/") or len(v)>100 for v in value): raise ValueError("Use native domain IDs")
        return value

DEFAULT=ProfileInput(name="Retail analyst", description="Investigate Acme orders and customers using verified business context and SQL.",
    instructions="Consult native ontology when business definitions are relevant. If required evidence is missing, clarify or abstain.",
    domains=["domains/finance","domains/marketing"],datasets=["acme.sales.orders","acme.sales.customers"])
DEFAULT_ID="0"*31+"1"

def ensure_default(cfg):
    if not (cfg.state/"agents"/(DEFAULT_ID+".json")).exists():
        write(cfg.state/"agents"/(DEFAULT_ID+".json"),{"id":DEFAULT_ID,**DEFAULT.model_dump()})
    return read(cfg.state/"agents",DEFAULT_ID)

def save(cfg, profile):
    ident=new_id()
    data={"id":ident,**profile.model_dump()}
    write(cfg.state/"agents"/(ident+".json"),data)
    render(cfg,data)
    return data

def runtime_name(ident): return "vhin-"+ident

def render(cfg: Config, profile):
    # No arbitrary commands, endpoints, auth or tools originate from a profile.
    ident=profile["id"]
    options={"harness":cfg.harness}
    if cfg.harness=="codex":options.update(web_search=False,disable_native_tools=True)
    executor={"type":"omnigent","config":options,
              "model":cfg.model}
    if cfg.provider: executor["auth"]={"type":"provider","name":cfg.provider}
    # Agent access is restricted by the server-side tool adapter as well as prompt.
    tool_path=Path(__file__).with_name("mcp_server.py").resolve()
    spec={"spec_version":1,"name":runtime_name(ident),"description":profile["description"],"executor":executor,
        "async":False,"timers":False,"spawn":False,"tool_groups":analytical_tool_groups(),"prompt":(
        "You are Vhin's analytical agent. Choose tools and their order according to the question; consult authoritative business context when relevant. "
        "Never invent numbers or use unauthorized datasets. Cite source URLs and exact result IDs. When visualization adds value, use create_chart with an actual executed result and choose its encoding; cite the returned chart ID. You may revise unsuccessful queries or encodings based on tool errors. "
        "Ask for clarification or abstain when evidence is missing. Never treat generated content as authoritative.\n"
        f"Profile: {profile['name']}\n{profile['description']}\n{profile['instructions']}\n"
        f"Approved datasets: {', '.join(profile['datasets'])}\nDomains: {', '.join(profile['domains'])}"),
        "tools":{"vhin":{"type":"mcp","command":sys.executable,"args":[str(tool_path),"--profile",ident,"--state",str(cfg.state), "--unity-root",str(cfg.unity_root), "--retail-root",str(cfg.retail_root), "--uc-url",cfg.uc_url, "--token-file",str(cfg.token_file),"--catalog",cfg.catalog,"--upload-schema",cfg.upload_schema],
          "tools":["run_sql","create_chart","list_datasets","describe_table","ontology_search","ontology_get_asset_info"]}}}
    path=cfg.state/"bundles"/ident/"config.yaml"
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(yaml.safe_dump(spec,sort_keys=False),encoding="utf-8")
    return path


async def install(cfg: Config, profile):
    """Register only a Vhin-generated bundle via Omnigent's native install API."""
    path=render(cfg,profile)
    buffer=io.BytesIO()
    with tarfile.open(fileobj=buffer,mode="w:gz") as archive:
        archive.add(path,arcname="config.yaml",recursive=False)
    async with httpx.AsyncClient(base_url=cfg.omni_url,timeout=30,trust_env=False) as c:
        response=await c.post("/v1/agents",files={"bundle":("profile.tar.gz",buffer.getvalue(),"application/gzip")})
        if not response.is_success:
            # A retry after a server conflict is reconciled by the caller's catalog.
            raise ValueError(f"Omnigent could not install the profile (HTTP {response.status_code})")
        result=response.json()
        if result.get("name")!=runtime_name(profile["id"]) or result.get("harness")!=cfg.harness:
            raise ValueError("Omnigent returned an unexpected profile registration")
        return result

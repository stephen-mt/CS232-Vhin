"""Real isolated Omnigent host + openai-agents + local model + MCP synthetic probe.

Requires the local model launcher; this is a test fixture, not application logic.
"""
from __future__ import annotations
import asyncio, json, os, subprocess, sys, tempfile, shutil
from pathlib import Path
import yaml
import httpx
from omnigent_client import OmnigentClient

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from vhin.agent_scope import analytical_tool_groups
PY=Path(sys.executable).resolve()
OMNI=Path(sys.executable).parent/"omnigent"
MODEL=os.environ.get("VHIN_MODEL","qwen3-4b-instruct-2507")
PROVIDER="vhin-local"
URL=os.environ.get("VHIN_LOCAL_MODEL_URL","http://127.0.0.1:18090/v1")
SERVER="http://127.0.0.1:16769"
EXPECTED_URL="http://model:18090/v1" if os.environ.get("VHIN_CONTAINER")=="1" else "http://127.0.0.1:18090/v1"


def fixture():
    from mcp.server.fastmcp import FastMCP
    m=FastMCP("Synthetic smoke fixture")
    @m.tool()
    def fixture_total()->dict:
        """Get the verified test fixture total."""
        return {"total":42}
    m.run(transport="stdio")


def run_process(args,env,log,cwd):
    with log.open("w") as out:
        return subprocess.Popen(args,env=env,cwd=cwd,stdout=out,stderr=subprocess.STDOUT)


async def verify():
    if URL!=EXPECTED_URL:raise ValueError("Probe is restricted to the configured local model")
    directory=Path(os.environ.get("VHIN_PREFLIGHT_DIR",ROOT/".local")).resolve()
    directory.mkdir(parents=True,exist_ok=True)
    state=Path(tempfile.mkdtemp(prefix="harness-probe-",dir=directory))
    print("Isolated probe:",state,flush=True)
    passed=False
    home=state/"home";home.mkdir()
    config=state/"config";config.mkdir()
    work=state/"work";work.mkdir()
    data=state/"data";data.mkdir()
    spec={
        "spec_version":1,"name":"vhin-local-fixture","description":"Synthetic tool fixture",
        "executor":{"type":"omnigent","config":{"harness":"openai-agents"},"model":MODEL,
                    "auth":{"type":"provider","name":PROVIDER}},
        "async":False,"timers":False,"spawn":False,"tool_groups":analytical_tool_groups(),
        "prompt":"Answer only using the supplied fixture tool result. Call fixture_total when asked for the total.",
        "tools":{"fixture":{"type":"mcp","command":sys.executable,
                 "args":[str(Path(__file__).resolve()),"--fixture"],"tools":["fixture_total"]}},
    }
    bundle=state/"bundle";bundle.mkdir()
    (bundle/"config.yaml").write_text(yaml.safe_dump(spec))
    (config/"config.yaml").write_text(yaml.safe_dump({"telemetry":False,
        "providers":{PROVIDER:{"kind":"local","openai":{"base_url":URL,
        "wire_api":"chat","api_key_ref":"env:VHIN_LOCAL_API_KEY","context_window":16384,
        "models":{"default":MODEL}}}}}))
    # Never inherit host credentials or model keys. This token authorizes only the
    # dedicated loopback llama-server instance started by the caller.
    key=Path(os.environ["VHIN_LOCAL_KEY_FILE"]).read_text().strip()
    env={"PATH":os.environ["PATH"],"HOME":str(home),"LANG":"C.UTF-8","CODEX_HOME":str(home/"codex"),
         "XDG_CONFIG_HOME":str(home/"config"),"XDG_CACHE_HOME":str(home/"cache"),
         "OMNIGENT_CONFIG_HOME":str(config),"OMNIGENT_DATA_DIR":str(data),
         "OMNIGENT_DISABLE_TELEMETRY":"1","OMNIGENT_NO_UPDATE_CHECK":"1","DO_NOT_TRACK":"1",
         "OPENAI_AGENTS_DISABLE_TRACING":"1","VHIN_LOCAL_API_KEY":key}
    server=run_process([str(OMNI),"server","--host","127.0.0.1","--port","16769",
       "--database-uri",f"sqlite:///{data/'chat.db'}","--artifact-location",str(data/"artifacts"),
       "--agent",str(bundle),"--no-open"],env,state/"server.log",work)
    host=None
    try:
        async with httpx.AsyncClient(trust_env=False) as http:
            for _ in range(60):
                try:
                    if (await http.get(SERVER+"/v1/info",timeout=2)).is_success:break
                except httpx.HTTPError:pass
                if server.poll() is not None:raise RuntimeError("Omnigent server exited")
                await asyncio.sleep(1)
            else:raise RuntimeError("Omnigent server not ready")
        host=run_process([str(OMNI),"host","--server",SERVER,"--non-interactive","--no-open"],
                         env,state/"host.log",work)
        async with OmnigentClient(base_url=SERVER,timeout=30) as c:
            launch_host=None
            for _ in range(75):
                hosts=await c.sessions.list_launch_hosts(harness="openai-agents")
                launch_host=next((h for h in hosts if h.launchable),None)
                if launch_host:break
                if host.poll() is not None:raise RuntimeError("Omnigent host exited")
                await asyncio.sleep(1)
            assert launch_host,"No launchable openai-agents host"
            print("PASS: actual Omnigent host advertises openai-agents",flush=True)
            agent=next(a for a in await c.sessions.list_registered_agents() if a.name==spec["name"])
            print("Registered harness:",agent.harness,flush=True)
            session=await asyncio.wait_for(c.sessions.create_from_agent_id(agent.id,title="Local model fixture",workspace=str(work),host_id=launch_host.host_id),90)
            assert session.host_id==launch_host.host_id and session.runner_id,session
            print("PASS: real session created and bound",flush=True)
            # Use the real typed SDK, subscribe before sending.
            opened=asyncio.Event();events=[]
            async def consume():
                async for e in c.sessions.stream(session.id,opened=opened):
                    events.append(e.type)
            task=asyncio.create_task(consume())
            try:
                await asyncio.wait_for(opened.wait(),20)
                await c.sessions.post_event(session.id,{"type":"message","data":{"role":"user",
                    "content":[{"type":"input_text","text":"Use the fixture_total tool, then report its value."}]}})
                print("Turn submitted",flush=True)
                last_progress=None
                for _ in range(240):
                    await asyncio.sleep(1)
                    snap=await c.sessions.get(session.id)
                    items=(await c.sessions.list_items(session.id,limit=100)).data
                    answers=[i for i in items if i.get("type")=="message" and i.get("role")=="assistant" and not i.get("is_meta")]
                    tool_calls=[i for i in items if i.get("type")=="function_call"]
                    outputs=[i for i in items if i.get("type")=="function_call_output"]
                    progress=(snap.status,len(tool_calls),len(outputs),len(answers))
                    if progress!=last_progress:
                        print(f"Preflight: status={progress[0]} calls={progress[1]} outputs={progress[2]} answers={progress[3]}",flush=True)
                        last_progress=progress
                    if answers and outputs and snap.status=="idle":
                        assert any("42" in json.dumps(i) for i in answers),answers
                        assert any("fixture_total" in str(i.get("name","")) for i in tool_calls),tool_calls
                        assert any("42" in json.dumps(i) for i in outputs),outputs
                        print("PASS: actual local model invoked MCP and produced grounded 42",flush=True)
                        print("Public stream event types:",sorted(set(events)),flush=True)
                        passed=True
                        return
                    if snap.status in {"failed","error"}:raise RuntimeError(f"Upstream status {snap.status}; inspect local logs")
                raise RuntimeError(f"Timed out waiting for completed grounded answer; last progress={last_progress}; inspect {state}/data/logs/runner")
            finally:
                task.cancel();await asyncio.gather(task,return_exceptions=True)
    finally:
        if host and host.poll() is None:host.terminate()
        if server.poll() is None:server.terminate()
        for proc in (host,server):
            if not proc:continue
            try:proc.wait(timeout=20)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
        if passed:shutil.rmtree(state)


if __name__=="__main__":
    if "--fixture" in sys.argv:fixture()
    else:asyncio.run(verify())

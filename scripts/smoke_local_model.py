"""Reproducible, synthetic llama.cpp model capability probe, not an agent loop."""
import json
import os
from pathlib import Path
import httpx

url=os.environ["VHIN_LOCAL_MODEL_URL"]
expected="http://model:18090/v1" if os.getenv("VHIN_CONTAINER")=="1" else "http://127.0.0.1:18090/v1"
assert url==expected,"Probe is restricted to the configured local model"
key=Path(os.environ["VHIN_LOCAL_KEY_FILE"]).read_text().strip()
model=os.environ["VHIN_MODEL"]
tools=[{"type":"function","name":"fixture_total","description":"Retrieve the exact fixture total.",
        "parameters":{"type":"object","properties":{},"required":[],"additionalProperties":False}}]
with httpx.Client(base_url=url,headers={"Authorization":"Bearer "+key},timeout=180,trust_env=False) as c:
    prompt="Call fixture_total and then state the exact value from its returned result."
    response=c.post("/responses",json={"model":model,"input":prompt,"tools":tools,"temperature":0}).raise_for_status().json()
    call=next(i for i in response["output"] if i["type"]=="function_call")
    assert call["name"]=="fixture_total",call
    # A synthetic fixture, not a replacement for the actual MCP harness.
    followup=c.post("/responses",json={"model":model,"input":[{"role":"user","content":prompt},
        call,{"type":"function_call_output","call_id":call["call_id"],"output":json.dumps({"total":42})}],
        "tools":tools,"temperature":0}).raise_for_status().json()
    answer=" ".join(x.get("text","") for i in followup["output"] if i["type"]=="message" for x in i["content"])
    assert "42" in answer,answer
    print("PASS: local model returned a real Responses function call and grounded fixture answer")
    chat=c.post("/chat/completions",json={"model":model,"messages":[{"role":"user","content":prompt}],
        "tools":[{"type":"function","function":{k:v for k,v in tools[0].items() if k!="type"}}],
        "temperature":0}).raise_for_status().json()
    call=chat["choices"][0]["message"]["tool_calls"][0]
    assert call["function"]["name"]=="fixture_total",call
    print("PASS: local model returned a real Chat Completions function call")

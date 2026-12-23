"""Real end-to-end acceptance on a compatible, model-enabled sample workspace."""
from __future__ import annotations
import re
import time
from smoke_vhin_api import call


def ask(session_id, text, previous_answers):
    call(f"/sessions/{session_id}/turn", {"text": text})
    deadline=time.monotonic()+300
    while time.monotonic()<deadline:
        snapshot=call(f"/sessions/{session_id}")
        messages=[i for i in snapshot["items"] if i["kind"]=="message" and i.get("role")=="assistant"]
        if snapshot["status"]=="failed":
            raise RuntimeError("Omnigent turn failed; inspect runtime logs")
        if snapshot["status"]=="idle" and len(messages)>previous_answers:
            return snapshot,messages[-1]["text"],len(messages)
        time.sleep(2)
    raise TimeoutError("Integrated model turn did not finish in 300 seconds")


def main():
    health=call("/health")
    assert health["unity"] and health["omni"] and health["inference_enabled"], health
    profile=next(p for p in call("/agents") if p["name"]=="Retail analyst" and p["active"])
    session=call("/sessions", {"profile_id":profile["id"],"title":"Grounding acceptance"},201)
    sid=session["id"]
    snapshot,answer,count=ask(sid,
        "Use ontology_search to find the relevant orders knowledge, then run_sql to count the rows "
        "in acme.sales.orders. Report the actual count and cite the result ID. Do not guess.",0)
    calls=[i["name"] for i in snapshot["items"] if i["kind"]=="function_call"]
    assert any("ontology_search" in n for n in calls),calls
    assert any("run_sql" in n for n in calls),calls
    results=[call("/results/"+i["result_id"]) for i in snapshot["items"] if i.get("result_id")]
    matching=[r for r in results if r["profile_id"]==profile["id"] and r["rows"]==[[5000]]]
    assert matching,results
    assert any(r["id"] in answer for r in matching),answer
    assert re.search(r"\b5[,. ]?000\b",answer),answer
    print("PASS: real agent retrieved ontology and queried actual sample count",flush=True)
    followed,followup,_=ask(sid,"Without calling any tools again, what was the exact count you just confirmed in this conversation?",count)
    assert len([i for i in followed["items"] if i["kind"]=="function_call"])==len(calls),"Follow-up did not rely on previous context"
    assert re.search(r"\b5[,. ]?000\b",followup),followup
    assert call(f"/sessions/{sid}")["id"]==sid
    print("PASS: real follow-up reused session context",flush=True)


if __name__=="__main__":
    main()

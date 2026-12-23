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
    followed,followup,count=ask(sid,"Without calling any tools again, what was the exact count you just confirmed in this conversation?",count)
    assert len([i for i in followed["items"] if i["kind"]=="function_call"])==len(calls),"Follow-up did not rely on previous context"
    assert re.search(r"\b5[,. ]?000\b",followup),followup
    assert call(f"/sessions/{sid}")["id"]==sid
    print("PASS: real follow-up reused session context",flush=True)
    # No prescribed sequence: ask for a suitable visualization, then check causality.
    visual,_,_=ask(sid,"Compare the number of orders by channel and show a suitable chart based on the actual data.",count)
    artifacts=[call("/charts/"+i["chart_id"]) for i in visual["items"] if i.get("chart_id")]
    assert artifacts,"No actual chart tool artifact"
    reference=call("/query",{"profile_id":profile["id"],"sql":"SELECT channel, count(*) AS n FROM acme.sales.orders GROUP BY channel"})
    expected={str(label):n for label,n in reference["rows"]}
    matched=False
    for a in artifacts:
        result=call("/results/"+a["result_id"])
        assert a["profile_id"]==result["profile_id"]==profile["id"]
        assert a["kind"]!="kpi" and result["row_count"]>1 and not result["truncated"],a
        x,y=map(result["columns"].index,(a["x"],a["y"]))
        assert a["values"]==[{"label":row[x],"value":row[y]} for row in result["rows"]]
        matched |= {str(v["label"]):v["value"] for v in a["values"]}==expected
    assert matched,"Chart does not match independently executed order counts by channel"
    print("PASS: autonomous visualization backed by executed data",flush=True)


if __name__=="__main__":
    main()

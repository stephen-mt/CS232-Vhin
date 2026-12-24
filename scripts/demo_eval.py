"""Live commerce snapshot checks through Vhin's real API, not an LLM judge."""
import argparse
import json
import math
import time
from pathlib import Path
from urllib import request,error


def run(base):
    opener=request.build_opener(request.ProxyHandler({}))
    records=[]
    def call(path,body=None,expected=200):
        req=request.Request(base.rstrip("/")+"/api"+path,data=json.dumps(body).encode() if body is not None else None,headers={"Content-Type":"application/json"})
        try:
            with opener.open(req,timeout=90) as r:
                assert r.status==expected
                return json.load(r)
        except error.HTTPError as e:
            if e.code==expected:return json.load(e)
            raise RuntimeError(f"{path}: {e.code} {e.read().decode()[:400]}") from e
    profiles={p["id"]:p for p in call("/profiles")}
    manifest=call("/manifest")
    if manifest.get("demo_version")!="commerce-2026-v1":raise RuntimeError("Rebuild the bundled commerce snapshot first")
    def search(profile,q,mode="multimodal_ontorank"):
        p=profiles[profile]
        return call("/search",{"query":q,"scope":{"domains":p["domains"],"datasets":p["datasets"]},"mode":mode,"top_k":10})
    def ids(r):return [i["id"] for i in r["results"]]
    def check(name,fn):
        start=time.perf_counter()
        try:
            detail=fn()
            records.append({"case":name,"passed":True,"detail":detail,"elapsed_ms":round((time.perf_counter()-start)*1000)})
            print("PASS",name,detail,flush=True)
        except Exception as exc:
            records.append({"case":name,"passed":False,"detail":str(exc) or type(exc).__name__,"elapsed_ms":round((time.perf_counter()-start)*1000)})
            print("FAIL",name,str(exc),flush=True)
    def authority():
        a=search("commerce","parcel success ratio","multimodal_hybrid")
        b=search("commerce","parcel success ratio")
        observed="commerce-observed-otd";cert="commerce-ontime"
        assert observed in ids(a) and observed in ids(b) and cert in ids(b)
        assert ids(b).index(cert)<ids(b).index(observed)
        assert any(x["learned_id"]==observed for x in b["resolutions"])
        return {"baseline":ids(a),"governed":ids(b),"modes":[a["effective_mode"],b["effective_mode"]]}
    def conflict():
        r=search("operations-demo","carrier claim deadline")
        assert any(set(x["item_ids"])=={"commerce-claims-a","commerce-claims-b"} for x in r["conflicts"])
        return r["conflicts"]
    def isolation():
        a=search("commerce","confidential supplier rebate")
        b=search("finance-demo","confidential supplier rebate")
        assert "commerce-rebate" not in ids(a) and "commerce-rebate" in ids(b)
        return {"commerce":ids(a),"finance":ids(b)}
    def graph():
        a=search("operations-demo","OTD","multimodal_hybrid")
        b=search("operations-demo","OTD")
        assert "commerce-ontime" in ids(b)
        graph_ids=[i["id"] for i in b["results"] if i["score_breakdown"].get("graph_expansion")==1]
        return {"baseline":ids(a),"governed":ids(b),"expanded":graph_ids,"note":"Expansion is query/model dependent; an empty list is a valid measured result."}
    check("governed Page precedes matching learned observation",authority)
    check("certified policy conflict surfaced",conflict)
    check("supplier context isolated by profile",isolation)
    check("graph retrieval trace",graph)
    sessions={name:call("/sessions",{"profile_id":name})["id"] for name in ("commerce","finance-demo","operations-demo")}
    def sql(profile,q):return call(f"/sessions/{sessions[profile]}/sql",{"sql":q})
    def scalar(profile,q):return sql(profile,q)["rows"][0][0]
    def metric():
        p="operations-demo"
        r=call(f"/sessions/{sessions[p]}/metric",{"metric_id":"on_time_delivery","dimensions":[]})
        expected=scalar(p,"SELECT 100.0*SUM(CASE WHEN delivered_date<=promised_date THEN 1 ELSE 0 END)/COUNT(*) FROM fulfillment WHERE delivery_status='delivered'")
        assert math.isclose(r["rows"][0][0],expected,rel_tol=1e-10)
        old=scalar(p,"SELECT 100.0*SUM(CASE WHEN delivered_date<=promised_date THEN 1 ELSE 0 END)/COUNT(*) FROM fulfillment")
        assert expected>old and r["metric_provenance"]["definition_at_execution"]["id"]=="commerce-ontime"
        return {"certified_percent":expected,"legacy_denominator_percent":old}
    def fanout():
        query="SELECT SUM(s.net_amount) FROM sales s JOIN refund_events r ON s.order_id=r.order_id"
        naive=scalar("commerce",query)
        correct=scalar("commerce","SELECT SUM(s.net_amount) FROM sales s JOIN (SELECT DISTINCT order_id FROM refund_events) r ON s.order_id=r.order_id")
        assert naive>correct
        return {"naive_join_vnd":naive,"order_grain_vnd":correct,"overstatement_percent":round(100*(naive/correct-1),2)}
    def finance():
        correct=scalar("finance-demo","SELECT SUM(revenue_target) FROM finance_plan")
        joined=scalar("finance-demo","SELECT SUM(p.revenue_target) FROM finance_plan p JOIN (SELECT DATE_TRUNC('month',order_date) AS month,region,SUM(net_amount) AS revenue FROM sales WHERE status='completed' GROUP BY 1,2) s ON p.month=s.month AND p.region=s.region")
        naive=scalar("finance-demo","SELECT SUM(p.revenue_target) FROM finance_plan p JOIN sales s ON p.month=DATE_TRUNC('month',s.order_date) AND p.region=s.region WHERE s.status='completed'")
        assert joined==correct and naive>correct
        return {"correct_budget_vnd":correct,"raw_join_budget_vnd":naive}
    def guard():
        r=call(f"/sessions/{sessions['commerce']}/sql",{"sql":"SELECT * FROM supplier_terms"},expected=400)
        return r
    check("certified on-time metric versus historical denominator",metric)
    check("refund fanout versus order-grain aggregation",fanout)
    check("monthly plan grain versus raw join",finance)
    check("SQL scope blocks restricted supplier table",guard)
    return {"snapshot_id":manifest["snapshot_id"],"demo_version":manifest["demo_version"],"rows":{k:v["row_count"] for k,v in manifest["tables"].items()},"cases":records,"passed":sum(r["passed"] for r in records),"total":len(records)}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--url",default="http://127.0.0.1:8000");p.add_argument("--output",type=Path)
    a=p.parse_args();result=run(a.url)
    if a.output:a.output.write_text(json.dumps(result,indent=2))
    print(f"{result['passed']}/{result['total']} checks passed")
    raise SystemExit(0 if result["passed"]==result["total"] else 1)

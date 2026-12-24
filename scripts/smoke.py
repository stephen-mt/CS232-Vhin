"""Smoke-test a running synthetic Vhin workspace. Makes new demo sessions; optional upload/chat uses live services."""
import argparse
import json
from pathlib import Path
import time
from urllib import request,error
import uuid


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--url",default="http://127.0.0.1:8000")
    p.add_argument("--document",type=Path,help="Upload the synthetic demo PDF and wait for real extraction")
    p.add_argument("--index",action="store_true",help="Index embeddings through the running ontology service (uses configured provider)")
    p.add_argument("--chat",action="store_true",help="Run a live model turn (configured Gemini required; uses quota)")
    p.add_argument("--learn",action="store_true",help="Extract drafts from an executed SQL statement (uses model quota)")
    a=p.parse_args()
    base=a.url.rstrip("/")+"/api"
    opener=request.build_opener(request.ProxyHandler({}))

    def call(path,data=None,expected=200,timeout=80):
        req=request.Request(base+path,data=json.dumps(data).encode() if data is not None else None,headers={"Content-Type":"application/json"})
        try:
            with opener.open(req,timeout=timeout) as r:
                assert r.status==expected,(r.status,expected)
                return json.load(r)
        except error.HTTPError as e:
            if e.code==expected:return json.load(e)
            raise RuntimeError(f"{path}: HTTP {e.code}: {e.read().decode()[:400]}") from e

    health=call("/health");assert health["ready"],health
    print("PASS health",flush=True)
    profile=next(p for p in call("/profiles") if p["id"]=="retail")
    s=call("/sessions",{"profile_id":profile["id"]})["id"]
    other=call("/sessions",{"profile_id":profile["id"]})["id"]
    result=call(f"/sessions/{s}/metric",{"metric_id":"net_revenue","dimensions":["region"]})
    assert result["row_count"]==3 and result["knowledge"]["status"]=="certified"
    assert set(row[0] for row in result["rows"])=={"North","Central","South"}
    expected={row[0]:row[1] for row in result["rows"]}
    assert all(v>0 for v in expected.values())
    chart=call(f"/sessions/{s}/chart",{"result_id":result["id"],"kind":"bar","x":result["columns"][0],"y":result["columns"][1]})
    assert len(chart["values"])==3
    call(f"/sessions/{other}/results/{result['id']}",expected=404)
    call(f"/sessions/{s}/sql",{"sql":"DELETE FROM sales"},expected=400)
    print("PASS real MCP, certified metric, DuckDB query, chart, session isolation, SQL guard",flush=True)
    if a.index:
        assert health["providers"]["embedding"],"Configure embeddings to run indexing smoke"
        indexed=call("/reindex",{},timeout=200)
        assert indexed.get("available") or indexed.get("busy")
        print("PASS reindex request",flush=True)
    modes=("keyword_strict","hybrid_text","multimodal_hybrid","hybrid_authority","multimodal_ontorank")
    for mode in modes:
        ranked=call("/search",{"query":"net revenue","scope":{"domains":["retail"],"datasets":["sales"]},"mode":mode})
        assert "retail-revenue-v2" in [r["id"] for r in ranked["results"]]
        assert "retail-revenue-v1" not in [r["id"] for r in ranked["results"]]
        if a.index and mode!="keyword_strict":assert not ranked["vector_unavailable"],"Index or provider not ready"
        print(f"PASS retrieval {mode} -> {ranked['effective_mode']}",flush=True)
    if a.document:
        boundary=uuid.uuid4().hex
        data=(f"--{boundary}\r\nContent-Disposition: form-data; name=\"domain_id\"\r\n\r\nretail\r\n--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"demo-policy.pdf\"\r\nContent-Type: application/pdf\r\n\r\n".encode()+a.document.read_bytes()+f"\r\n--{boundary}--\r\n".encode())
        req=request.Request(base+"/documents",data=data,headers={"Content-Type":f"multipart/form-data; boundary={boundary}"})
        with opener.open(req,timeout=60) as r:doc=json.load(r)["id"]
        start=time.monotonic()
        while time.monotonic()-start<420:
            d=next(d for d in call("/documents") if d["id"]==doc)
            if d["status"]=="ready":break
            if d["status"]=="failed":raise RuntimeError(d["error"])
            time.sleep(3)
        else:raise RuntimeError("Document did not finish in 420s")
        elements=call(f"/documents/{doc}/evidence");assert elements
        sample=next((e for e in elements if e.get("table_markdown")),elements[0])
        with opener.open(base+f"/evidence/{sample['id']}/image/page",timeout=20) as r:assert r.read(8)==b"\x89PNG\r\n\x1a\n"
        if sample.get("crop_image_path"):
            with opener.open(base+f"/evidence/{sample['id']}/image/crop",timeout=20) as r:assert r.read(8)==b"\x89PNG\r\n\x1a\n"
        print(f"PASS real document extraction: {d['pages']} pages, {len(elements)} evidence elements",flush=True)
    if a.learn:
        assert health["providers"]["chat"],"Configure Gemini to run live learner"
        source=call(f"/sessions/{s}/sql",{"sql":"SELECT region, SUM(net_amount) AS recognized_net_sales FROM sales WHERE status = 'completed' GROUP BY region"})
        payload={"domain_id":"retail","result_id":source["id"]}
        learned=call(f"/sessions/{s}/learn",payload)
        for item in learned["items"]:
            assert item["status"]=="draft" or learned["duplicate"]
            assert item["learning_source"]["quote"] in item["learning_source"]["source_text"]
        assert call(f"/sessions/{s}/learn",payload)["duplicate"]
        print(f"PASS live learner, {len(learned['items'])} proposal(s), repeat source deduplicated",flush=True)
    if a.chat:
        assert health["providers"]["chat"],"Configure Gemini to run live agent"
        req=request.Request(base+f"/sessions/{s}/messages",data=json.dumps({"question":"Run the certified net revenue metric grouped by region. Return the actual figures and cite the current certified definition."}).encode(),headers={"Content-Type":"application/json"})
        final=None;kind=""
        with opener.open(req,timeout=210) as r:
            for raw in r:
                line=raw.decode().strip()
                if line.startswith("event: "):kind=line[7:]
                elif line.startswith("data: "):
                    v=json.loads(line[6:])
                    if kind=="error":raise RuntimeError(v["error"])
                    if kind=="final":final=v
        assert final and final.get("result_id"),"Agent did not attach an executed result"
        actual=call(f"/sessions/{s}/results/{final['result_id']}")
        assert {row[0]:row[1] for row in actual["rows"]}==expected
        called=[t.get("name") for t in final.get("trace",[]) if t.get("type")=="tool"]
        provenance=actual.get("metric_provenance") or {}
        assert provenance.get("metric_id")=="net_revenue",f"Expected actual certified metric execution; tools={called}; result_id={final['result_id']}"
        assert provenance["definition_at_execution"]["id"]=="retail-revenue-v2","Unexpected certified metric definition"
        ids=[i["id"] for i in final["knowledge"]]
        assert "retail-revenue-v2" in ids,f"Expected certified definition citation; cited={ids}; tools={called}"
        print("PASS live model, executed result correctness and expected citation ID (not semantic answer evaluation)",flush=True)
    print("Smoke complete. Demo sessions and optional document/drafts are retained.",flush=True)


if __name__=="__main__":main()

"""Exercise the semantic catalog against actual snapshot and document storage."""
import copy
import json
import subprocess
import sys
from pathlib import Path

import duckdb
import httpx
import pytest
from fastapi.testclient import TestClient
from google.genai import types

from vhin.ontology import Ontology
from vhin.documents import DocumentStore
from vhin.workspace import Workspace
from vhin.metrics import MetricInput, MetricQuery, compile_metric, compose_metrics
from vhin import warehouse, api_v2


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory):
    path = tmp_path_factory.mktemp("ontology-snapshot")
    subprocess.run([sys.executable, "scripts/seed_demo.py", str(path)], check=True)
    return path, json.loads((path / "manifest.json").read_text())


def test_catalog_metadata_and_snapshot_binding(snapshot):
    path, manifest = snapshot
    c = Ontology(manifest, [])
    assert not c.warnings
    assert len(c.tables) == 7 and len(c.metrics) == 6
    assert c.lookup(kind="concept")["total"] == 7
    domain=c.get("domain:commerce-finance")
    assert c.lookup(kind="domain")["total"] == 3
    assert any(r["to"]=="metric:net_revenue" and r["kind"]=="contains" for r in domain["relationships"])
    assert c.lookup("hoàn tiền", "concept")["results"][0]["id"] == "concept:refund-grain"
    assert c.lookup(kind="dataset", limit=3, offset=3)["results"] != c.lookup(kind="dataset", limit=3)["results"]
    sales = c.get("dataset:sales")
    assert sales["key"] == ["order_id"]
    assert any("refund_events" in r["to"] and r["kind"] == "declared_join" for r in sales["relationships"])
    assert any(r["kind"] == "computed_from" for r in sales["relationships"])
    q = MetricQuery(metric_id="net_revenue", dimensions=["region"])
    sql, params = compile_metric(c.metric(q.metric_id), q, list(c.tables))
    with duckdb.connect(str(path/"snapshot.duckdb"), read_only=True) as db:
        expected = db.execute("SELECT region, SUM(net_amount) FROM sales WHERE status='completed' GROUP BY region ORDER BY region").fetchall()
        assert db.execute(sql, params).fetchall() == expected
    custom = copy.deepcopy(manifest)
    custom.pop("demo_version", None)
    custom["snapshot_id"] = "unrelated"
    other = Ontology(custom, [])
    assert not other.metrics and other.get("dataset:sales")["grain"] is None
    assert not other.relationships
    with pytest.raises(ValueError, match="active snapshot"):
        other.metric("net_revenue")


def test_document_scope_and_explicit_link(snapshot):
    _, manifest = snapshot
    import yaml
    cfg = yaml.safe_load(Path("ontology/commerce.yaml").read_text())
    sha = cfg["document_links"][0]["sha256"]
    docs = [dict(id=i, filename=i+".pdf", sha256=h, pages=1, strategy="layout", status=s)
            for i,h,s in [("match",sha,"ready"),("other","a"*64,"ready"),("pending",sha,"queued")]]
    c = Ontology(manifest, docs, document_ids=["match", "pending"])
    assert c.lookup(kind="document")["total"] == 1
    assert any(r["kind"]=="context_for" for r in c.get("document:match")["relationships"])
    with pytest.raises(ValueError): c.get("document:other")
    c = Ontology(manifest, docs)
    assert not c.get("document:other")["relationships"]


def response(*calls):
    return types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(
        role="model", parts=[types.Part(function_call=types.FunctionCall(name=name,args=args)) for name,args in calls]))])


def test_compiled_metric_inputs_preserve_distinct_grain_and_reporting_window():
    metric = {"id":"completion_rate","base_table":"work_events","time_column":"reported_on",
              "allowed_dimensions":["team"],"default_filters":{"record_status":"active"},
              "sql_expression":"100.0 * COUNT(DISTINCT CASE WHEN finished THEN work_id END) / "
                               "NULLIF(COUNT(DISTINCT work_id), 0)"}
    request = MetricInput(name="monthly", metric_id=metric["id"], time_grain="month",
                          dimensions=["team"], filters={"team":"A"}, start="2025-01-01", end="2025-03-01")
    outer = """SELECT m.period_start, m.completion_rate, t.target
               FROM monthly m LEFT JOIN targets t ON m.team=t.team AND m.period_start=t.period_start
               ORDER BY m.period_start"""
    sql, params, inputs = compose_metrics(outer, [request], {metric["id"]:metric}, ["work_events","targets"])
    assert inputs[0]["query"]["time_grain"] == "month"
    assert params == ["A","active","2025-01-01","2025-03-01"]
    normalized, tables = warehouse.guard(sql, ["work_events","targets"])
    assert tables == ["targets","work_events"]
    with duckdb.connect() as conn:
        conn.execute("""CREATE TABLE work_events(work_id INTEGER, team VARCHAR, reported_on DATE,
                     record_status VARCHAR, finished BOOLEAN)""")
        conn.executemany("INSERT INTO work_events VALUES (?,?,?,?,?)", [
            (0,"A","2024-12-31","active",True),
            (1,"A","2025-01-01","active",True),
            (1,"A","2025-01-02","active",True),
            (2,"A","2025-01-02","active",False),
            (3,"A","2025-01-03","withdrawn",True),
            (1,"A","2025-02-01","active",False),
            (4,"A","2025-02-02","active",False),
            (5,"A","2025-02-28","active",True),
            (6,"A","2025-03-01","active",True),
            (7,"B","2025-02-05","active",True),
        ])
        conn.execute("CREATE TABLE targets AS SELECT 'A' team, DATE '2025-01-01' period_start, 75 target")
        rows = conn.execute(normalized, params).fetchall()
        assert [(str(period),target) for period,_,target in rows] == [("2025-01-01",75),("2025-02-01",None)]
        assert [row[1] for row in rows] == pytest.approx([50,100/3])
        # The same work ID spans months. Recompute the total at its own grain.
        total, bound = compile_metric(metric, request.model_copy(update={"time_grain":None,"dimensions":[]}),
                                      ["work_events"])
        assert conn.execute(total,bound).fetchone() == (50.0,)
    with pytest.raises(ValueError, match="fixed filter"):
        compile_metric(metric, request.model_copy(update={"filters":{"record_status":"withdrawn"}}), ["work_events"])
    with pytest.raises(ValueError, match="End must follow start"):
        compile_metric(metric, request.model_copy(update={"end":"2025-01-01"}), ["work_events"])
    with pytest.raises(ValueError, match="shadow"):
        compose_metrics(outer, [request.model_copy(update={"name":"targets"})], {metric["id"]:metric}, ["work_events","targets"])
    with pytest.raises(ValueError, match="Reference each"):
        compose_metrics("SELECT * FROM targets", [request], {metric["id"]:metric}, ["work_events","targets"])
    with pytest.raises(ValueError, match="Use literals"):
        compose_metrics("SELECT ? FROM monthly", [request], {metric["id"]:metric}, ["work_events","targets"])


def test_real_api_agent_dispatch_and_warehouse(snapshot, tmp_path, monkeypatch):
    path, manifest = snapshot
    monkeypatch.setenv("VHIN_SNAPSHOT_DIR", str(path))
    monkeypatch.setattr(api_v2, "store", DocumentStore(tmp_path/"documents.db"))
    # Two scoped text-evidence fixtures with genuine persisted page provenance.
    from vhin.ingest_v2 import page_anchors
    from PIL import Image
    root = tmp_path/"evidence"
    monkeypatch.setattr(api_v2,"evidence_root",root)
    for ident, digest in [("allowed","a"*64),("excluded","b"*64)]:
        rel=f"{ident}/pages/page_1.png"
        image=root/rel;image.parent.mkdir(parents=True)
        Image.new("RGB",(20,20),"white").save(image)
        api_v2.store.register(ident,ident+".pdf",digest,"application/pdf","layout")
        anchor=page_anchors({1:(rel,20,20)})[0]
        text=anchor|{"id":ident+"-text","element_type":"text","raw_text":"Return window is 30 days."}
        api_v2.store.complete(ident,{"pages":1,"evidence":[anchor,text]})
    monkeypatch.setattr(api_v2, "state", Workspace(tmp_path/"sessions.db"))
    monkeypatch.setattr(api_v2, "model_config", lambda: {"chat":True,"vision":False})
    async def wh(method, route, data=None, timeout=25):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=warehouse.app),base_url="http://warehouse") as client:
            r = await client.request(method, route, json=data)
            if r.is_error:
                from fastapi import HTTPException
                raise HTTPException(r.status_code,r.json()["detail"])
            return r.json()
    monkeypatch.setattr(api_v2, "warehouse", wh)
    original = api_v2.run_agent
    calls = []
    async def generate(**kwargs):
        # Simulated provider; actual tool dispatcher, SQL execution and SSE are not mocked.
        step = len(calls)
        prev = kwargs["contents"][-1].parts[0].function_response if step else None
        v = prev.response["result"] if prev else None
        calls.append(v)
        if step == 0:
            return response(("execute_sql", {"sql":"SELECT COUNT(*) FROM sales"}))
        if step == 1:
            assert "Inspect dataset assets" in v["error"]
            return response(("ontology_search", {"query":"revenue","kind":"metric"}))
        if step == 2:
            assert any(x["id"]=="metric:net_revenue" for x in v["results"])
            return response(("ontology_get_asset", {"asset_id":"dataset:sales"}))
        if step == 3:
            assert v["key"] == ["order_id"]
            return response(("execute_sql", {"sql":"SELECT COUNT(*) AS orders FROM sales"}))
        if step == 4:
            assert v["rows"] == [[24000]]
            return response(("finish_analysis", {"answer":"Wrong citation","result_id":v["id"],"ontology_ids":["concept:refund-grain"]}))
        if step == 5:
            assert "Inspect ontology asset" in v["error"]
            return response(("execute_metric", {"metric_id":"net_revenue","dimensions":["region"]}))
        if step == 6:
            assert v["metric"]["ontology_id"] == "metric:net_revenue" and v["snapshot_id"]==manifest["snapshot_id"]
            return response(("search_documents", {"query":"return window","document_id":"excluded"}))
        if step == 7:
            assert "outside" in v["error"]
            return response(("search_documents", {"query":"return window"}))
        if step == 8:
            assert [e["id"] for e in v["results"]] == ["allowed-text"]
            return response(("inspect_document_evidence",{"evidence_id":"allowed-text","representation":"text"}))
        if step == 9:
            assert v["content"] == "Return window is 30 days."
            return response(("finish_analysis", {"answer":"Revenue by region; return window is 30 days.","result_id":calls[6]["id"],"evidence_ids":["allowed-text"],"ontology_ids":["metric:net_revenue","dataset:sales"],"chart_kind":"bar","x":"region","y":"net_revenue"}))
        raise AssertionError("Unexpected extra call")
    async def runner(*args, **kwargs):
        return await original(*args, **kwargs, generate=generate)
    monkeypatch.setattr(api_v2,"run_agent",runner)
    with TestClient(api_v2.app) as client:
        assert client.get("/api/ontology").json()["counts"] == {"domain":3,"dataset":7,"metric":6,"concept":7,"document":2,"knowledge":0,"page":0,"snippet":0}
        assert len(client.get("/api/metrics").json()) == 6
        body={"title":"Returns policy context","description":"Check the policy for the return window.",
              "aliases":["returns"],"asset_ids":["concept:refund-grain"],"evidence_ids":["allowed-text"]}
        assert client.post("/api/ontology/knowledge",json=body|{"evidence_ids":["made-up"]}).status_code == 400
        assert client.post("/api/ontology/knowledge",json=body|{"asset_ids":["metric:made-up"]}).status_code == 400
        assert client.post("/api/ontology/knowledge",json={"title":"x","description":"x"}).status_code == 422
        note=client.post("/api/ontology/knowledge",json=body).json()
        ident="knowledge:"+note["id"]
        assert note["bound_snapshot"]==manifest["snapshot_id"]
        assert Workspace(tmp_path/"sessions.db").knowledge()[0]==note
        assert client.put("/api/ontology/knowledge/"+note["id"],json=body|{"revision":99}).status_code==400
        note=client.put("/api/ontology/knowledge/"+note["id"],json=body|{"revision":note["revision"],"title":"Return-window context"}).json()
        assert note["revision"]==2
        detail=client.get("/api/ontology/assets/"+ident).json()
        assert detail["evidence_links"][0]["sha256"]=="a"*64
        assert detail["title"]=="Return-window context"
        assert client.get("/api/ontology?kind=knowledge&query=returns").json()["results"][0]["id"]==ident
        excluded=Ontology(manifest,api_v2.store.list_documents(),document_ids=["excluded"])
        excluded.attach_knowledge([note],api_v2.store.evidence)
        assert ident not in excluded.nodes
        changed=Ontology(manifest|{"snapshot_id":"changed"},api_v2.store.list_documents())
        changed.attach_knowledge([note],api_v2.store.evidence)
        assert ident not in changed.nodes
        # Exercise exact linked source access, not a second search or a ranking change.
        linked_calls=[]
        async def linked_generate(**kwargs):
            step=len(linked_calls)
            prev=kwargs["contents"][-1].parts[0].function_response if step else None
            v=prev.response["result"] if prev else None
            linked_calls.append(v)
            if step==0:
                return response(("ontology_read_evidence",{"asset_id":ident,"evidence_id":"allowed-text"}))
            if step==1:
                assert "Inspect a knowledge asset" in v["error"]
                return response(("ontology_get_asset",{"asset_id":ident}))
            if step==2:
                assert v["evidence_links"][0]["id"]=="allowed-text"
                return response(("ontology_read_evidence",{"asset_id":ident,"evidence_id":"excluded-text"}))
            if step==3:
                assert "Inspect a knowledge asset" in v["error"]
                return response(("ontology_read_evidence",{"asset_id":ident,"evidence_id":"allowed-text"}))
            if step==4:
                assert v["raw_text"]=="Return window is 30 days."
                return response(("inspect_document_evidence",{"evidence_id":"allowed-text","representation":"text"}))
            assert v["content"]=="Return window is 30 days."
            return response(("finish_analysis",{"answer":"The policy states 30 days.","evidence_ids":["allowed-text"],"ontology_ids":[ident]}))
        async def linked_runner(*args,**kwargs):
            return await original(*args,**kwargs,generate=linked_generate)
        monkeypatch.setattr(api_v2,"run_agent",linked_runner)
        linked_session=client.post("/api/sessions",json={"document_ids":["allowed"]}).json()["id"]
        linked_response=client.post(f"/api/sessions/{linked_session}/messages",json={"question":"Return policy"})
        linked_final=[json.loads(x.split("\ndata: ",1)[1]) for x in linked_response.text.split("\n\n") if x.startswith("event: final\n")]
        assert linked_final,linked_response.text
        assert linked_final[0]["evidence_ids"]==["allowed-text"]
        assert linked_final[0]["retrieved_ids"]==[]
        assert linked_final[0]["ontology_citations"][0]["id"]==ident
        assert client.delete("/api/ontology/knowledge/"+note["id"]+"?revision=1").status_code==400
        assert client.delete("/api/ontology/knowledge/"+note["id"]+"?revision=2").json()["deleted"]
        assert not client.get("/api/ontology/knowledge").json()
        monkeypatch.setattr(api_v2,"run_agent",runner)
        s = client.post("/api/sessions",json={"document_ids":["allowed"]}).json()["id"]
        r = client.post(f"/api/sessions/{s}/messages",json={"question":"Revenue by region"})
        assert r.status_code == 200
        finals = [json.loads(x.split("\ndata: ",1)[1]) for x in r.text.split("\n\n") if x.startswith("event: final\n")]
        assert finals, r.text
        final = finals[0]
        assert final["grounding_status"] == "executed_result"
        assert len(final["ontology_citations"]) == 2
        assert final["chart"]
        assert final["evidence_ids"] == ["allowed-text"]
        assert len(calls) == 10
        # Paginate a real SQL result through the same tool dispatcher.
        stored=client.post(f"/api/sessions/{s}/sql",json={"sql":"SELECT order_id FROM sales ORDER BY order_id LIMIT 35"}).json()
        seen=[]
        async def pages(**kwargs):
            if not seen:
                seen.append(None)
                return response(("inspect_result",{"result_id":stored["id"]}))
            v=kwargs["contents"][-1].parts[0].function_response.response["result"]
            seen.append(v)
            if len(seen)==2:
                assert v["rows"]==stored["rows"][:15] and v["next_offset"]==15
                return response(("inspect_result",{"result_id":stored["id"],"offset":15}))
            if len(seen)==3:
                assert v["rows"]==stored["rows"][15:30] and v["next_offset"]==30
                return response(("inspect_result",{"result_id":stored["id"],"offset":30}))
            assert v["rows"]==stored["rows"][30:] and v["next_offset"] is None
            return response(("finish_analysis",{"answer":"Read all 35 stored rows","result_id":stored["id"]}))
        async def paged_runner(*args,**kwargs):
            return await original(*args,**kwargs,generate=pages)
        monkeypatch.setattr(api_v2,"run_agent",paged_runner)
        page_response=client.post(f"/api/sessions/{s}/messages",json={"question":"Inspect saved rows"})
        assert "event: final" in page_response.text and len(seen)==4, page_response.text

        metric_id = "metric:order_count"
        metric_sql = {"sql":"SELECT period_start, order_count FROM monthly ORDER BY period_start",
                      "metric_inputs":[{"name":"monthly","metric_id":"order_count","time_grain":"month",
                                        "start":"2025-01-01","end":"2025-03-01"}]}
        composition_steps = iter([
            response(("execute_sql",metric_sql)),
            response(("ontology_get_asset",{"asset_id":metric_id}),
                     ("ontology_get_asset",{"asset_id":"dataset:sales"})),
            response(("execute_sql",metric_sql)),
        ])
        seen_metric = []
        async def compose_generate(**kwargs):
            step = len(seen_metric)
            seen_metric.append(step)
            parts = next((c.parts for c in reversed(kwargs["contents"])
                          if c.parts and c.parts[0].function_response), [])
            if step == 1:
                assert "Inspect metric definitions" in parts[0].function_response.response["result"]["error"]
            if step < 3:
                return next(composition_steps)
            if step == 3:
                saved = parts[0].function_response.response["result"]
                assert saved["metric"] is None
                assert saved["analysis_kind"] == "custom_sql"
                assert saved["metric_inputs"][0]["ontology_id"] == metric_id
                assert len(saved["rows"]) == 2
                return response(("finish_analysis",{"answer":"Draft","evidence_ids":[saved["id"]]}))
            assert "Use result_id" in parts[0].function_response.response["result"]["error"]
            # An actual provider failure after successful SQL leaves its receipt.
            from google.genai.errors import APIError
            raise APIError(429,{"error":{"message":"must not appear in trace"}})
        async def composed_runner(*args,**kwargs):
            return await original(*args,**kwargs,generate=compose_generate,max_steps=3)
        monkeypatch.setattr(api_v2,"run_agent",composed_runner)
        composed = client.post("/api/sessions",json={}).json()["id"]
        response_body = client.post(f"/api/sessions/{composed}/messages",json={"question":"Monthly completed orders"})
        assert "event: error" in response_body.text
        partial = client.get(f"/api/sessions/{composed}").json()["turns"][0]
        assert partial["status"] == "partial" and partial["error_kind"] == "rate_limit"
        assert partial["provider_status"] == 429
        assert "answer" not in partial and "must not appear" not in response_body.text
        [partial_id] = partial["partial_result_ids"]
        persisted = client.get(f"/api/sessions/{composed}/results/{partial_id}").json()
        assert persisted["metric_inputs"][0]["query"]["end"] == "2025-03-01"

        other=client.post("/api/sessions",json={}).json()["id"]
        assert client.get(f"/api/sessions/{other}/results/{final['result_id']}").status_code == 404
    with TestClient(warehouse.app) as client:
        r = client.post("/execute",json={"sql":"SELECT COUNT(*) FROM sales","allowed":["sales"],"expected_snapshot_id":"wrong"})
        assert r.status_code == 409

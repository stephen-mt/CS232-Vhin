"""Regression: certified execution provenance must survive model citation omission."""
import json
import httpx
import pytest
from vhin import api_v2
from vhin.workspace import Workspace


@pytest.mark.asyncio
async def test_metric_provenance_persisted_and_attached_to_selected_result(tmp_path,monkeypatch):
    workspace=Workspace(tmp_path/"sessions.db")
    session=workspace.new_session("retail")["id"]
    monkeypatch.setattr(api_v2,"state",workspace)
    monkeypatch.setattr(api_v2,"model_config",lambda:{"chat":True})
    page={"id":"retail-revenue-v2","title":"Certified revenue","status":"certified","body":'Net revenue is sum of net_amount for completed sales only. Refunded and cancelled orders are excluded. Amounts are VND. Filter by order_date, group by region, channel or category. Certified metric: net_revenue.',"version":2}
    async def ontology(name,args):
        assert name=="ontology_get_asset_info" and args["asset_name_or_id"]==page["id"]
        return page
    async def warehouse(method,base,path,data,timeout=25):
        assert path=="/execute" and data["allowed"]==["sales"]
        return {"columns":["region","net_revenue"],"rows":[["North",123]],"row_count":1,
                "truncated":False,"sanity_warnings":[],"snapshot_id":"snapshot","sql":data["sql"]}
    monkeypatch.setattr(api_v2,"mcp_call",ontology)
    monkeypatch.setattr(api_v2,"request",warehouse)
    recorded={}
    async def fake_agent(profile,history,question,dispatch,emit,artifacts=None):
        if question=="Inspect saved metric":
            tool=await dispatch("inspect_result",{"result_id":recorded["metric"]})
        elif question=="Raw SQL":
            tool=await dispatch("execute_sql",{"sql":"SELECT 123"})
            assert "metric_provenance" not in tool
            return await dispatch("finish_analysis",{"answer":"Raw result","result_id":tool["id"]})
        else:
            tool=await dispatch("execute_metric",{"metric_id":"net_revenue","dimensions":["region"]})
            recorded["metric"]=tool["id"]
        assert tool["metric_provenance"]["definition_at_execution"]["id"]==page["id"]
        assert tool["metric_provenance"]["metric_id"]=="net_revenue"
        # Arbitrary citations remain prohibited; the intrinsic execution source
        # is attached by the backend even if Gemini leaves knowledge_ids empty.
        with pytest.raises(ValueError,match="Citation ID not retrieved"):
            await dispatch("finish_analysis",{"answer":"Forged","result_id":tool["id"],"knowledge_ids":["invented"]})
        return await dispatch("finish_analysis",{"answer":"Result","result_id":tool["id"],"knowledge_ids":[]})
    monkeypatch.setattr(api_v2,"run_agent",fake_agent)

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api_v2.app),base_url="http://test") as client:
        async def turn(question):
            response=await client.post(f"/api/sessions/{session}/messages",json={"question":question})
            assert response.status_code==200,response.text
            frames=response.text.split("\n\n")
            errors=[f for f in frames if f.startswith("event: error")]
            assert not errors,errors
            return next(json.loads(f.split("data: ",1)[1]) for f in frames if f.startswith("event: final"))
        initial=await turn("Metric")
        assert [i["id"] for i in initial["knowledge"]]==[page["id"]]
        saved=(await client.get(f"/api/sessions/{session}/results/{recorded['metric']}")).json()
        assert saved["metric_provenance"]["definition_at_execution"]["version"]==2
        inspected=await turn("Inspect saved metric")
        assert inspected["result_id"]==recorded["metric"]
        assert [i["id"] for i in inspected["knowledge"]]==[page["id"]]
        raw=await turn("Raw SQL")
        assert raw["knowledge"]==[]


@pytest.mark.asyncio
async def test_conflicting_definition_blocks_execution(monkeypatch):
    async def ontology(*args):
        return {"id":"retail-revenue-v2","body":"conflicting","status":"certified","conflicts":[{"item_ids":["a","b"]}]}
    async def no_sql(*args,**kwargs):
        pytest.fail("A conflicting definition must not execute")
    monkeypatch.setattr(api_v2,"mcp_call",ontology)
    monkeypatch.setattr(api_v2,"run_sql",no_sql)
    with pytest.raises(ValueError,match="conflicting certified"):
        await api_v2.run_metric("s",{"domains":["retail"],"datasets":["sales"]},api_v2.MetricQuery(metric_id="net_revenue"))


def test_asset_discovery_only_advertises_executable_metric_contract(tmp_path, monkeypatch):
    from vhin import ontology_service as svc
    from vhin.context import ContextStore, KnowledgeDraft, Scope
    store=ContextStore(tmp_path/"ontology.db")
    monkeypatch.setattr(svc,"store",store)
    monkeypatch.setattr(svc,"manifest",lambda:{"tables":{"sales":{"name":"sales"}},"snapshot_id":"snapshot","last_updated_at":"now"})
    svc.seed()
    scope=Scope(domains=["retail"],datasets=["sales"])
    def advertised():
        return {m["id"] for m in svc.ontology_get_asset_info("sales",scope)["metrics"]}
    assert "net_revenue" in advertised()
    original=svc.definitions
    def mismatched():
        result=original()
        result["net_revenue"]["definition_sha256"]="0"*64
        return result
    monkeypatch.setattr(svc,"definitions",mismatched)
    assert "net_revenue" not in advertised()
    assert "gross_margin" in advertised()
    monkeypatch.setattr(svc,"definitions",original)
    draft=store.create(KnowledgeDraft(domain_id="retail",concept_key="net-revenue",title="Conflicting policy",body="Include refunds.",assets=["sales"]))
    store.review(draft["id"],"certify")
    assert "net_revenue" not in advertised()

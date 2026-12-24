"""Exercise the shipped data rather than mock a SaaS catalog."""
import duckdb
import json
from pathlib import Path
import subprocess
import sys
import pytest
from vhin.context import ContextStore, Scope
from vhin.demo import install, install_profiles
from vhin.metrics import MetricQuery, compile_metric, definitions
from vhin.workspace import Workspace


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory):
    path=tmp_path_factory.mktemp("commerce")
    script=Path(__file__).resolve().parents[2]/"scripts/seed_demo.py"
    subprocess.run([sys.executable,str(script),str(path)],check=True)
    return path,json.loads((path/"manifest.json").read_text())


def test_snapshot_grain_and_locked_metrics(snapshot):
    path,manifest=snapshot
    assert manifest["tables"]["sales"]["row_count"]==24000
    with duckdb.connect(str(path/"snapshot.duckdb"),read_only=True) as c:
        assert c.execute("SELECT count(*) FROM sales JOIN customers USING(customer_id) JOIN products USING(product_id)").fetchone()[0]==24000
        assert c.execute("SELECT count(*) FROM refund_events").fetchone()[0]>c.execute("SELECT count(DISTINCT order_id) FROM refund_events").fetchone()[0]
        expected=c.execute("SELECT 100.0*COUNT_IF(delivered_date<=promised_date)/COUNT(*) FROM fulfillment WHERE delivery_status='delivered'").fetchone()[0]
        m=definitions()["on_time_delivery"]
        sql,params=compile_metric(m,MetricQuery(metric_id=m["id"]),["fulfillment"])
        assert c.execute(sql,params).fetchone()[0]==pytest.approx(expected)
        assert 0<expected<100


def test_fixture_install_authority_scope_and_conflict(snapshot,tmp_path,monkeypatch):
    from vhin import ontology_service as svc
    _,manifest=snapshot
    store=ContextStore(tmp_path/"ontology.db")
    monkeypatch.setattr(svc,"store",store)
    svc.seed()
    assert install(store,manifest)
    assert not install(store,manifest)
    ws=Workspace(tmp_path/"sessions.db")
    install_profiles(ws,manifest,store.domains())
    profile=ws.profile("commerce")
    scope=Scope(domains=profile["domains"],datasets=profile["datasets"])
    raw=store.search("parcel success ratio",scope,"hybrid_text")
    governed=store.search("parcel success ratio",scope,"multimodal_ontorank")
    assert raw["results"][0]["id"]=="commerce-observed-otd"
    ids=[v["id"] for v in governed["results"]]
    assert ids[0]=="commerce-ontime" and ids.index("commerce-ontime") < ids.index("commerce-observed-otd")
    assert governed["resolutions"]
    assert store.get("commerce-claims-a",scope)["conflicts"]
    assert all(v["id"]!="commerce-rebate" for v in store.search("supplier rebate",scope)["results"])
    with pytest.raises(KeyError):store.get("commerce-rebate",scope,False,False)
    p=ws.profile("finance-demo")
    assert store.get("commerce-rebate",Scope(domains=p["domains"],datasets=p["datasets"]),False,False)["status"]=="certified"

"""Exercise the shipped data rather than mock a SaaS catalog."""
import duckdb
import json
from pathlib import Path
import subprocess
import sys
import pytest
from vhin.metrics import MetricQuery, compile_metric, definitions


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


def test_metric_cannot_read_another_table(snapshot):
    _,manifest=snapshot
    m=dict(definitions()["net_revenue"])
    m["sql_expression"]="SUM(net_amount) + (SELECT COUNT(*) FROM customers)"
    with pytest.raises(ValueError,match="outside agent scope"):
        compile_metric(m,MetricQuery(metric_id=m["id"]),list(manifest["tables"]))

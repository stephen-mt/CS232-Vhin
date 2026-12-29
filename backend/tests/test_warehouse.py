import pytest
import duckdb
from vhin.warehouse import guard,execute
from vhin.metrics import compile_metric, definitions,MetricQuery

@pytest.fixture
def snapshot(tmp_path):
    path=tmp_path/"snapshot.duckdb";c=duckdb.connect(str(path))
    c.execute("CREATE TABLE sales AS SELECT i AS order_id, 'completed' AS status, 'South' AS region, i*10 AS net_amount, DATE '2025-01-01' AS order_date FROM range(1,701) s(i)")
    c.close();return path
@pytest.mark.parametrize("sql",["COPY sales TO '/tmp/x'","ATTACH '/tmp/x' AS x","SELECT * FROM read_csv('/etc/passwd')","SELECT * FROM duckdb_secrets()","SELECT getenv('HOME') FROM sales","SELECT * FROM sales; SELECT * FROM sales","SELECT * FROM secret","SELECT * FROM sales JOIN range(1,10000000) r ON TRUE","WITH x AS (SELECT * FROM secret) SELECT * FROM x","SELECT * FROM main.sales JOIN other.sales ON TRUE","SELECT repeat('a',10000000) FROM sales"])
def test_reject(sql):
    with pytest.raises(ValueError): guard(sql,["sales"])
def test_real_query(snapshot):
    assert execute(snapshot,"SELECT order_id FROM sales ORDER BY order_id",["sales"])["truncated"]
    result=execute(snapshot,"WITH x AS (SELECT * FROM sales) SELECT SUM(net_amount) FROM x",["sales"])
    assert result["rows"]==[[2453500]]
    assert execute(snapshot,"SELECT * FROM sales",["sales"],timeout=.00001)["error_type"]=="timeout"
def test_metric(snapshot):
    sql,params=compile_metric(definitions()["net_revenue"],MetricQuery(metric_id="net_revenue",dimensions=["region"],start="2025-01-01",end="2026-01-01"),["sales"])
    assert execute(snapshot,sql,["sales"],params)["rows"]==[["South",2453500]]
    with pytest.raises(ValueError): compile_metric(definitions()["net_revenue"],MetricQuery(metric_id="net_revenue",dimensions=["status"]),["sales"])



def test_large_integers_survive_javascript_json_roundtrip():
    from vhin.warehouse import scalar
    assert scalar(2**53-1)==2**53-1
    assert scalar(2**53+1)==str(2**53+1)
    assert scalar(-(2**53+1))==str(-(2**53+1))

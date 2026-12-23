import pytest
from vhin.charts import chart,ChartRequest
DATA={"id":"sample","columns":["channel","orders"],"rows":[["Online",4],["Store",6]],"truncated":False}
def test_data_bound_chart_types():
    for kind in ("line","bar","pie","donut"):
        result=chart(DATA,ChartRequest(result_id="sample",kind=kind,x="channel",y="orders"))
        assert result["values"]==[{"label":"Online","value":4},{"label":"Store","value":6}]
def test_invalid_fields_and_types():
    for kind,x,y in [("bar","unknown","orders"),("scatter","channel","orders"),("bar","orders","channel"),("kpi",None,"orders")]:
        with pytest.raises(ValueError):chart(DATA,ChartRequest(result_id="sample",kind=kind,x=x,y=y))

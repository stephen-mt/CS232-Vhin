"""Validate visual encodings against saved executed data, not generated values."""
from __future__ import annotations
import math
from typing import Literal
from pydantic import BaseModel
from .store import new_id, read, write

class ChartRequest(BaseModel):
    result_id:str
    kind:Literal["bar","line","pie","donut","scatter","kpi","table"]
    x:str|None=None
    y:str|None=None

def chart(data:dict,request:ChartRequest):
    cols=data["columns"];rows=data["rows"]
    if request.kind=="table":return {"kind":"table","result_id":data["id"],"columns":cols,"rows":rows}
    if not rows or len(set(cols))!=len(cols):raise ValueError("Chart requires nonempty results with unique column names")
    def index(name):
        if name not in cols:raise ValueError("Field does not exist in the executed result")
        return cols.index(name)
    yi=index(request.y)
    def numeric(v):return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)
    if any(not numeric(row[yi]) for row in rows):raise ValueError("Y must contain only finite numeric values")
    if request.kind=="kpi":
        if len(rows)!=1:raise ValueError("KPI requires exactly one row")
        values=[{"label":request.y,"value":rows[0][yi]}]
    else:
        xi=index(request.x)
        if xi==yi:raise ValueError("Choose different X and Y fields")
        if request.kind=="scatter" and any(not numeric(row[xi]) for row in rows):raise ValueError("Scatter X must be numeric")
        if request.kind in {"pie","donut"}:
            if data["truncated"]:raise ValueError("Pie/donut requires a complete result; aggregate the full dataset in SQL first")
            if any(row[yi]<0 for row in rows) or sum(row[yi] for row in rows)<=0:raise ValueError("Pie values must be nonnegative with positive sum")
        if any(not isinstance(row[xi],(str,int,float,bool)) or isinstance(row[xi],float) and not math.isfinite(row[xi]) for row in rows):raise ValueError("X must contain scalar non-null values")
        if request.kind in {"pie","donut"} and len({str(row[xi]) for row in rows})!=len(rows):raise ValueError("Pie/donut requires one row per category; use SQL GROUP BY")
        values=[{"label":row[xi],"value":row[yi]} for row in rows]
    return {"kind":request.kind,"result_id":data["id"],"x":request.x,"y":request.y,"values":values,"truncated":data["truncated"]}


def create_artifact(cfg, profile_id: str, request: ChartRequest):
    """Persist a validated visualization of an actual result in the caller's scope."""
    data = read(cfg.state/"results", request.result_id)
    if data["profile_id"] != profile_id:
        raise ValueError("Result does not belong to this agent profile")
    artifact = {"id": new_id(), "profile_id": profile_id, **chart(data, request)}
    write(cfg.state/"charts"/(artifact["id"]+".json"), artifact)
    return artifact

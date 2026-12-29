"""Optional fixed, declarative demo metrics."""
import os
from datetime import date
from pathlib import Path
import yaml
from pydantic import BaseModel, Field, ConfigDict
from .warehouse import guard, IDENT

def definitions():
    result={}
    root=Path(os.getenv("VHIN_METRICS_DIR","metrics"))
    for path in sorted(root.glob("*.yaml")):
        for m in yaml.safe_load(path.read_text()) or []:
            if m["id"] in result: raise ValueError("Duplicate metric")
            result[m["id"]]=m
    return result

class MetricQuery(BaseModel):
    model_config=ConfigDict(extra="forbid")
    metric_id:str
    dimensions:list[str]=Field(default_factory=list,max_length=5)
    filters:dict[str,str|int|float|bool]=Field(default_factory=dict,max_length=10)
    start:str|None=None
    end:str|None=None

def compile_metric(m,q:MetricQuery,allowed:list[str]):
    if m["base_table"] not in allowed: raise ValueError("Metric outside scope")
    dims=q.dimensions
    if len(set(dims))!=len(dims) or not set(dims+list(q.filters)).issubset(m["allowed_dimensions"]): raise ValueError("Invalid metric dimension/filter")
    def ident(s):
        if not IDENT.fullmatch(s): raise ValueError("Invalid metric identifier")
        return '"'+s+'"'
    locked=m.get("default_filters",{})
    if any(key in locked and locked[key]!=value for key,value in q.filters.items()):
        raise ValueError("Cannot override the metric's fixed filter")
    filters=q.filters|locked
    predicates=[ident(k)+" = ?" for k in filters]
    params=list(filters.values())
    if q.start and q.end and date.fromisoformat(q.start)>=date.fromisoformat(q.end): raise ValueError("End must follow start")
    for op,val in [(">=",q.start),("<",q.end)]:
        if val:
            predicates.append(ident(m["time_column"])+f" {op} CAST(? AS DATE)")
            params.append(date.fromisoformat(val).isoformat())
    selections=[ident(x) for x in dims]+[m["sql_expression"]+" AS "+ident(m["id"])]
    sql="SELECT "+", ".join(selections)+" FROM "+ident(m["base_table"])
    if predicates: sql+=" WHERE "+" AND ".join(predicates)
    if dims: sql+=" GROUP BY "+", ".join(map(ident,dims))+" ORDER BY "+", ".join(map(ident,dims))
    # A named metric must not read a different dataset through a nested expression.
    guard(sql,[m["base_table"]])
    return sql,params

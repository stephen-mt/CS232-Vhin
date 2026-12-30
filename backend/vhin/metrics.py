"""Optional fixed, declarative demo metrics."""
import os
from datetime import date
from pathlib import Path
from typing import Literal
import sqlglot
from sqlglot import exp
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

TimeGrain = Literal["day", "week", "month", "quarter", "year"]
TIME_GRAINS = ("day", "week", "month", "quarter", "year")


class MetricQuery(BaseModel):
    model_config=ConfigDict(extra="forbid")
    metric_id:str
    dimensions:list[str]=Field(default_factory=list,max_length=5)
    filters:dict[str,str|int|float|bool]=Field(default_factory=dict,max_length=10)
    start:str|None=None
    end:str|None=None
    time_grain:TimeGrain|None=None


class MetricInput(MetricQuery):
    name: str = Field(pattern=r"^[a-z_][a-z0-9_]{0,62}$")

def compile_metric(m,q:MetricQuery,allowed:list[str]):
    if m["base_table"] not in allowed: raise ValueError("Metric outside scope")
    dims=q.dimensions
    if len(set(dims)) != len(dims):
        raise ValueError("Use each metric dimension only once")
    allowed_dimensions = set(m["allowed_dimensions"])
    locked=m.get("default_filters",{})
    if any(key in locked and locked[key]!=value for key,value in q.filters.items()):
        raise ValueError("Cannot override the metric's fixed filter")
    unknown = (set(dims) - allowed_dimensions) | (q.filters.keys() - allowed_dimensions - locked.keys())
    if unknown:
        choices = ", ".join(sorted(allowed_dimensions)) or "none"
        raise ValueError(f"Unsupported metric dimensions/filters: {', '.join(sorted(unknown))}. "
                         f"Allowed: {choices}. For calendar grouping, set time_grain instead.")
    def ident(s):
        if not IDENT.fullmatch(s): raise ValueError("Invalid metric identifier")
        return '"'+s+'"'
    filters=q.filters|locked
    predicates=[ident(k)+" = ?" for k in filters]
    params=list(filters.values())
    if q.start and q.end and date.fromisoformat(q.start)>=date.fromisoformat(q.end): raise ValueError("End must follow start")
    for op,val in [(">=",q.start),("<",q.end)]:
        if val:
            predicates.append(ident(m["time_column"])+f" {op} CAST(? AS DATE)")
            params.append(date.fromisoformat(val).isoformat())
    grouping = [ident(x) for x in dims]
    selections = grouping.copy()
    if q.time_grain:
        if "period_start" in dims or m["id"] == "period_start":
            raise ValueError("Time grouping requires period_start to be a free output name")
        period = f"CAST(DATE_TRUNC('{q.time_grain}', {ident(m['time_column'])}) AS DATE)"
        grouping.insert(0, period)
        selections.insert(0, period + ' AS "period_start"')
    selections.append(m["sql_expression"]+" AS "+ident(m["id"]))
    sql="SELECT "+", ".join(selections)+" FROM "+ident(m["base_table"])
    if predicates: sql+=" WHERE "+" AND ".join(predicates)
    if grouping:
        keys = ", ".join(grouping)
        sql += " GROUP BY " + keys + " ORDER BY " + keys
    # A named metric must not read a different dataset through a nested expression.
    guard(sql,[m["base_table"]])
    return sql,params


def compose_metrics(sql, inputs, metrics, allowed):
    """Expose compiled aggregates as CTEs for a user-supplied outer SELECT."""
    names = [q.name for q in inputs]
    if len(names) != len(set(names)) or set(names) & {name.lower() for name in allowed}:
        raise ValueError("Metric input names must be distinct and must not shadow datasets")
    outer, used = guard(sql, [*allowed, *names])
    if not set(names).issubset(used):
        raise ValueError("Reference each metric input by name in the outer SQL")
    if sqlglot.parse_one(outer, read="duckdb").find(exp.Placeholder, exp.Parameter):
        raise ValueError("Use literals in outer SQL; parameters belong to the metric inputs")
    ctes, params, provenance = [], [], []
    for q in inputs:
        metric = metrics.get(q.metric_id)
        if metric is None:
            raise ValueError(f"Unknown metric: {q.metric_id}")
        compiled, bound = compile_metric(metric, q, allowed)
        ctes.append(f'"{q.name}" AS ({compiled})')
        params.extend(bound)
        provenance.append({"name":q.name,"definition":metric,
                           "query":q.model_dump(exclude={"name"}),"ontology_id":"metric:"+q.metric_id})
    return "WITH " + ", ".join(ctes) + " SELECT * FROM (" + outer + ") AS vhin_analysis", params, provenance

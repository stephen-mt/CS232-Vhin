"""Tiny, deterministic conflict-ranking fixture; not a live agent benchmark.

Run PYTHONPATH=backend python evaluation/ontology_rank.py.
Gold preferences are manually specified before search and test only the
explicit modeled-precedence contract, not semantic accuracy in the wild.
"""
import json
from vhin.ontology import Ontology
from vhin.context_rank import rank_context

CASES=[
    ("revenue","Net revenue","Revenue excludes cancelled orders.","Revenue includes cancelled orders.","revenue cancelled orders"),
    ("delivery","On time delivery","Measure delivered shipments only.","Include all shipments when calculating on time delivery.","on time delivery shipments"),
    ("customer","Active customers","Count distinct completed-order customers.","Active customers are all registered customer accounts.","active customers accounts"),
    ("refund","Refund dates","Use payment reversal date.","Refund dates use the original order date.","refund dates order date"),
]

def evaluate():
    catalog=Ontology({"snapshot_id":"fixture","tables":{}},[],metrics={})
    for key,title,approved,observation,query in CASES:
        catalog._put("page:"+key,"page",title,approved,{"source":"fixture modeled","state":"certified","concept_key":key,"domain_id":"domain:finance"})
        catalog._put("snippet:"+key,"snippet",title+" "+query,observation,{"source":"fixture learned","source_kind":"sql","state":"active","concept_key":key,"domain_id":"domain:finance"})
    rows=[]
    for key,title,approved,observation,query in CASES:
        row={"query":query,"expected":"page:"+key}
        for method in ("bm25","authority"):
            r=rank_context(catalog,query,method=method)
            ids=[hit["id"] for hit in r["results"]]
            row[method]={"top":ids[0] if ids else None,"preferred_before_observation":ids.index("page:"+key)<ids.index("snippet:"+key)}
        rows.append(row)
    return {"scope":"four synthetic modeled-vs-learned pairs; no model inference","cases":rows,
            "pairwise_precedence":{m:sum(r[m]["preferred_before_observation"] for r in rows)/len(rows) for m in ("bm25","authority")}}

if __name__=="__main__":
    print(json.dumps(evaluate(),indent=2))

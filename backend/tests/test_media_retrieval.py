from vhin.context import ContextStore, Scope
from vhin.media_retrieval import diversify_physical_pages


def fixture(store,monkeypatch,doc_id,domain,entries):
    from vhin import ontology_service as svc
    monkeypatch.setattr(svc,"store",store)
    svc.register(svc.Document(id=doc_id,filename=doc_id+".pdf",sha256=doc_id+"-hash",mime="application/pdf",domain_id=domain))
    job=svc.claim()
    evidence=[]
    for i,(page,body) in enumerate(entries):
        evidence.append({"id":f"{doc_id}-{i}","page_num":page,"element_type":"text","bbox":[0.1,0.1,0.9,0.9],
                         "page_width":100,"page_height":100,"page_image_path":f"{doc_id}/page_{page}.png",
                         "raw_text":body})
    svc.complete(job["job_id"],{"pages":max(p for p,_ in entries),"evidence":evidence})


def test_scoped_page_context_and_legacy(tmp_path,monkeypatch):
    store=ContextStore(tmp_path/"ctx.db")
    store.domain("public","Public","")
    store.domain("private","Private","")
    fixture(store,monkeypatch,"public-doc","public",[(1,"orchid"),(1,"carbon footprint"),(2,"orchid orchid orchid"),(3,"carbon")])
    scope=Scope(domains=["public"])
    new=store.search("orchid carbon footprint",scope,"multimodal_hybrid",4)
    legacy=store.search("orchid carbon footprint",scope,"multimodal_hybrid",4,page_aware=False)
    assert new["page_context_applied"]
    assert not legacy["page_context_applied"]
    assert any(r["score_breakdown"].get("page_rank") for r in new["results"])
    assert {r["evidence"][0]["page_num"] for r in new["results"]}=={1,2,3}
    fixture(store,monkeypatch,"private-doc","private",[(1,"orchid carbon footprint "*100),(2,"forest")])
    after=store.search("orchid carbon footprint",scope,"multimodal_hybrid",4)
    assert [(r["id"],r["score_breakdown"]) for r in new["results"]]==[(r["id"],r["score_breakdown"]) for r in after["results"]]


def test_page_diversity_preserves_governed_and_graph_slots():
    ranked=["approved","a1","a2","graph","b1","c1"]
    scores={"approved":1.2,"a1":1.,"a2":.9,"graph":.7,"b1":.8,"c1":.3}
    pages={"a1":("a",1),"a2":("a",1),"b1":("a",2),"c1":("b",1),"graph":("a",3)}
    direct={"approved","a1","a2","b1","c1"}
    result,info=diversify_physical_pages(ranked,scores,pages,direct,5)
    assert result==["approved","a1","b1","graph","a2","c1"]
    assert info["a2"]["same_page_preceding"]==1
    assert set(result)==set(ranked)

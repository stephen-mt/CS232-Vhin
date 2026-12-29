from pathlib import Path
import sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"evaluation"))
from multimedia import score_pages,evaluate,MANIFEST
from vhin.documents import DocumentStore,representation
from vhin.retrieval import search,index

def fixture():
    d={"filename":"public.pdf","sha256":"a"*64,"pages":2}
    common={"page_width":200,"page_height":200,"crop_image_path":None,"bbox":[.1,.1,.5,.5]}
    entries=[common|{"id":f"item-{i}","page_num":page,"page_image_path":f"doc-1/pages/page_{page}.png","raw_text":body,"element_type":kind,"table_markdown":table,"summary":vision}
             for i,(page,body,kind,table,vision) in enumerate([(1,"forest health","text",None,None),(1,"forest carbon","table","| unique_table |",None),(2,"soil carbon","picture",None,"unique_vision")])]
    return d,entries

def test_page_recall_uses_source_identity_and_deduplicates():
    q={"document":"one.pdf","pages":[1,2]}
    rows=[{"document":"two.pdf","page":2},{"document":"one.pdf","page":1},{"document":"one.pdf","page":1}]
    assert score_pages(rows,q)["page_recall_at_5"]==.5

def test_representation_ablation_and_scope(tmp_path):
    d,entries=fixture();store=DocumentStore(tmp_path/"db")
    store.register("doc-1",d["filename"],d["sha256"],"application/pdf","vision")
    store.complete("doc-1",{"pages":2,"evidence":entries})
    assert "unique_table" not in representation(entries[1],"text")
    assert "unique_table" in representation(entries[1],"structure")
    assert "unique_vision" not in representation(entries[2],"structure")
    assert search(store,"unique_table","text")["results"]==[]
    assert search(store,"unique_table","structure")["results"][0]["id"]=="item-1"
    assert search(store,"unique_vision","vision")["results"][0]["id"]=="item-2"
    assert search(store,"forest",document_ids=[])["results"]==[]
    assert len(search(store,"forest carbon",page_aware=True)["results"])==2
    with pytest.raises(ValueError,match="Incomplete"):
        search(store,"forest","structure","dense",model="fixture",query_vector=[1,0])
    index(store,"structure","fixture",lambda s:[1,0] if "forest" in s else [0,1])
    assert search(store,"forest","structure","rrf",model="fixture",query_vector=[1,0])["results"][0]["page_num"]==1

def test_failed_extractions_and_unconfigured_model_not_measured(monkeypatch):
    import multimedia
    monkeypatch.setattr(multimedia,"embedding_model",lambda:None)
    docs=[(d,f"doc-{i}",[],{"vision_enriched":0,"error":"ExtractionError"}) for i,d in enumerate(MANIFEST["documents"])]
    report=evaluate(docs,[],dense=True)
    assert len(report["extraction"])==4
    assert not report["records"] and not report["summary"]
    assert all(v["status"]=="not_run" for v in report["status"].values())

def test_paired_rankers_and_vision_coverage(monkeypatch):
    import multimedia
    monkeypatch.setattr(multimedia,"REGIONS",{"probes":[]})
    monkeypatch.setattr(multimedia,"embedding_model",lambda:None)
    d,entries=fixture()
    q={"question_id":"fixture","document":"public.pdf","question":"forest carbon","pages":[1],"modalities":["text"]}
    report=evaluate([(d,"doc-1",entries,{"vision_enriched":0})],[q],dense=True)
    assert len(report["records"])==4
    assert report["status"]["vision"]["status"]=="not_run"
    assert report["status"]["text/dense/element"]["status"]=="not_run"
    assert report["status"]["structure/bm25/element"]["candidate_count"]==3

def test_parsed_qadata_does_not_claim_geometry(tmp_path):
    store=DocumentStore(tmp_path/"db")
    store.register("doc","parsed.json","b"*64,"application/json","layout")
    row={"id":"p","element_type":"text","raw_text":"A paragraph","page_num":None}
    store.complete("doc",{"evidence":[row]},parsed=True)
    assert store.evidence("p")["bbox"] is None
    assert search(store,"paragraph")["results"][0]["page_num"] is None


def test_explicit_text_layer_benchmark_does_not_claim_table_or_vision(monkeypatch):
    import multimedia
    monkeypatch.setattr(multimedia,"REGIONS",{"probes":[]})
    d,entries=fixture()
    q={"question_id":"fixture","document":"public.pdf","question":"forest","pages":[1],"modalities":["text"]}
    entries=[e for e in entries if e["element_type"]=="text"]
    report=evaluate([(d,"doc-1",entries,{"requested_processing":"pdf_text","vision_enriched":0})],[q],dense=False)
    assert set(report["summary"])=={"text/bm25/element","text/bm25/page"}
    assert report["status"]["structure"]["status"]=="not_run"
    assert report["status"]["vision"]["status"]=="not_run"


def test_rebuild_repairs_only_selected_derived_vectors(tmp_path):
    d,entries=fixture();store=DocumentStore(tmp_path/"db")
    store.register("doc-1",d["filename"],d["sha256"],"application/pdf","vision")
    store.complete("doc-1",{"pages":2,"evidence":entries})
    store.register("doc-2","other.pdf","b"*64,"application/pdf","vision")
    store.complete("doc-2",{"pages":2,"evidence":[e|{"id":"other-"+e["id"],"page_image_path":e["page_image_path"].replace("doc-1/","doc-2/")} for e in entries]})
    index(store,"structure","fixture",lambda _: [1,0])
    index(store,"text","fixture",lambda _: [0,1])
    with store.connect(True) as db:
        db.execute("UPDATE embeddings SET vector=? WHERE strategy='structure' AND evidence_id='item-1'",(b'\0'*8,))
        before=[tuple(r) for r in db.execute("SELECT * FROM embeddings WHERE strategy='text' OR evidence_id LIKE 'other-%' ORDER BY evidence_id,strategy")]
    with pytest.raises(ValueError,match="rebuild"):
        search(store,"forest","structure","dense",model="fixture",query_vector=[1,0],document_ids=["doc-1"])
    assert index(store,"structure","fixture",lambda _: [1,0],document_ids=["doc-1"])["new_vectors"]==0
    repaired=index(store,"structure","fixture",lambda _: [1,0],document_ids=["doc-1"],rebuild=True)
    assert repaired["rebuilt"] and repaired["new_vectors"]==3
    with store.connect() as db:
        after=[tuple(r) for r in db.execute("SELECT * FROM embeddings WHERE strategy='text' OR evidence_id LIKE 'other-%' ORDER BY evidence_id,strategy")]
    assert before==after
    assert search(store,"forest","structure","dense",model="fixture",query_vector=[1,0],document_ids=["doc-1"])["vector_coverage"]==3
    with pytest.raises(RuntimeError,match="encoder unavailable"):
        index(store,"structure","fixture",lambda _: (_ for _ in ()).throw(RuntimeError("encoder unavailable")),document_ids=["doc-1"],rebuild=True)
    with pytest.raises(ValueError,match="Incomplete"):
        search(store,"forest","structure","dense",model="fixture",query_vector=[1,0],document_ids=["doc-1"])

import numpy as np
import pytest
from PIL import Image

from vhin.context import ContextStore, Scope, KnowledgeDraft, dump, now
from vhin.visual_retrieval import (add_page_anchor, asset_path, backfill_pages,
    fuse_page_streams, index_pages, maxsim, pending, rank_pages, save)


def test_maxsim_is_tokenwise_and_rejects_bad_vectors():
    query=[[1,0],[0,1]]
    assert maxsim(query,[[1,0],[0,1]])==pytest.approx(1.)
    assert maxsim(query,[[1,0]])==pytest.approx(.5)
    assert maxsim([[1,0]], [[-1,0],[-1,0]])==pytest.approx(-1.)
    with pytest.raises(ValueError):maxsim(query,[[0,0]])
    with pytest.raises(ValueError):maxsim(query,[[1,0,0]])


def fixture(store,root,d,domain,pages=2,source=None):
    store.domain(domain,domain)
    source=source or f"document:{d}"
    with store.connect(True) as db:
        db.execute("INSERT INTO documents(id,filename,sha256,mime,domain_id,status,pages,created_at,updated_at) VALUES(?,?,?,?,?,'ready',?,?,?)",
                   (d,d+".pdf",d*8,"application/pdf",domain,pages,now(),now()))
        document=dict(db.execute("SELECT * FROM documents WHERE id=?",(d,)).fetchone())
        ids=[]
        for i in range(1,pages+1):
            relative=f"{d}/pages/page_{i}.png"
            path=root/relative;path.parent.mkdir(parents=True,exist_ok=True)
            Image.new("RGB",(100,120),("red" if i==1 else "blue")).save(path)
            ids.append(add_page_anchor(store,db,document,i,relative,100,120,source))
        return ids


def test_index_scope_version_and_text_independence(tmp_path):
    store=ContextStore(tmp_path/"store.db");root=tmp_path/"assets"
    a,b=fixture(store,root,"one","public")
    secret,=fixture(store,root,"two","private",1)
    assert len(pending(store))==3
    assert not store.embedding_texts("media","test")
    assert not store.search("original page",Scope(domains=["public"]),mode="keyword_strict")["results"]
    class FixtureEncoder:
        identity="fixture-only"
        calls=0
        def image(self,path):
            self.calls+=1
            with Image.open(path) as im:
                return [[1,0]] if im.getpixel((0,0))[0]>0 else [[0,1]]
    fake=FixtureEncoder()
    assert index_pages(store,root,fake,limit=8)==3
    assert index_pages(store,root,fake,limit=8)==0
    assert fake.calls==3
    scope=Scope(domains=["public"])
    result=store.search("visual query",scope,"multimodal_hybrid",5,visual_query=[[1,0]],
                        visual_model=fake.identity,visual_only=True)
    assert result["visual_coverage"]==2 and result["effective_mode"]=="native_visual"
    assert [x["id"] for x in result["results"]]==[a,b]
    assert all(x["evidence"][0]["bbox"]==[0,0,1,1] for x in result["results"])
    assert secret not in {x["id"] for x in result["results"]}
    # Retirement must remove the vector from ranking even if bytes remain.
    with store.connect(True) as db:
        db.execute("UPDATE snippet_sources SET active=0 WHERE item_id=?",(a,))
    assert not save(store,a,fake.identity,"x",[[1,0]])
    result=store.search("visual query",scope,"multimodal_hybrid",5,visual_query=[[1,0]],
                        visual_model=fake.identity,visual_only=True)
    assert [x["id"] for x in result["results"]]==[b]
    assert result["visual_coverage"]==1
    with pytest.raises(ValueError):asset_path(root,"../store.db")


def test_equal_page_rank_fusion():
    pages={"text-a":("d",1),"text-b":("d",2)}
    hits=[("picture-c",.99),("picture-b",.8)]
    scores,detail=fuse_page_streams([("text-b",.8),("text-a",.7)],pages,hits,
                                  {"picture-c":("d",3),"picture-b":("d",2)})
    assert scores["text-b"]==pytest.approx(1/61+1/62)
    assert scores["picture-c"]==pytest.approx(1/61)
    assert "picture-b" not in scores
    assert detail["text-b"]["visual_page_id"]=="picture-b"
    assert pages["picture-c"]==("d",3)


def test_backfill_links_actual_pages_and_skips_inactive(tmp_path):
    store=ContextStore(tmp_path/"store.db");root=tmp_path/"assets"
    store.domain("d","D")
    for i in (1,2):
        path=root/f"doc/pages/page_{i}.png";path.parent.mkdir(parents=True,exist_ok=True)
        Image.new("RGB",(100,120),"white").save(path)
    with store.connect(True) as db:
        db.execute("INSERT INTO documents(id,filename,sha256,mime,domain_id,status,pages,created_at,updated_at) VALUES(?,?,?,?,?,'ready',?,?,?)",
            ("doc","one.pdf","a"*64,"application/pdf","d",2,now(),now()))
        db.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("snippet-ev","doc",1,"text",dump([0,0,.5,.5]),100,120,"doc/pages/page_1.png",None,"actual text",None,None,None,0))
        ident=store._learned(db,KnowledgeDraft(domain_id="d",title="Text",concept_key="text",
            body="actual text",kind="snippet",source_kind="extracted",evidence_ids=["snippet-ev"]),"document:d:one.pdf","a"*64)
    assert backfill_pages(store,root)==2
    assert backfill_pages(store,root)==0
    assert len(pending(store))==2
    with store.connect(True) as db: db.execute("UPDATE snippet_sources SET active=0 WHERE source_key='document:d:one.pdf'")
    assert not pending(store)
    assert backfill_pages(store,root)==0


def test_native_fallback_contains_no_facts():
    from vhin.ingest_v2 import raster_only_evidence
    result=raster_only_evidence({1:("doc/pages/page_1.png",100,200)}, "layout_failed")
    assert result["processing"]["quality"]=="partial"
    assert result["evidence"][0]["element_type"]=="page_image"
    assert result["evidence"][0]["bbox"]==[0,0,1,1]
    assert result["evidence"][0]["raw_text"]==""
    assert not result["evidence"][0]["summary"]

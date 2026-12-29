import numpy as np
import pytest
from PIL import Image
from vhin.documents import DocumentStore
from vhin.ingest_v2 import page_anchors
from vhin.retrieval import index,search
from vhin.visual_retrieval import maxsim


def test_maxsim_is_tokenwise_and_rejects_bad_vectors():
    query=[[1,0],[0,1]]
    assert maxsim(query,[[1,0],[0,1]])==pytest.approx(1.)
    assert maxsim(query,[[1,0]])==pytest.approx(.5)
    assert maxsim([[1,0]], [[-1,0],[-1,0]])==pytest.approx(-1.)
    with pytest.raises(ValueError):maxsim(query,[[0,0]])
    with pytest.raises(ValueError):maxsim(query,[[1,0,0]])


def test_native_index_strict_scope_and_pixel_ranking(tmp_path):
    store=DocumentStore(tmp_path/"store.db")
    raster={}
    for n,color in [(1,"red"),(2,"blue")]:
        rel=f"doc/pages/page_{n}.png"
        path=tmp_path/rel
        path.parent.mkdir(parents=True,exist_ok=True)
        Image.new("RGB",(10,10),color).save(path)
        raster[n]=(rel,10,10)
    store.register("doc","source.pdf","a"*64,"application/pdf","raster")
    store.complete("doc",{"pages":2,"evidence":page_anchors(raster)})
    with pytest.raises(ValueError,match="Incomplete"):
        search(store,"blue","native","maxsim",query_vector=[[0,1]],model="fixture",root=tmp_path)
    def encode(path):
        with Image.open(path) as im:
            r,g,b=im.getpixel((0,0))
            return [[1,0]] if r>b else [[0,1]]
    cost=index(store,"native","fixture",encode,root=tmp_path)
    assert cost["indexed"]==2 and cost["vector_bytes"]>0
    assert index(store,"native","fixture",encode,root=tmp_path)["new_vectors"]==0
    result=search(store,"blue","native","maxsim",query_vector=[[0,1]],model="fixture",root=tmp_path)
    assert result["results"][0]["page_num"]==2
    assert result["results"][0]["raw_text"]==""
    assert search(store,"blue","native","maxsim",document_ids=[],query_vector=[[0,1]],model="fixture",root=tmp_path)["results"]==[]
    with pytest.raises(ValueError,match="Incomplete"):
        search(store,"blue","native","maxsim",query_vector=[[0,1]],model="unindexed",root=tmp_path)


def test_native_index_rejects_changed_pixels(tmp_path):
    store=DocumentStore(tmp_path/"store.db")
    rel="doc/pages/page_1.png"
    path=tmp_path/rel
    path.parent.mkdir(parents=True)
    Image.new("RGB",(10,10),"red").save(path)
    store.register("doc","source.pdf","a"*64,"application/pdf","raster")
    store.complete("doc",{"pages":1,"evidence":page_anchors({1:(rel,10,10)})})
    index(store,"native","fixture",lambda _: [[1,0]],root=tmp_path)
    assert search(store,"x","native","maxsim",query_vector=[[1,0]],model="fixture",root=tmp_path)["results"]
    Image.new("RGB",(10,10),"blue").save(path)
    with pytest.raises(ValueError):
        search(store,"x","native","maxsim",query_vector=[[1,0]],model="fixture",root=tmp_path)
    with pytest.raises(ValueError):
        index(store,"native","fixture",lambda _: [[0,1]],root=tmp_path)


def test_native_requires_verified_original_page_root(tmp_path):
    store=DocumentStore(tmp_path/"db")
    with pytest.raises(ValueError,match="original page assets"):
        search(store,"page","native","maxsim",query_vector=[[1,0]],model="fixture")

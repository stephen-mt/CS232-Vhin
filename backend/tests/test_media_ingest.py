from pathlib import Path
import io

import pytest

from vhin.media_ingest import embedded_image_boxes, enrich_visuals, extend_linked_caption


def test_explicit_caption_region_is_local():
    box=[.2,.2,.6,.6]
    assert extend_linked_caption(box, [[.2,.62,.6,.65]]) == [.2,.2,.6,.65]
    assert extend_linked_caption(box, [[.2,.9,.6,.95]]) == box


def test_embedded_placement_geometry_rotation_and_duplicates():
    pymupdf=pytest.importorskip("pymupdf")
    from PIL import Image
    pic=Image.new("RGB",(160,160),"red")
    buf=io.BytesIO();pic.save(buf, format="PNG")
    with pymupdf.open() as pdf:
        page=pdf.new_page(width=400,height=600)
        page.insert_image(pymupdf.Rect(100,150,300,450),stream=buf.getvalue(),keep_proportion=False)
        # Tiny logo is not a visual evidence candidate.
        page.insert_image(pymupdf.Rect(5,5,15,15),stream=buf.getvalue())
        assert embedded_image_boxes(page,[]) == [[.25,.25,.75,.75]]
        assert embedded_image_boxes(page,[[.23,.23,.77,.77]]) == []
        page.set_rotation(90)
        assert embedded_image_boxes(page,[]) == [[.25,.25,.75,.75]]


def entry(i,page=1):
    return {"id":str(i),"page_num":page,"page_image_path":f"page-{page}.png",
            "crop_image_path":f"crop-{i}.png","vision_enriched":False,"summary":None}


def test_enrich_all_page_batches_and_retry_missing(monkeypatch,tmp_path):
    monkeypatch.setattr("vhin.media_ingest.time.sleep", lambda _:None)
    entries=[entry(i,1 if i<13 else 2) for i in range(21)]
    calls=[]
    def request(path,batch,root):
        assert len(batch)<=4
        assert len({e["page_num"] for e in batch})==1
        calls.append([e["id"] for e in batch])
        if len(calls)==1:
            return {e["id"]:"real provider fixture" for e in batch[1:]}
        return {e["id"]:"real provider fixture" for e in batch}
    result=enrich_visuals(entries,tmp_path,request=request)
    assert result["vision_attempted"]==21
    assert result["vision_enriched"]==21
    assert result["vision_retries"]==1
    assert calls[1]==["0"]
    assert result["vision_missing"]==0


def test_rate_limit_is_bounded(monkeypatch,tmp_path):
    monkeypatch.setattr("vhin.media_ingest.time.sleep", lambda _:None)
    entries=[entry(i) for i in range(10)]
    class Limit(Exception):
        code=429
    def request(*args):
        raise Limit()
    result=enrich_visuals(entries,tmp_path,request=request)
    assert result["vision_calls"]==3
    assert result["vision_enriched"]==0
    assert result["vision_attempted"]==4
    assert result["vision_unenriched_reasons"]=={"transient_provider_error":4,"provider_rate_limit":6}


def test_explicit_region_budget(monkeypatch,tmp_path):
    entries=[entry(i) for i in range(5)]
    result=enrich_visuals(entries,tmp_path,max_regions=2,request=lambda _,b,__:{e["id"]:"description" for e in b})
    assert result["vision_enriched"]==2
    assert result["vision_unenriched_reasons"]=={"region_limit":3}


def test_vision_payload_does_not_mutate_cited_raster(tmp_path):
    pytest.importorskip("google.genai")
    from PIL import Image
    from vhin.media_ingest import vision_image

    small=tmp_path/"small.png"
    Image.new("RGB",(160,160),"red").save(small)
    assert vision_image(small).inline_data.data==small.read_bytes()
    large=tmp_path/"large.png"
    Image.effect_noise((2400,2400),100).convert("RGB").save(large)
    original=large.read_bytes()
    assert len(original)>1_000_000
    part=vision_image(large)
    assert part.inline_data.mime_type=="image/jpeg"
    assert len(part.inline_data.data)<=1_000_000
    assert large.read_bytes()==original
    with Image.open(io.BytesIO(part.inline_data.data)) as image:
        assert max(image.size)<=2000

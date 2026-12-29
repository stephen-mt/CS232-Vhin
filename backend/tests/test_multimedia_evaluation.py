from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "evaluation"))
from multimedia import populate, score_pages
from vhin.context import ContextStore


def test_page_recall_uses_doc_id_and_deduplicates():
    question = {"document": "one.pdf", "pages": [1, 2]}
    ranked = [{"document": "two.pdf", "page": 2}, {"document": "one.pdf", "page": 1},
              {"document": "one.pdf", "page": 1}]
    result = score_pages(ranked, question)
    assert result["page_recall_at_5"] == .5
    assert result["page_mrr_at_5"] == .5
    assert result["missing_pages"] == [2]


def test_representation_ablation_keeps_candidates_fixed(tmp_path):
    doc = {"filename": "one.pdf", "sha256": "a"*64}
    base = {"page_num": 1, "bbox": [0.1, 0.1, 0.9, 0.9], "page_width": 10, "page_height": 10,
            "page_image_path": "page.png", "crop_image_path": "crop.png"}
    docs = [(doc, "doc-1", [
        base | {"stable_id": "table-1", "element_type": "table", "raw_text": "actual cells",
                "table_markdown": "| unique_table |", "table_html": "<table></table>", "summary": "unique_vision"},
        base | {"stable_id": "picture-1", "element_type": "picture", "raw_text": "", "summary": "only_image"}
    ], {})]
    seen = {}
    for condition in "ABCD":
        store = ContextStore(tmp_path / f"{condition}.db")
        ids = populate(store, docs, condition)
        assert set(ids) == {"table-1", "picture-1"}
        with store.connect() as db:
            media = {r["item_id"]: r["content"] for r in db.execute("SELECT * FROM fts_media")}
            raw = {r["item_id"]: r["content"] for r in db.execute("SELECT * FROM fts_raw")}
        if seen:
            assert raw == seen
        else:
            seen = raw
        assert ("unique_table" in media["table-1"]) == (condition in "BD")
        assert ("unique_vision" in media["table-1"]) == (condition in "CD")
        assert ("only_image" in media["picture-1"]) == (condition in "CD")


def test_all_extractions_failed_remain_visible():
    from multimedia import MANIFEST, evaluate
    docs = [(d, f"doc-{i}", [], {"vision_enriched": 0, "error": "ExtractionError"})
            for i, d in enumerate(MANIFEST["documents"])]
    result = evaluate(docs, [], dense=False)
    assert len(result["extraction"]) == 4
    assert not result["records"]
    assert all(v["status"] == "not_run" for v in result["status"].values())
    assert all(v is None for v in result["summary"].values())
    assert len(result["regions"]) == 6


def test_paired_ranker_comparison_on_same_extraction(tmp_path, monkeypatch):
    from multimedia import evaluate
    import multimedia
    monkeypatch.setattr(multimedia, "REGIONS", {"probes":[]})
    d={"filename":"public.pdf","sha256":"abc"}
    common={"page_width":200,"page_height":200,"page_image_path":"page.png","crop_image_path":None,
            "bbox":[0.1,0.1,0.5,0.5],"element_type":"text","table_markdown":None,"table_html":None,"summary":None}
    entries=[common|{"stable_id":f"item-{i}","page_num":page,"raw_text":body}
             for i,(page,body) in enumerate([(1,"forest health"),(1,"forest carbon"),(2,"soil carbon")])]
    docs=[(d,"doc-1",entries,{"vision_enriched":0,"vision_model":None})]
    q={"question_id":"fake_fixture","document":"public.pdf","question":"forest carbon","pages":[1],"modalities":["text"]}
    report=evaluate(docs,[q],dense=False)
    assert report["ranking_version"]=="document_page_element_v1"
    assert len(report["records"])==len(report["ranking_comparison"]["records"])==2
    assert report["status"]["A"]["candidate_count"]==report["status"]["B"]["candidate_count"]==3
    assert report["ranking_comparison"]["legacy_same_extraction"]["A"]["count"]==1
    assert report["summary"]["C"] is None


def test_native_evaluator_indexes_every_original_page_without_ocr(tmp_path, monkeypatch):
    import pytest
    pymupdf=pytest.importorskip("pymupdf")
    from PIL import Image
    import native_visual
    from multimedia import sha
    pdf_path=tmp_path/"pdfs"/"original.pdf";pdf_path.parent.mkdir()
    with pymupdf.open() as pdf:
        for color in ((1,0,0),(0,0,1)):
            page=pdf.new_page(width=100,height=100)
            page.draw_rect(page.rect,color=color,fill=color)
        pdf.save(pdf_path)
    class Fixture:
        identity="fixture-not-measured-model"
        def image(self,path):
            with Image.open(path) as im:
                r,g,b=im.getpixel((im.width//2,im.height//2))
            return [[1,0]] if r>b else [[0,1]]
        def query(self,q):return [[0,1]]
    monkeypatch.setattr(native_visual,"encoder",lambda:Fixture())
    d={"filename":"original.pdf","sha256":sha(pdf_path),"pages":2}
    docs=[(d,"doc-1",[],{"vision_enriched":0})]
    q={"question_id":"fixture","document":"original.pdf","question":"color","pages":[2],"modalities":["figure"]}
    result=native_visual.evaluate_native(tmp_path,tmp_path/"cache",docs,[q],dense=True)
    assert result["indexed_pages"]==2
    assert set(result["summary"])=={"pixels"}
    assert result["records"][0]["ranked"][0]["page"]==2
    assert result["records"][0]["ranked"][0]["kind"]=="page_image"

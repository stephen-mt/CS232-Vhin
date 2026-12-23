"""Live M3 API smoke. PDF argument must be the synthetic returns-policy fixture."""
import sys,uuid
from pathlib import Path
import httpx
from smoke_vhin_api import call,BASE,main as smoke_m2

def main():
    smoke_m2()
    from vhin.mcp_server import scoped_results
    p=next(x for x in call("/agents") if x["name"]=="Retail analyst")
    r=call("/query",{"profile_id":p["id"],"sql":"SELECT channel, count(*) AS n FROM acme.sales.orders GROUP BY channel ORDER BY channel"})
    chart=call("/charts",{"result_id":r["id"],"kind":"bar","x":"channel","y":"n"})
    assert chart["values"]==[{"label":row[0],"value":row[1]} for row in r["rows"]],chart
    call("/charts",{"result_id":r["id"],"kind":"bar","x":"invented","y":"n"},400)
    print("PASS: chart values match real SQL output; invented field rejected",flush=True)
    with httpx.Client(base_url=BASE,timeout=160,trust_env=False) as c:
        def upload(path,filename,data):
            response=c.post(path,files={"file":(filename,data)})
            assert response.status_code==201,(response.status_code,response.text[:1000])
            return response.json()
        imported=upload("/datasets/upload","demo.csv",b"channel,amount\nOnline,100\nStore,200\n")
        assert imported["row_count"]==2 and imported["id"] in {t["id"] for t in call("/datasets")},imported
        # The actual registered Parquet is used as the second input.
        import os
        state=Path(os.environ["VHIN_STATE"])
        parquet=next((state/"uploads").glob(imported["id"].split("upload_")[-1]+"*/data.parquet"))
        imported2=upload("/datasets/upload","demo.parquet",parquet.read_bytes())
        assert imported2["row_count"]==2 and imported2["id"] in {t["id"] for t in call("/datasets")}
        print("PASS: CSV and Parquet materialized and registered with READ authorization",flush=True)
        doc=upload("/documents/upload","retail-policy.pdf",Path(sys.argv[1]).read_bytes())
        assert doc["status"]=="review_required" and doc["extraction_status"]=="success" and doc["page_count"]==2,doc
        assert any(b["kind"]=="table" and "Online" in b["text"] for p in doc["pages"] for b in p["blocks"]),doc
        ident=doc["id"]
        assert c.get("/documents/"+ident+"/file").content.startswith(b"%PDF-")
        call("/documents/"+ident+"/sync",{"dataset_id":"acme.sales.orders"},409)
        call("/documents/"+ident+"/sync",{"dataset_id":"acme.sales.refunds","confirmed":True},400)
        synced=call("/documents/"+ident+"/sync",{"dataset_id":"acme.sales.orders","confirmed":True})
        assert synced["status"]=="synced" and synced["sync_state"]=="FINISHED",synced
        result=call("/knowledge/search?q=returns%20policy")
        hits=[h for h in result["results"] if any(ident in l.get("asset_id","") and "#page=" in l.get("asset_id","") for l in h.get("links",[]))]
        assert hits,result
        assert any(ident in l.get("asset_id","") for h in scoped_results(result,p)["results"] for l in h.get("links",[])),hits
        assert not any(ident in l.get("asset_id","") for h in scoped_results(result,{**p,"datasets":["acme.sales.customers"]})["results"] for l in h.get("links",[]))
        print("PASS: Docling 2 pages + table, native reviewed source sync, actual retrieved page citation",flush=True)
    marker="vhinreview"+uuid.uuid4().hex[:12]
    title="Vhin test "+marker
    page=call("/knowledge/drafts",{"domain":"domains/finance","title":title,"body":"Synthetic knowledge lifecycle test for the Vhin local demo."},201)
    assert page["state"]=="DRAFT",page
    assert any(x.get("name")==page["name"] and x.get("state")=="DRAFT" for x in call("/knowledge/pages"))
    assert not any(h.get("title")==title for h in call("/knowledge/search?q="+marker)["results"])
    pid=page["name"].split("/")[-1]
    call("/knowledge/pages/"+pid+"/publish",{"confirmed":False},409)
    published=call("/knowledge/pages/"+pid+"/publish",{"confirmed":True})
    assert published["state"]=="PUBLISHED",published
    assert any(h.get("title")==title for h in call("/knowledge/search?q="+marker)["results"])
    print("PASS: native DRAFT then explicit human-confirmed PUBLISHED",flush=True)
if __name__=="__main__": main()

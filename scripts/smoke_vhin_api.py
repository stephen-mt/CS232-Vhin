"""Live M2 API smoke: requires real local UC + Omnigent + Vhin."""
import json, os, urllib.request, urllib.error

BASE=os.getenv("VHIN_TEST_URL","http://127.0.0.1:8000")+"/api"
def call(path,body=None,expected=200):
    data=json.dumps(body).encode() if body is not None else None
    req=urllib.request.Request(BASE+path,data=data,headers={"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(req,timeout=50) as r:
            assert r.status==expected,(path,r.status,expected)
            return json.load(r)
    except urllib.error.HTTPError as e:
        payload=json.load(e)
        assert e.code==expected,(path,e.code,payload)
        return payload

def main():
    h=call("/health");assert h["unity"] and h["omni"] and not h["inference_enabled"],h
    profiles=call("/agents");p=next(x for x in profiles if x["name"]=="Retail analyst")
    assert p["active"],p
    datasets=call("/datasets");assert {"acme.sales.orders","acme.sales.customers"}<={t["id"] for t in datasets}
    assert "acme.sales.refunds" not in {t["id"] for t in datasets}
    print("PASS: Vhin live services, registered profile, authorized datasets")
    search=call("/knowledge/search?q=net%20revenue")
    assert search["results"],search
    print("PASS: native retrieval through Vhin API")
    session=call("/sessions",{"profile_id":p["id"],"title":"Vhin smoke"},201)
    snapshot=call("/sessions/"+session["id"])
    assert snapshot["id"]==session["id"] and not snapshot["items"],snapshot
    assert any(x["id"]==session["id"] for x in call("/sessions"))
    call("/sessions/"+session["id"]+"/turn",{"text":"synthetic"},409)
    print("PASS: real created/reopened session; unverified inference fail-closed")
    result=call("/query",{"profile_id":p["id"],"sql":"SELECT count(*) AS n FROM acme.sales.orders"})
    assert result["rows"]==[[5000]],result
    assert call("/results/"+result["id"])["rows"]==[[5000]]
    call("/query",{"profile_id":p["id"],"sql":"SELECT count(*) FROM acme.sales.refunds"},400)
    call("/query",{"profile_id":p["id"],"sql":"SELECT * FROM read_csv_auto('/tmp/vhin-test-not-a-real-file.csv')"},400)
    call("/query",{"profile_id":p["id"],"sql":"DELETE FROM acme.sales.orders"},400)
    print("PASS: persisted result; unauthorized dataset, external file and write refused")
if __name__=="__main__":main()

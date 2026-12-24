"""Build an actual deterministic analytical snapshot and optional PDF example."""
import argparse
import json
from pathlib import Path
import random
from datetime import date,timedelta,datetime,timezone
import hashlib
import duckdb

def profile(conn):
    tables={}
    for (name,) in conn.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='main' AND table_type='BASE TABLE' ORDER BY table_name").fetchall():
        if not name.isidentifier(): raise ValueError("Dataset names must be identifiers")
        t='"'+name+'"'
        n=conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
        cols=[]
        for col,typ,*_ in conn.execute(f"DESCRIBE {t}").fetchall():
            c='"'+col.replace('"','""')+'"'
            nonnull,distinct=conn.execute(f"SELECT count({c}),count(DISTINCT {c}) FROM {t}").fetchone()
            vals=[str(x[0])[:160] for x in conn.execute(f"SELECT DISTINCT {c} FROM {t} WHERE {c} IS NOT NULL ORDER BY {c} LIMIT {30 if distinct<=30 else 5}").fetchall()]
            lo,hi=conn.execute(f"SELECT min({c}),max({c}) FROM {t}").fetchone()
            cols.append({"name":col,"type":typ,"null_rate":(n-nonnull)/max(1,n),"distinct_count":distinct,"values":vals,"values_complete":distinct<=30,"min":str(lo)[:160] if lo is not None else None,"max":str(hi)[:160] if hi is not None else None})
        tables[name]={"name":name,"row_count":n,"columns":cols}
    return tables

def seed(path):
    path.mkdir(parents=True,exist_ok=True)
    db=path/"snapshot.duckdb"
    if db.exists(): raise FileExistsError(f"Refusing to overwrite {db}")
    conn=duckdb.connect(str(db));r=random.Random(232)
    conn.execute("CREATE TABLE sales(order_id INTEGER, order_date DATE, region VARCHAR, category VARCHAR, channel VARCHAR, status VARCHAR, net_amount BIGINT, cost BIGINT)")
    rows=[]
    for i in range(1,2201):
        amount=r.randrange(100,5000)*1000
        rows.append((i,date(2025,1,1)+timedelta(days=r.randrange(365)),r.choice(["South","Central","North"]),r.choice(["Home","Electronics","Fashion"]),r.choice(["Online","Store"]),r.choices(["completed","refunded","cancelled"],[90,6,4])[0],amount,int(amount*.68)))
    conn.executemany("INSERT INTO sales VALUES (?,?,?,?,?,?,?,?)",rows)
    tables=profile(conn);conn.close()
    manifest={"snapshot_id":hashlib.sha256(db.read_bytes()).hexdigest()[:24],"last_updated_at":datetime.now(timezone.utc).isoformat(),"tables":tables}
    (path/"manifest.json").write_text(json.dumps(manifest,indent=2))
    return manifest

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("directory",type=Path);args=p.parse_args();print(seed(args.directory)["snapshot_id"])

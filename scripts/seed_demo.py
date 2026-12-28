"""Build an actual deterministic analytical snapshot and optional PDF example."""
import argparse
import csv
import tempfile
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

def logical_snapshot_id(conn, tables):
    """Fingerprint logical values and schema, independent of storage layout."""
    digest=hashlib.sha256(b"vhin-logical-snapshot-v1\n")
    def add(value):
        digest.update(json.dumps(value,ensure_ascii=False,default=str,separators=(",",":")).encode())
        digest.update(b"\n")
    for name in sorted(tables):
        t='"'+name.replace('"','""')+'"'
        add([name,conn.execute(f"DESCRIBE {t}").fetchall()])
        rows=conn.execute(f"SELECT * FROM {t} ORDER BY ALL")
        while batch:=rows.fetchmany(2048):
            for row in batch:add(row)
        add(["end",name])
    return "logical-v1-"+digest.hexdigest()[:32]

def insert_rows(conn, table, rows):
    # Bulk load avoids tens of thousands of INSERT round trips in image builds.
    with tempfile.NamedTemporaryFile(mode="w",newline="",suffix=".csv") as f:
        csv.writer(f).writerows(rows);f.flush()
        conn.execute(f"COPY {table} FROM ? (FORMAT CSV, HEADER FALSE, NULL '')",[f.name])

def seed(path):
    path.mkdir(parents=True,exist_ok=True)
    db=path/"snapshot.duckdb"
    if db.exists(): raise FileExistsError(f"Refusing to overwrite {db}")
    conn=duckdb.connect(str(db));r=random.Random(232)
    # Deterministic relational fixture. All persons, orders, suppliers and
    # policies are synthetic; no external data or network access is required.
    conn.execute("BEGIN")
    conn.execute("CREATE TABLE products(product_id INTEGER PRIMARY KEY, category VARCHAR, product_name VARCHAR, list_price BIGINT)")
    products=[(i,("Home","Electronics","Fashion")[(i-1)%3],f"SKU-{i:04d}",r.randrange(100,5000)*1000) for i in range(1,241)]
    insert_rows(conn,"products",products)
    conn.execute("CREATE TABLE customers(customer_id INTEGER PRIMARY KEY, home_region VARCHAR, segment VARCHAR, joined_on DATE)")
    customers=[(i,r.choice(["South","Central","North"]),r.choices(["Consumer","Small business","Enterprise"],[75,20,5])[0],date(2022,1,1)+timedelta(days=r.randrange(1095))) for i in range(1,2501)]
    insert_rows(conn,"customers",customers)
    conn.execute("CREATE TABLE sales(order_id INTEGER PRIMARY KEY, order_date DATE, region VARCHAR, category VARCHAR, channel VARCHAR, status VARCHAR, net_amount BIGINT, cost BIGINT, customer_id INTEGER, product_id INTEGER)")
    conn.execute("CREATE TABLE fulfillment(order_id INTEGER PRIMARY KEY, carrier VARCHAR, promised_date DATE, delivered_date DATE, delivery_status VARCHAR, shipping_cost BIGINT)")
    conn.execute("CREATE TABLE refund_events(refund_id INTEGER PRIMARY KEY, order_id INTEGER, refund_date DATE, refund_amount BIGINT, reason VARCHAR)")
    orders=[];shipments=[];refunds=[]
    for i in range(1,24001):
        customer=r.choice(customers);product=r.choice(products)
        day=date(2024,1,1)+timedelta(days=r.randrange(1065))
        region=customer[1];channel=r.choices(["Online","Store"],[62,38])[0]
        amount=product[3]*r.choices([1,2,3],[81,16,3])[0]
        status=r.choices(["completed","refunded","cancelled"],[89,7,4])[0]
        cost=round(amount*r.uniform(.57,.78))
        orders.append((i,day,region,product[1],channel,status,amount,cost,customer[0],product[0]))
        if status!="cancelled" and channel=="Online":
            carrier=r.choice(["Swift","Lotus","Mekong"]);sla={"South":2,"Central":3,"North":4}[region]
            delay=max(1,sla+r.choices([-2,-1,0,1,2,4],[10,30,40,10,7,3])[0]+(1 if carrier=="Mekong" else 0))
            lost=r.random()<.012
            shipments.append((i,carrier,day+timedelta(days=sla),None if lost else day+timedelta(days=delay),"lost" if lost else "delivered",r.randrange(18,82)*1000))
        if status=="refunded":
            parts=[amount] if r.random()<.66 else [amount//2,amount-amount//2]
            for j,value in enumerate(parts):
                refunds.append((len(refunds)+1,i,day+timedelta(days=7+j),value,r.choice(["Damaged","Changed mind","Wrong item"])))
    insert_rows(conn,"sales",orders)
    insert_rows(conn,"fulfillment",shipments)
    insert_rows(conn,"refund_events",refunds)
    conn.execute("CREATE TABLE finance_plan(month DATE, region VARCHAR, revenue_target BIGINT, PRIMARY KEY(month,region))")
    # Independent synthetic planning assumptions, not a fixed multiplier of actual sales.
    plan=[]
    for month in range(35):
        month_start=date(2024+month//12,month%12+1,1)
        seasonal=1.15 if month_start.month in (11,12,1) else 1.0
        for region in ("South","Central","North"):
            plan.append((month_start,region,round(r.randrange(440,790)*1_000_000*seasonal*(1+month*.003))))
    insert_rows(conn,"finance_plan",plan)
    conn.execute("CREATE TABLE supplier_terms(product_id INTEGER PRIMARY KEY, supplier VARCHAR, rebate_bps INTEGER, contract_tier VARCHAR)")
    insert_rows(conn,"supplier_terms",[(p[0],f"Supplier-{1+p[0]%17:02d}",r.randrange(100,750),r.choice(["Standard","Priority"])) for p in products])
    conn.execute("COMMIT")
    tables=profile(conn);snapshot_id=logical_snapshot_id(conn,tables);conn.close()
    manifest={"demo_version":"commerce-2026-v1","snapshot_id":snapshot_id,"last_updated_at":datetime.now(timezone.utc).isoformat(),"tables":tables}
    (path/"manifest.json").write_text(json.dumps(manifest,indent=2))
    return manifest

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("directory",type=Path);args=p.parse_args();print(seed(args.directory)["snapshot_id"])

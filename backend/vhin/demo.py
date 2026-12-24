"""Synthetic commerce workspace fixture, not query routing or inferred knowledge."""
from .context import KnowledgeDraft, now, uid, dump
import hashlib
from .workspace import ALL_TOOLS

VERSION="commerce-2026-v1"
DOMAINS=[
    ("retail-customers","Customer & product","Customer segmentation and product dimensions","retail"),
    ("retail-fulfillment","Fulfillment","Shipping, returns and carrier service levels","retail"),
    ("retail-finance","Finance","Revenue plans and confidential supplier terms","retail"),
]
# id, domain, concept, title, definition, aliases, required assets.
PAGES=[
    ("commerce-sales-joins","retail","sales-joins","Order relationships","sales is one row per order. Join sales.customer_id to customers.customer_id and sales.product_id to products.product_id. Both dimensions are unique, so those joins do not fan out. Join fulfillment by order_id (at most one shipment per order). refund_events may have multiple events per order: aggregate them by order_id before joining sales or counting orders.",["join keys","foreign key","fanout","grain"],["sales","customers","products","fulfillment","refund_events"]),
    ("commerce-time","retail","reporting-period","Reporting period","Sales reporting uses order_date (calendar day); monthly sales group by DATE_TRUNC('month', order_date). The fixture covers 2024-01 through 2026-11. Refund and delivery events use their own event dates for event reporting.",["month","quarter","monthly trends","tháng"],["sales"]),
    ("commerce-status","retail","order-status","Order lifecycle","Completed orders are recognized in net revenue; cancelled and refunded orders are not. Gross checkout turnover is an operational observation, not certified net revenue. No status filter may be removed from the certified net revenue metric.",["order status","completed","cancelled"],["sales"]),
    ("commerce-segment","retail-customers","customer-segment","Customer segmentation","customers contains one row per customer_id. Segment is Consumer, Small business or Enterprise. Use customers.segment, not orders.category. Join sales.customer_id to customers.customer_id for realized sales by segment.",["customer type","buyer group","phân khúc"],["sales","customers"]),
    ("commerce-customer-count","retail-customers","customer-count","Active purchasing customers","Count distinct customer_id in completed sales within the requested order_date interval. Do not count accounts from the customers dimension as purchasers.",["unique buyers","active customer","khách hàng"],["sales","customers"]),
    ("commerce-product","retail-customers","product","Product catalog and realized prices","products is one row per product_id. products.list_price is the catalog unit price, not realized order revenue. sales.net_amount is the actual order amount. sales.category equals products.category in the fixture.",["SKU","list price","product revenue"],["sales","products"]),
    ("commerce-repeat","retail-customers","repeat-purchase","Repeat buyers","Repeat buyers are customers with at least two completed orders in the selected period. Compute order counts by customer_id before classifying; one customer counts once.",["returning customers","repeat purchase","retention"],["sales","customers"]),
    ("commerce-fulfillment-grain","retail-fulfillment","fulfillment-grain","Shipment grain","fulfillment contains at most one row per order_id, only online non-cancelled orders. Store purchases have no shipment. Join sales.order_id to fulfillment.order_id; never use sales alone as the delivery denominator.",["shipment grain","shipping join","parcel"],["sales","fulfillment"]),
    ("commerce-ontime","retail-fulfillment","on-time","On-time delivery rate","Among delivered shipments only, count delivered_date <= promised_date divided by count of delivered shipments; multiply by 100. Exclude lost shipments and missing delivered_date from both numerator and denominator. Certified metric: on_time_delivery.",["OTD","SLA attainment","đúng hạn"],["fulfillment"]),
    ("commerce-lost","retail-fulfillment","lost-rate","Lost shipment rate","Lost shipment rate is count where delivery_status='lost' divided by all fulfillment rows. Lost shipments have no delivered_date. Do not include them in the delivered-only on-time denominator.",["lost parcels","missing shipment"],["fulfillment"]),
    ("commerce-shipping-cost","retail-fulfillment","shipping-cost","Shipping expense","Shipping cost is shipping_cost in VND per shipment. Include lost shipments because carrier cost has been incurred. Certified metric: shipping_expense.",["logistics cost","carrier expense"],["fulfillment"]),
    ("commerce-refund-grain","retail-fulfillment","returns-grain","Refund events and join fanout","refund_events records one payment reversal event per refund_id, not one order. Some refunded orders have two events. Sum refund_amount at order_id grain before joining sales. Count distinct order_id for refunded-order volume.",["multiple refunds","refund fanout","payment reversal"],["sales","refund_events"]),
    ("commerce-refund-amount","retail-fulfillment","refund-amount","Cash refunded","Sum refund_amount across refund_events. Use refund_date for cash-refund reporting. This is cash refunded, not a deduction from already completed-only net revenue. Certified metric: cash_refunded.",["refund cash","reversal amount","hoàn tiền"],["refund_events"]),
    ("commerce-claims-a","retail-fulfillment","carrier-claim-window","Carrier claim deadline – operations handbook","Operations handbook gives 14 calendar days from promised delivery for carrier claims. This demo policy conflicts with the claims desk Page; ask for clarification before applying a deadline.",["carrier claim deadline","lost parcel claims"],["fulfillment"]),
    ("commerce-claims-b","retail-fulfillment","carrier-claim-window","Carrier claim deadline – claims desk","Claims desk manual gives 21 calendar days from promised delivery. This is an independently certified fixture definition awaiting reconciliation with the operations handbook.",["carrier claim deadline","lost parcel claims"],["fulfillment"]),
    ("commerce-finance-plan","retail-finance","plan-grain","Monthly revenue target","finance_plan has one row per calendar month and region, revenue_target in VND. Aggregate completed sales to month and region first, then join plan on both columns. Never sum the target after joining raw sales.",["budget","target","plan attainment","kế hoạch"],["sales","finance_plan"]),
    ("commerce-plan-ratio","retail-finance","plan-attainment","Revenue target attainment","Target attainment percentage is completed sales revenue divided by matching revenue_target, times 100. Aggregate by matching month and region before joining; do not average monthly percentages to calculate total attainment.",["target attainment","budget variance"],["sales","finance_plan"]),
    ("commerce-rebate","retail-finance","supplier-rebate","Confidential supplier rebate","supplier_terms is restricted to the Finance demo profile. rebate_bps is basis points, not percent (100 basis points = 1%). Join product_id only with approved supplier terms. Supplier rebate fixture terms are not deductions from certified net revenue.",["supplier rebate","negotiated contract","rebate"],["supplier_terms"]),
]
EDGES=[
    ("commerce-sales-joins","retail-sales-grain","defined_by"),
    ("commerce-customer-count","commerce-segment","defined_by"),
    ("commerce-repeat","commerce-customer-count","computed_from"),
    ("commerce-product","commerce-sales-joins","joins_to"),
    ("commerce-ontime","commerce-fulfillment-grain","defined_by"),
    ("commerce-ontime","commerce-lost","related_to"),
    ("commerce-shipping-cost","commerce-fulfillment-grain","defined_by"),
    ("commerce-refund-amount","commerce-refund-grain","defined_by"),
    ("commerce-plan-ratio","commerce-finance-plan","computed_from"),
    ("commerce-plan-ratio","retail-revenue-v2","computed_from"),
    ("commerce-status","retail-revenue-v2","defined_by"),
]
# Deliberate source observations for ablation; they have no approval authority.
SNIPPETS=[
    ("commerce-observed-turnover","retail","net-revenue","Historical dashboard: gross checkout turnover","Gross checkout turnover in the historical dashboard sums all sales.net_amount without filtering refunded or cancelled orders. This is observed example dashboard logic, not an approved financial definition.",["gross checkout turnover","revenue dashboard"],["sales"]),
    ("commerce-observed-otd","retail-fulfillment","on-time","Legacy delivery dashboard: parcel success ratio","Parcel success ratio counted all fulfillment rows, including lost shipments, as denominator. Historical dashboard observation; not the current delivered-only on-time delivery definition.",["parcel success ratio","old SLA dashboard"],["fulfillment"]),
    ("commerce-observed-refunds","retail-fulfillment","returns-grain","Exploratory refund join","Analyst draft query joined refund_events to sales without aggregation; repeat order IDs can duplicate sales amounts. This fixture records the observed join, not a recommended query.",["refund join history"],["sales","refund_events"]),
]
OBSERVATION_SQL={
    "commerce-observed-turnover":("SELECT SUM(net_amount) FROM sales","SUM(net_amount)"),
    "commerce-observed-otd":("SELECT 100.0 * SUM(CASE WHEN delivered_date <= promised_date THEN 1 ELSE 0 END) / COUNT(*) FROM fulfillment","COUNT(*)"),
    "commerce-observed-refunds":("SELECT SUM(s.net_amount) FROM sales s JOIN refund_events r ON s.order_id = r.order_id","JOIN refund_events r ON s.order_id = r.order_id"),
}
PROFILES=[
    {"id":"commerce","name":"Commerce analyst","instructions":"Analyze retail, products, customers and logistics. Use governed metrics and check joins at the stated grain; finance supplier terms are not available.","domains":["retail","retail-customers","retail-fulfillment"],"datasets":["sales","products","customers","fulfillment","refund_events"]},
    {"id":"finance-demo","name":"Finance analyst","instructions":"Analyze financial targets and certified revenue. Aggregate sales to month and region before joining finance_plan. Treat supplier terms as scoped financial context.","domains":["retail","retail-finance","retail-fulfillment"],"datasets":["sales","finance_plan","supplier_terms","refund_events","fulfillment"]},
    {"id":"operations-demo","name":"Fulfillment analyst","instructions":"Analyze shipment SLA and returns. Ask for clarification on open conflicting carrier claim policies.","domains":["retail-fulfillment"],"datasets":["sales","fulfillment","refund_events"]},
]

def install(store, manifest):
    """Add the versioned example once, without overwriting user edits or custom data."""
    if manifest.get("demo_version")!=VERSION or not all(set(x[-1]).issubset(manifest["tables"]) for x in PAGES+SNIPPETS):
        return False
    with store.connect(True) as db:
        db.execute("CREATE TABLE IF NOT EXISTS installed_fixtures(version TEXT PRIMARY KEY)")
        if db.execute("SELECT 1 FROM installed_fixtures WHERE version=?",(VERSION,)).fetchone():return False
        if not db.execute("SELECT 1 FROM domains WHERE id='retail'").fetchone():return False
        # Never overwrite an existing custom domain, page or link.
        for ident,name,description,parent in DOMAINS:
            if db.execute("INSERT OR IGNORE INTO domains VALUES(?,?,?)",(ident,name,description)).rowcount:
                db.execute("INSERT INTO domain_parents VALUES(?,?)",(ident,parent))
        for learned,entries in [(False,PAGES),(True,SNIPPETS)]:
            for ident,domain,concept,title,body,aliases,assets in entries:
                if db.execute("SELECT 1 FROM items WHERE id=?",(ident,)).fetchone():continue
                draft=KnowledgeDraft(domain_id=domain,concept_key=concept,title=title,body=body,synonyms=aliases,assets=assets,source_kind="extracted" if learned else "modeled",kind="snippet" if learned else "page",source_ref="Synthetic commerce fixture / "+("historical observation" if learned else "business handbook"),source_version=VERSION)
                store._create(db,draft,ident)
                if learned:
                    db.execute("INSERT INTO snippet_sources VALUES(?,?,?,?,?,?)",(ident,"fixture:"+ident,VERSION,1,"",now()))
                    sql,quote=OBSERVATION_SQL[ident]
                    fingerprint=hashlib.sha256((VERSION+ident+sql).encode()).hexdigest()
                    db.execute("INSERT INTO learned_sources VALUES(?,?,?,?,?,?,?,?)",(fingerprint,"sql",domain,dump(assets),"Synthetic historical query template (not live execution)",manifest["snapshot_id"],sql,now()))
                    db.execute("INSERT INTO learned_proposals VALUES(?,?,?)",(fingerprint,ident,quote))
                else:db.execute("UPDATE items SET status='certified',reviewed_at=? WHERE id=?",(now(),ident))
        for a,b,kind in EDGES:
            if db.execute("SELECT count(*) FROM items WHERE id IN (?,?) AND status='certified'",(a,b)).fetchone()[0]==2:
                db.execute("INSERT OR IGNORE INTO edges VALUES(?,?,?,?,'certified')",(uid(),a,b,kind))
        db.execute("INSERT INTO installed_fixtures VALUES(?)",(VERSION,))
    return True

def install_profiles(workspace,manifest,domains):
    if manifest.get("demo_version")!=VERSION:return
    known={d["id"] for d in domains}
    from .context import dump
    with workspace.db(True) as db:
        for profile in PROFILES:
            if set(profile["domains"]).issubset(known) and set(profile["datasets"]).issubset(manifest["tables"]):
                p=profile|{"tools":ALL_TOOLS,"mode":"multimodal_ontorank"}
                db.execute("INSERT OR IGNORE INTO profiles VALUES(?,?)",(p["id"],dump(p)))

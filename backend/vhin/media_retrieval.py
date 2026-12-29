"""Scoped document/page/element retrieval for physical document evidence.

Page BM25 is computed over visible source snippets only. Dense page evidence is
max-pooled from compatible constituent embeddings; no additional remote model
or query-specific metadata is necessary. Page leaders compete in the same RRF
as direct elements. A soft novelty discount avoids redundant citations.
"""
from collections import defaultdict
import json
import math

RRF_K = 60


def _fts_ranks(db, name, items, match):
    # Table names below are fixed internal constants; query and content are bound.
    db.execute(f"CREATE VIRTUAL TABLE temp.{name} USING fts5(id UNINDEXED, content, tokenize='unicode61 remove_diacritics 2')")
    db.executemany(f"INSERT INTO temp.{name}(id,content) VALUES(?,?)", items)
    return {int(row["id"]): rank for rank,row in enumerate(
        db.execute(f"SELECT id FROM temp.{name} WHERE {name} MATCH ? ORDER BY bm25({name}),id", (match,)),1)}


def page_evidence(db, eligible, match, lexical, dense, normalizer, limit):
    """Return (page leaders, physical item→page keys, score provenance).

    A page candidate must have its own lexical or dense evidence. Document
    relevance is a bounded prior, never a permission or a hard document filter.
    Select a real element with a direct match rather than fabricating a document
    citation. A learned multi-page snippet has no unique page and is not grouped.
    """
    snippet_ids = [i for i,x in eligible.items() if x["kind"]=="snippet" and x["source_kind"]=="extracted" and x["status"]=="learned"]
    if not snippet_ids:
        return [],{},{}
    by_item=defaultdict(list)
    for row in db.execute("""
        SELECT ie.item_id,e.document_id,e.page_num,e.raw_text,e.table_markdown,e.summary,
               e.element_type,d.filename
        FROM item_evidence ie JOIN evidence e ON ie.evidence_id=e.id
        JOIN documents d ON d.id=e.document_id
        WHERE ie.item_id IN (SELECT value FROM json_each(?))
          AND d.status='ready' AND d.mime IN ('application/pdf','image/png','image/jpeg')
          AND e.element_type<>'page_image' AND e.page_width>0 AND e.page_height>0 AND e.page_num>=1
          AND length(e.page_image_path)>0
        ORDER BY e.document_id,e.page_num,ie.item_id,e.id
    """,(json.dumps(snippet_ids),)):
        by_item[row["item_id"]].append(row)
    grouped=defaultdict(list); item_pages={}
    for ident, rows in by_item.items():
        keys={(r["document_id"],r["page_num"]) for r in rows}
        if len(keys)!=1:
            continue
        page=next(iter(keys))
        item_pages[ident]=page
        grouped[page].extend(rows)
    if not grouped:
        return [],{},{}
    pages=sorted(grouped); page_ids={p:i for i,p in enumerate(pages,1)}
    doc_ids={d:i for i,d in enumerate(sorted({p[0] for p in pages}),1)}
    contents={}; docs=defaultdict(list)
    for page,rows in grouped.items():
        parts=[]
        for r in rows:
            # Same modality representation as the item index; omit repeated
            # filenames and generated snippet titles from the page text.
            parts.append(" ".join(x for x in (r["raw_text"],((r["table_markdown"] or "")+" "+(r["summary"] or ""))[:6000]) if x))
        body=" ".join(dict.fromkeys(x for x in parts if x.strip()))
        body=normalizer(body)
        title=normalizer(f"{rows[0]['filename']} page {page[1]}")
        contents[page_ids[page]]=title+" "+body
        docs[doc_ids[page[0]]].append(body)
    page_lex=_fts_ranks(db,"scoped_media_pages",contents.items(),match)
    doc_lex=_fts_ranks(db,"scoped_media_documents",
        [(ident," ".join(parts)) for ident,parts in sorted(docs.items())],match)
    dense_pages={}
    item_scores=defaultdict(float)
    for values in (lexical,dense):
        for rank,(ident,_) in enumerate(values,1):
            if ident in item_pages:
                item_scores[ident]+=1/(RRF_K+rank)
    for ident,score in dense:
        if ident in item_pages:
            p=page_ids[item_pages[ident]]
            dense_pages[p]=max(dense_pages.get(p,-math.inf),score)
    page_dense={p:rank for rank,(p,_) in enumerate(sorted(dense_pages.items(),key=lambda x:(-x[1],x[0])),1)}
    doc_dense={}
    for p,score in dense_pages.items():
        doc=doc_ids[pages[p-1][0]]
        doc_dense[doc]=max(doc_dense.get(doc,-math.inf),score)
    doc_semantic_rank={d:i for i,(d,_) in enumerate(sorted(doc_dense.items(),key=lambda x:(-x[1],x[0])),1)}
    members=defaultdict(list)
    for ident,page in item_pages.items():
        if item_scores[ident]:
            members[page_ids[page]].append(ident)
    def rrf(rank):
        return 1/(RRF_K+rank) if rank else 0.
    page_scores={}
    for p in set(page_lex)|set(page_dense):
        if not members[p]:
            continue  # No element-level evidence to cite.
        doc=doc_ids[pages[p-1][0]]
        direct=rrf(page_lex.get(p))+rrf(page_dense.get(p))
        prior=rrf(doc_lex.get(doc))+rrf(doc_semantic_rank.get(doc))
        page_scores[p]=direct+.25*prior
    leaders=[];details={}
    order=sorted(page_scores,key=lambda p:(-page_scores[p],p))
    for rank,p in enumerate(order[:limit],1):
        ident=min(members[p],key=lambda i:(-item_scores[i],i))
        doc=doc_ids[pages[p-1][0]]
        leaders.append((ident,page_scores[p]))
        details[ident]={"page_rank":rank,"page_lexical_rank":page_lex.get(p),
                        "page_dense_rank":page_dense.get(p),"document_lexical_rank":doc_lex.get(doc),
                        "document_dense_rank":doc_semantic_rank.get(doc),"page_context_score":page_scores[p]}
    return leaders,item_pages,details


def diversify_physical_pages(ranked, scores, item_pages, direct, top_k, *, unique_first=False):
    """Discount repeated page context, preserving all non-document slots.

    This is source diversification, not a forced unique-page filter. Two strong
    findings on one page may both rank above a weak finding elsewhere. Governed
    definitions, as well as isolated graph expansion, keep their original slots.
    """
    # Only permute truly direct physical evidence; authority resolutions retain
    # their position. Do not mix curated contributors with document snippets.
    positions=[i for i,x in enumerate(ranked) if x in item_pages and x in direct]
    available=[ranked[i] for i in positions]
    original_position={ident:i for i,ident in enumerate(available)}
    seen=defaultdict(int); result=list(ranked); details={}
    for pos in positions:
        if pos>=top_k:
            break
        ident=min(available,key=lambda i:(int(unique_first and seen[item_pages[i]]>0),-scores[i]/math.sqrt(1+seen[item_pages[i]]), original_position[i]))
        discount=math.sqrt(1+seen[item_pages[ident]])
        details[ident]={"same_page_preceding":seen[item_pages[ident]],"page_selection_score":scores[ident]/discount}
        result[pos]=ident;seen[item_pages[ident]]+=1;available.remove(ident)
    # Preserve the full candidate set, even after selection for the top-k.
    for pos,ident in zip((p for p in positions if p>=top_k),available):
        result[pos]=ident
    return result,details

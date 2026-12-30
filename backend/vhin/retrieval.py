"""Independent representation and ranking switches used by API and evaluation."""
from collections import defaultdict
import hashlib
import re
import time
import numpy as np

from .documents import STRATEGIES, normalize, representation
from .visual_retrieval import matrix, maxsim, asset_path, digest, save_visual

RANKERS = ('bm25', 'dense', 'rrf')
RRF_K = 60


def rrf(*streams):
    scores = defaultdict(float)
    for stream in streams:
        for rank, (ident, _) in enumerate(stream,1):
            scores[ident] += 1 / (RRF_K + rank)
    return sorted(scores.items(), key=lambda pair:(-pair[1],pair[0]))


def bm25(db, values, query):
    # Same corpus statistics for each strategy and selected source set. Scoped
    # FTS avoids hidden documents influencing the ranking. Actual content comes
    # from the persisted lexical index, never filenames or synthetic titles.
    terms = list(dict.fromkeys(re.findall(r'[^\W_]+',normalize(query))))[:64]
    if not terms or not values:
        return []
    db.execute("CREATE VIRTUAL TABLE temp.query_fts USING fts5(id UNINDEXED,content,tokenize='unicode61 remove_diacritics 2')")
    db.executemany("INSERT INTO query_fts VALUES(?,?)",values)
    match = ' OR '.join('"'+term+'"' for term in terms)
    try:
        return [(r[0],-float(r[1])) for r in db.execute('SELECT id,bm25(query_fts) FROM query_fts WHERE query_fts MATCH ? ORDER BY bm25(query_fts),id',(match,))]
    finally:
        db.execute('DROP TABLE query_fts')


def cosine(q, vector):
    return float(q @ vector / (np.linalg.norm(q)*np.linalg.norm(vector)))


def coverage(store, strategy, ranker, model, document_ids=None):
    """Stored index coverage only, not a model/checkpoint or pixel-integrity probe."""
    scope=store.active_ids() if document_ids is None else document_ids
    candidates=store.eligible(scope)
    counts={ident:{"document_id":ident,"filename":store.document(ident)["filename"],"eligible":0,"indexed":0} for ident in scope}
    if ranker=="bm25":
        with store.connect() as db:
            stored={r[0] for r in db.execute("SELECT evidence_id FROM lexical WHERE strategy=?",(strategy,))}
    else:
        stored=store.existing_vectors(strategy,model) if model else set()
    for ident,e in candidates.items():
        if (e["element_type"]=="page_image")!=(strategy=="native"):continue
        if strategy!="native" and not representation(e,strategy):continue
        counts[e["document_id"]]["eligible"]+=1
        counts[e["document_id"]]["indexed"]+=int(ident in stored)
    rows=list(counts.values())
    eligible=sum(r["eligible"] for r in rows);indexed=sum(r["indexed"] for r in rows)
    return {"strategy":strategy,"ranker":ranker,"model":model,"eligible":eligible,"indexed":indexed,
            "missing":eligible-indexed if model or ranker=="bm25" else None,"documents":rows}


def index(store, strategy, model, encode, *, root=None, document_ids=None, cache=None, rebuild=False):
    """Explicit, resumable indexing. A failed model call is not a fallback."""
    if strategy not in STRATEGIES or not model:
        raise ValueError('Choose a configured model and retrieval strategy')
    start = time.perf_counter()
    candidates = store.eligible(document_ids)
    done = store.existing_vectors(strategy,model)
    native_hashes={}
    if strategy=='native':
        with store.connect() as db:
            native_hashes={r[0]:r[1] for r in db.execute('SELECT evidence_id,asset_sha FROM visual_embeddings WHERE model=?',(model,))}
    if rebuild:
        # Never legitimize modified page pixels by rebuilding their index.
        if strategy=="native":
            for ident,e in candidates.items():
                if ident in native_hashes and e["element_type"]=="page_image":
                    if digest(asset_path(root,e["page_image_path"]))!=native_hashes[ident]:
                        raise ValueError("Indexed page pixels changed. Restore the original page before rebuilding.")
        store.reset_vectors(strategy,model,candidates)
        done=set()
    count=0; encoded=0
    for ident,e in candidates.items():
        if strategy=='native':
            if e['element_type']!='page_image':
                continue
            path=asset_path(root,e['page_image_path'])
            sha=digest(path)
            if ident in done:
                if native_hashes[ident]!=sha:
                    raise ValueError('Page image no longer matches its indexed source. Restore the original page before rebuilding.')
                count+=1; continue
            vector=encode(path)
            if digest(path)!=sha:
                raise RuntimeError('Original page changed during indexing')
            save_visual(store,ident,model,sha,vector)
        else:
            if e['element_type']=='page_image':
                continue
            text=representation(e,strategy)
            if not text:
                continue
            if ident in done:
                count+=1; continue
            key=(model,hashlib.sha256(text.encode()).hexdigest())
            if cache is not None and key in cache:
                vector=cache[key]
            else:
                vector=encode(text)
                if cache is not None:
                    cache[key]=vector
            store.save_embedding(ident,strategy,model,vector)
        count+=1; encoded+=1
    with store.connect() as db:
        if strategy=='native':
            vector_bytes=sum(r[1] for r in db.execute('SELECT evidence_id,length(vectors) FROM visual_embeddings WHERE model=?',(model,)) if r[0] in candidates)
        else:
            vector_bytes=sum(r[1] for r in db.execute('SELECT evidence_id,length(vector) FROM embeddings WHERE strategy=? AND model=?',(strategy,model)) if r[0] in candidates)
        lexical_bytes=sum(r[1] for r in db.execute('SELECT evidence_id,length(CAST(content AS BLOB)) FROM lexical WHERE strategy=?',(strategy,)) if r[0] in candidates)
    return {'strategy':strategy,'model':model,'indexed':count,'new_vectors':encoded,'rebuilt':rebuild,'vector_bytes':vector_bytes,'lexical_bytes':lexical_bytes,
            'index_seconds':round(time.perf_counter()-start,4),**store.storage()}


def search(store, query, strategy='structure', ranker='bm25', top_k=5, *,
           page_aware=False, document_ids=None, query_vector=None, model=None, root=None):
    start=time.perf_counter()
    if strategy not in STRATEGIES or ranker not in (*RANKERS,'maxsim') or not query.strip() or len(query)>2000 or not 1<=top_k<=50:
        raise ValueError('Invalid retrieval request')
    if (strategy=='native') != (ranker=='maxsim'):
        raise ValueError('Native visual retrieval requires MaxSim; text uses BM25, dense or RRF')
    if strategy=='native' and root is None:
        raise ValueError('Native retrieval requires the original page assets')
    if strategy=='native' and page_aware:
        raise ValueError('Native retrieval already ranks pages')
    eligible=store.eligible(document_ids)
    eligible={i:e for i,e in eligible.items() if (e['element_type']=='page_image')==(strategy=='native')}
    if strategy!='native':
        eligible={i:e for i,e in eligible.items() if representation(e,strategy)}
    versions=defaultdict(dict)
    for e in eligible.values():
        versions[e["sha256"]][e["document_id"]]=(e["filename"],e["processing_strategy"])
    for items in versions.values():
        if len(items)>1:
            name=next(iter(items.values()))[0]
            methods=", ".join(sorted(v[1] for v in items.values()))
            raise ValueError(f"Multiple processing versions of {name} ({methods}). Select one version per source for retrieval.")
    lexical=[]; dense=[]; coverage=0
    with store.connect() as db:
        if ranker in ('bm25','rrf'):
            values=[(r[0],r[1]) for r in db.execute('SELECT evidence_id,content FROM lexical WHERE strategy=?',(strategy,)) if r[0] in eligible]
            lexical=bm25(db,values,query)
        if ranker in ('dense','rrf','maxsim'):
            if not model or query_vector is None:
                raise ValueError('Requested model is not configured; choose BM25 explicitly or configure and index the model')
            if ranker=='maxsim':
                q=matrix(query_vector)
                rows=db.execute('SELECT * FROM visual_embeddings WHERE model=?',(model,))
                for r in rows:
                    if r['evidence_id'] not in eligible:continue
                    path=asset_path(root,eligible[r['evidence_id']]['page_image_path'])
                    if digest(path)!=r['asset_sha']:
                        raise ValueError('Native page image changed after indexing. Restore the original page before rebuilding.')
                    vec=np.frombuffer(r['vectors'],dtype='<f2').reshape(r['tokens'],r['dim'])
                    dense.append((r['evidence_id'],maxsim(q,vec)))
            else:
                q=np.asarray(query_vector,dtype=np.float32)
                if q.ndim!=1 or not np.isfinite(q).all() or not np.linalg.norm(q):
                    raise ValueError('Invalid query embedding')
                for r in db.execute('SELECT * FROM embeddings WHERE strategy=? AND model=?',(strategy,model)):
                    if r['evidence_id'] not in eligible:continue
                    vec=np.frombuffer(r['vector'],dtype='<f4')
                    if len(vec)!=len(q) or not np.isfinite(vec).all() or not np.linalg.norm(vec):
                        raise ValueError('Incompatible stored vector; rebuild the index')
                    dense.append((r['evidence_id'],cosine(q,vec)))
            coverage=len(dense)
            if coverage!=len(eligible):
                raise ValueError(f'Incomplete {strategy} index ({coverage}/{len(eligible)}). Build the requested index first.')
            dense.sort(key=lambda x:(-x[1],x[0]))
        ranked=lexical if ranker=='bm25' else dense if ranker in ('dense','maxsim') else rrf(lexical,dense)
        if page_aware and strategy!='native':
            # Page-level retrieval is an explicit experimental factor. Aggregate
            # the very same representation; max-pool constituent dense scores.
            page_members=defaultdict(list)
            for i,e in eligible.items():
                if e['page_num'] is not None:
                    page_members[(e['document_id'],e['page_num'])].append(i)
            leaders={}; page_text=[]; page_dense=[]
            dr=dict(dense); direct_rank={i:n for n,(i,_) in enumerate(ranked)}
            for members in page_members.values():
                leader=min(members,key=lambda i:(direct_rank.get(i,float('inf')),i))
                leaders[leader]=members
                text='\n'.join(representation(eligible[i],strategy) for i in members)
                page_text.append((leader,normalize(text)))
                scores=[dr[i] for i in members if i in dr]
                if scores:page_dense.append((leader,max(scores)))
            page_dense.sort(key=lambda x:(-x[1],x[0]))
            pl=bm25(db,page_text,query) if ranker in ('bm25','rrf') else []
            page_rank=pl if ranker=='bm25' else page_dense if ranker=='dense' else rrf(pl,page_dense)
            # Unpaginated parsed evidence is not assigned fictitious pages.
            if page_members:
                ranked=rrf(ranked,page_rank)
                seen=set(); unique=[]
                for i,score in ranked:
                    e=eligible[i]; key=(e['document_id'],e['page_num']) if e['page_num'] is not None else (i,None)
                    if key not in seen:
                        unique.append((i,score));seen.add(key)
                ranked=unique
    results=[eligible[i]|{'score':score,'rank':rank} for rank,(i,score) in enumerate(ranked[:top_k],1)]
    return {'results':results,'strategy':strategy,'ranker':ranker,'page_aware':page_aware,
            'model':model if ranker!='bm25' else None,'candidate_count':len(eligible),'vector_coverage':coverage,
            'query_ms':round((time.perf_counter()-start)*1000,3)}

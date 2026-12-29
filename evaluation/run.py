"""Shared evidence ranking metrics (not answer metrics)."""
import math

def score(ranked, relevant, k=5):
    hits = [int(i in relevant) for i in ranked[:k]]
    dcg = sum(hit/math.log2(i+2) for i,hit in enumerate(hits))
    ideal = sum(1/math.log2(i+2) for i in range(min(k,len(relevant))))
    return {"recall_at_5":sum(hits)/len(relevant),"mrr_at_5":next((1/(i+1) for i,hit in enumerate(hits) if hit),0),"ndcg_at_5":dcg/ideal,"hit_at_1":hits[0] if hits else 0}

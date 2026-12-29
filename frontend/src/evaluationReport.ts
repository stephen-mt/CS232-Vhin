// Imported reports are data, not proof a benchmark ran. Reject malformed
// reports and impossible measurements rather than render misleading scores.
const rates=['recall_at_5','page_recall_at_5','mrr_at_5','page_mrr_at_5','ndcg_at_5','hit_at_1','page_hit_at_1','all_pages_at_5','strict_answer_match_rate','mean_citation_recall','all_evidence_cited_rate']
function record(v:unknown):v is Record<string,any>{return !!v&&typeof v==='object'&&!Array.isArray(v)}
function metrics(value:Record<string,any>){
 for(const k of rates)if(k in value&&value[k]!=null&&(!Number.isFinite(value[k])||value[k]<0||value[k]>1))throw Error('Invalid benchmark rate: '+k)
 for(const k of ['count','p50_ms','p95_ms','attempted','question_count'])if(k in value&&value[k]!=null&&(!Number.isFinite(value[k])||value[k]<0||(['count','attempted','question_count'].includes(k)&&!Number.isInteger(value[k]))))throw Error('Invalid benchmark measurement: '+k)
}
export function validateReport(value:unknown){
 if(!record(value)||value.schema_version!==2||!['TAT-QA','MMLongBench-Doc'].includes(value.benchmark))throw Error('Choose a schema v2 Vhin benchmark report.')
 metrics(value)
 for(const summary of [value.summary,value.native_visual?.summary]){
   if(summary==null)continue
   if(!record(summary))throw Error('Invalid benchmark summary.')
   for(const method of Object.values(summary)){if(!record(method))throw Error('Invalid method entry.');metrics(method)}
 }
 if(value.extraction!=null&&!record(value.extraction)&&!(Array.isArray(value.extraction)&&value.extraction.every(record)))throw Error('Invalid extraction measurements.')
 for(const k of ['indexing','native_visual','status'])if(value[k]!=null&&!record(value[k]))throw Error('Invalid report section: '+k)
 return value
}

// Runtime parser for the frozen TAT-QA artifacts and the full evaluation/tatqa.py output.
// Keep these records separate from the synthetic corpus; no scores are inferred by mode names.
export const modeLabels = {
 keyword_strict: 'Keyword strict',
 hybrid_text: 'Hybrid text',
 multimodal_hybrid: 'Multimodal hybrid',
 hybrid_authority: 'Hybrid authority',
 multimodal_ontorank: 'Multimodal OntoRank',
} as const
export type Mode = keyof typeof modeLabels
export const retrievalModes = Object.keys(modeLabels) as Mode[]
export const finalMode: Mode = 'multimodal_ontorank'
const final = finalMode
export const sourceLabels: Record<string,string> = {table:'Table', 'table-text':'Table + text', text:'Text'}
type Mapping = Record<string, unknown>
export type Manifest = {dataset:string;split:string;question_count:number;source_commit:string;source_git_blob:string;source_url:string;selection:string;table_uids:string[]}
export type Score = {recall_at_5:number;mrr_at_5:number;ndcg_at_5:number;hit_at_1:number;all_evidence_at_5:number;zero_hit_at_5:number;count:number;p50_ms:number;p95_ms:number;effective_modes:string[]}
export type ModeScore = Score & {by_source:Record<string,Score>}
export type Failure = {question_id:string;question?:string;answer_from:string;expected:string[];ranked_ids:string[];missing:string[]}
export type RetrievalReport = {
 source_git_blob:string;question_count:number;items:number;embedding_model:string|null;run_date?:string;model_dimension?:number;
 summary:Record<Mode,ModeScore>;failures:Failure[];full:number;zero:number;partial:number;
}
export type AgentRecord = {
 question_id:string; question:string; answer_from:string; expected:string[]; gold_answer:unknown; scale:string;
 status:'answered'|'error'; answer?:string; error?:string; cited_ids?:string[]; retrieved_ids?:string[];
 all_evidence_cited?:boolean; strict_answer_match?:boolean; citation_recall?:number; grounding_status?:string;
 latency_ms:number; trace?:unknown[]; post_run_content_review?:string; post_run_content_and_citation_match?:boolean
}
export type AgentReport = {
 attempted:number;answered:number;errors:number;mean_citation_recall:number;all_evidence_cited_rate:number;strict_answer_match_rate:number;answer_metric:string;
 records:AgentRecord[]; run_date?:string; model?:string; provider_http_429_count?:number; review_method?:string;
 post_run_content_matches?:number; post_run_content_and_citation_matches?:number; embedding_configured?:boolean;
}
const isObject = (v:unknown): v is Mapping => !!v && typeof v==='object' && !Array.isArray(v)
const strings = (v:unknown): v is string[] => Array.isArray(v) && v.every(x=>typeof x==='string')
const integer = (v:unknown): v is number => typeof v==='number' && Number.isInteger(v) && v>=0
const nonnegative = (v:unknown):v is number => typeof v==='number' && Number.isFinite(v) && v>=0
const ratio=(v:unknown):v is number=>nonnegative(v)&&v<=1
const optionalString=(v:unknown)=>v===undefined||typeof v==='string'
const hex=(v:unknown,length:number):v is string=>typeof v==='string'&&v.length===length&&/^[0-9a-f]+$/.test(v)
const closeRatio=(a:number,b:number)=>Math.abs(a-b)<=0.000051
const assert=(ok:unknown,message:string)=>{if(!ok)throw new Error(message)}
export function parseManifest(v:unknown):Manifest{
 assert(isObject(v),'Invalid TAT-QA manifest')
 const x=v as Mapping
 assert(x.dataset==='TAT-QA'&&x.split==='test_gold'&&integer(x.question_count)&&x.question_count>0&&hex(x.source_commit,40)&&hex(x.source_git_blob,40)&&typeof x.source_url==='string'&&typeof x.selection==='string'&&strings(x.table_uids)&&x.table_uids.length>0&&new Set(x.table_uids).size===x.table_uids.length,'Invalid frozen TAT-QA manifest')
 return x as unknown as Manifest
}
function checkIdentity(v:Mapping,manifest:Manifest){
 const nested=isObject(v.manifest)?v.manifest:null
 const blob=v.source_git_blob??nested?.source_git_blob
 assert(blob===manifest.source_git_blob,'Report does not match the frozen TAT-QA source')
 if(nested){
  assert(nested.question_count===manifest.question_count&&strings(nested.table_uids)&&nested.table_uids.length===manifest.table_uids.length&&nested.table_uids.every((x,i)=>x===manifest.table_uids[i]),'Report uses a different TAT-QA subset')
 }
}
function score(v:unknown,count?:number):Score{
 assert(isObject(v),'Invalid retrieval score')
 const x=v as Mapping
 for(const k of ['recall_at_5','mrr_at_5','ndcg_at_5','hit_at_1','all_evidence_at_5','zero_hit_at_5'])assert(ratio(x[k]),'Invalid '+k)
 assert(integer(x.count)&&x.count>0&&(count===undefined||x.count===count)&&nonnegative(x.p50_ms)&&nonnegative(x.p95_ms)&&x.p95_ms>=x.p50_ms&&strings(x.effective_modes)&&x.effective_modes.length>0,'Invalid retrieval count or latency')
 const s=x as unknown as Score
 assert(s.all_evidence_at_5+s.zero_hit_at_5<=1.0001,'Inconsistent evidence rates')
 return s
}
function failure(v:unknown):Failure{
 assert(isObject(v),'Invalid evidence record')
 const x=v as Mapping
 assert(typeof x.question_id==='string'&&optionalString(x.question)&&typeof x.answer_from==='string'&&x.answer_from in sourceLabels&&strings(x.expected)&&x.expected.length>0&&new Set(x.expected).size===x.expected.length&&strings(x.ranked_ids)&&x.ranked_ids.length<=5,'Invalid evidence record')
 const expected=x.expected as string[],ranked=x.ranked_ids as string[]
 const missing=expected.filter(id=>!ranked.includes(id))
 if(x.missing!==undefined)assert(strings(x.missing)&&x.missing.length===missing.length&&missing.every(id=>(x.missing as string[]).includes(id)),'Reported missing evidence disagrees with ranks')
 return {question_id:x.question_id as string,question:x.question as string|undefined,answer_from:x.answer_from as string,expected,ranked_ids:ranked,missing}
}
export function parseRetrieval(v:unknown,manifest:Manifest):RetrievalReport{
 assert(isObject(v),'Not a TAT-QA retrieval report')
 const x=v as Mapping
 checkIdentity(x,manifest)
 const count=x.question_count??(isObject(x.manifest)?x.manifest.question_count:undefined)
 assert(count===manifest.question_count&&integer(x.items)&&x.items>0&&(x.embedding_model===null||typeof x.embedding_model==='string')&&optionalString(x.run_date)&&(x.model_dimension===undefined||(integer(x.model_dimension)&&x.model_dimension>0)),'Invalid TAT-QA corpus or run metadata')
 assert(isObject(x.summary),'Report does not contain retrieval scores')
 const summary={} as Record<Mode,ModeScore>
 for(const m of retrievalModes){
  const raw=(x.summary as Mapping)[m],s=score(raw,manifest.question_count)
  assert(isObject(raw)&&isObject(raw.by_source),'Missing source-type breakdown')
  const by_source:Record<string,Score>={}
  for(const source of Object.keys(sourceLabels))by_source[source]=score((raw as Mapping).by_source&&((raw as Mapping).by_source as Mapping)[source])
  assert(Object.values(by_source).reduce((n,s)=>n+s.count,0)===manifest.question_count,'Source-type counts disagree with corpus')
  // A dense run may not silently be represented as a lexical fallback.
  if(x.embedding_model&&m!=='keyword_strict')assert(s.effective_modes.every(z=>z===m),'Dense report contains fallback, not the requested mode')
  summary[m]={...s,by_source}
 }
 let cases:Failure[]
 if(Array.isArray(x.records)){
  const rows=x.records.filter(r=>isObject(r)&&r.mode===final).map(failure)
  assert(rows.length===count&&new Set(rows.map(r=>r.question_id)).size===count,'Full report lacks one final-mode result per question')
  cases=rows.filter(r=>r.missing.length>0)
 }else{
  assert(Array.isArray(x.failed_queries),'Report lacks final-mode evidence failures')
  cases=(x.failed_queries as unknown[]).map(failure)
 }
 assert(cases.every(r=>r.missing.length>0)&&new Set(cases.map(r=>r.question_id)).size===cases.length&&cases.length<=manifest.question_count,'Invalid incomplete-evidence list')
 const zero=cases.filter(r=>r.missing.length===r.expected.length).length,partial=cases.length-zero,full=manifest.question_count-cases.length
 assert(closeRatio(summary[final].all_evidence_at_5,full/manifest.question_count)&&closeRatio(summary[final].zero_hit_at_5,zero/manifest.question_count),'Failure records disagree with reported evidence rates')
 return {source_git_blob:manifest.source_git_blob,question_count:manifest.question_count,items:x.items as number,embedding_model:x.embedding_model as string|null,run_date:x.run_date as string|undefined,model_dimension:x.model_dimension as number|undefined,summary,failures:cases,full,zero,partial}
}
export function comparable(a:RetrievalReport,b:RetrievalReport){
 return a.source_git_blob===b.source_git_blob&&a.question_count===b.question_count&&a.items===b.items&&!!a.embedding_model!==!!b.embedding_model&&retrievalModes.every(m=>Object.keys(sourceLabels).every(k=>a.summary[m].by_source[k].count===b.summary[m].by_source[k].count))
}
export function parseAgent(v:unknown,manifest:Manifest):AgentReport{
 assert(isObject(v),'Not a TAT-QA agent report')
 const x=v as Mapping
 checkIdentity(x,manifest)
 assert(integer(x.attempted)&&x.attempted>0&&x.attempted<=manifest.question_count&&Array.isArray(x.records)&&x.records.length===x.attempted&&isObject(x.status_counts)&&typeof x.answer_metric==='string'&&optionalString(x.model)&&optionalString(x.run_date)&&optionalString(x.review_method),'Invalid agent report metadata')
 const records=(x.records as unknown[]).map(v=>{
  assert(isObject(v),'Invalid agent case')
  const r=v as Mapping
  assert(typeof r.question_id==='string'&&typeof r.question==='string'&&typeof r.answer_from==='string'&&r.answer_from in sourceLabels&&strings(r.expected)&&r.expected.length>0&&typeof r.scale==='string'&&nonnegative(r.latency_ms)&&(r.status==='answered'||r.status==='error'),'Invalid agent case')
  if(r.status==='answered')assert(typeof r.answer==='string'&&strings(r.cited_ids)&&strings(r.retrieved_ids)&&typeof r.all_evidence_cited==='boolean'&&typeof r.strict_answer_match==='boolean'&&ratio(r.citation_recall),'Invalid answered case')
  else assert(typeof r.error==='string','Missing agent error detail')
  assert(r.trace===undefined||Array.isArray(r.trace),'Invalid tool trace')
  return r as unknown as AgentRecord
 })
 assert(new Set(records.map(r=>r.question_id)).size===records.length,'Duplicate agent questions')
 const answered=records.filter(r=>r.status==='answered').length,errors=records.length-answered
 const status=x.status_counts as Mapping
 assert((status.answered??0)===answered&&(status.error??0)===errors,'Agent status counts disagree with cases')
 assert(ratio(x.mean_citation_recall)&&ratio(x.all_evidence_cited_rate)&&ratio(x.strict_answer_match_rate),'Invalid agent score')
 assert(closeRatio(x.all_evidence_cited_rate as number,records.filter(r=>r.all_evidence_cited).length/records.length)&&closeRatio(x.strict_answer_match_rate as number,records.filter(r=>r.strict_answer_match).length/records.length),'Agent scores disagree with cases')
 for(const k of ['provider_http_429_count','post_run_content_matches','post_run_content_and_citation_matches'])assert(x[k]===undefined||(integer(x[k])&&(x[k] as number)<=records.length),'Invalid pilot annotation')
 if(x.post_run_content_matches!==undefined)assert(x.post_run_content_matches===records.filter(r=>r.post_run_content_review==='match').length,'Review count disagrees with annotations')
 if(x.post_run_content_and_citation_matches!==undefined)assert(x.post_run_content_and_citation_matches===records.filter(r=>r.post_run_content_and_citation_match===true).length,'Review/citation count disagrees with annotations')
 const health=x.health,providers=isObject(health)&&isObject(health.providers)?health.providers:undefined
 return {attempted:records.length,answered,errors,mean_citation_recall:x.mean_citation_recall as number,all_evidence_cited_rate:x.all_evidence_cited_rate as number,strict_answer_match_rate:x.strict_answer_match_rate as number,
 answer_metric:x.answer_metric as string,records,run_date:x.run_date as string|undefined,model:x.model as string|undefined,review_method:x.review_method as string|undefined,provider_http_429_count:x.provider_http_429_count as number|undefined,post_run_content_matches:x.post_run_content_matches as number|undefined,post_run_content_and_citation_matches:x.post_run_content_and_citation_matches as number|undefined,embedding_configured:typeof providers?.embedding==='boolean'?providers.embedding:undefined}
}

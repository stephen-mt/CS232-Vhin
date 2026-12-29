import { useState } from 'react'
import { Download, Upload } from 'lucide-react'
import manifest from '../../evaluation/multimedia_manifest.json'
import baseline from '../../evaluation/multimedia_baseline.json'
import { ErrorMessage } from './ui'
import { Select } from './Select'

const keys = ['A', 'B', 'C', 'D', 'D_ontorank'] as const
type Condition = typeof keys[number]
const names: Record<Condition,string> = { A: 'Raw text', B: 'Text + tables', C: 'Text + vision', D: 'Text + tables + vision', D_ontorank: 'D + OntoRank' }
const modalities = ['text', 'table', 'chart', 'figure', 'layout'] as const
type Metric = { count:number; page_recall_at_5:number; all_pages_at_5:number; page_hit_at_1:number; page_mrr_at_5:number; p50_ms:number }
type Summary = Metric & { by_modality:Record<string,Metric|null>; multi_page:Metric|null }
type Row = { page_recall_at_5:number } & { question_id:string; question:string; document:string; pages:number[]; modalities:string[]; condition:Condition; ranked:{id:string;document:string;page:number;kind:string;bbox:number[]}[]; missing_pages:number[] }
type Extraction = { kinds?:Record<string,number>;document:string; pages:number; pages_with_evidence:number; evidence_items:number; crops:number; crop_pixel_match:number|null; provenance_verification?:string; geometry_valid:number; tables_with_structure:number; vision_enriched:number; error?:string|null }
type Region = { id:string;document:string;page:number;best_iou:number;region_match_at_50:boolean;labels:string[];labels_raw:number|null;labels_table:number|null;labels_vision:number|null;table_rows:string[][];structured_rows_matched:number|null }
const nativeKeys = ['pixels','text','fusion'] as const
type NativeCondition = typeof nativeKeys[number]
const nativeNames: Record<NativeCondition,string> = {pixels:'Native pixels',text:'Text / page context',fusion:'Text + native pixels'}
type NativeRow = Omit<Row,'condition'> & {condition:NativeCondition}
type NativeReport = {status:string;reason?:string;model?:string;indexed_pages?:number;expected_pages?:number;index_seconds?:number;text_representation?:string|null;text_embedding_model?:string|null;summary:Partial<Record<NativeCondition,Summary>>;records:NativeRow[];limitations?:string[]}
type Report = { native_visual?:NativeReport;ranking_version?:string; ranking_comparison?:{legacy_same_extraction:Record<Condition,Summary|null>;records:Row[]}; schema_version:number; manifest:typeof manifest; embedding_model:string|null; vision_model:string|null; status:Record<Condition,{status:string;reason?:string;candidate_count?:number;effective_modes?:string[]}>; summary:Record<Condition,Summary|null>; records:Row[]; extraction:Extraction[]; regions:Region[]; limitations:string[] }
const pct = (n:number|null|undefined) => n == null ? '—' : (n*100).toFixed(1)+'%'
const doc = (name:string) => name === 'PG_2020.03.09_US-Germany_FINAL.pdf' ? 'Pew: US–Germany' : name.startsWith('GPL-') ? 'Graduate studies brochure' : name.startsWith('e79deb') ? 'Florida health strategic plan' : name.startsWith('afe620') ? 'Financial report' : name
function finite(n:unknown,lo=0,hi=1):n is number { return typeof n==='number' && Number.isFinite(n) && n>=lo && n<=hi }
function validateMetric(m:unknown, count?:number):m is Metric {
 if(!m || typeof m!=='object')return false
 const x=m as Metric
 return Number.isInteger(x.count)&&x.count>0&&(count===undefined||x.count===count)&&finite(x.page_recall_at_5)&&finite(x.all_pages_at_5)&&finite(x.page_hit_at_1)&&finite(x.page_mrr_at_5)&&finite(x.p50_ms,0,1e9)
}
function parse(raw:unknown):Report {
 if(!raw || typeof raw!=='object')throw new Error('Expected multimedia evaluation JSON.')
 const r=raw as Report
 if(r.schema_version!==1 || r.manifest?.source_commit!==manifest.source_commit ||
    r.manifest?.samples_sha256!==manifest.samples_sha256 ||
    JSON.stringify(r.manifest?.question_indices)!==JSON.stringify(manifest.question_indices) ||
    JSON.stringify(r.manifest?.documents)!==JSON.stringify(manifest.documents) ||
    !Array.isArray(r.records)||!Array.isArray(r.extraction)||!Array.isArray(r.regions)||!Array.isArray(r.limitations))
    throw new Error('The report must use the frozen multimedia manifest.')
 const n=manifest.question_count
 if(r.extraction.length!==manifest.documents.length || !r.extraction.every((e,i)=>e.document===manifest.documents[i].filename&&e.pages===manifest.documents[i].pages&&finite(e.pages_with_evidence,0,e.pages)&&finite(e.evidence_items,0,1500)&&(e.crop_pixel_match===null&&e.provenance_verification==='metadata_only'||finite(e.crop_pixel_match,0,e.crops))&&finite(e.geometry_valid,0,e.evidence_items)&&finite(e.vision_enriched,0,e.evidence_items)&&finite(e.tables_with_structure,0,e.evidence_items)))throw new Error('Invalid extraction diagnostics.')
 let numRows=0, candidates:number|undefined
 for(const k of keys){
  const s=r.status?.[k], m=r.summary?.[k],rows=r.records.filter(x=>x.condition===k)
  if(!s||!['measured','not_run'].includes(s.status))throw new Error('Invalid condition status.')
  if(s.status==='not_run'){if(m!==null||rows.length||typeof s.reason!=='string')throw new Error('Unmeasured conditions cannot contain scores.');continue}
  if(!validateMetric(m,n)||!m.by_modality||!modalities.every(x=>m.by_modality[x]===null||validateMetric(m.by_modality[x]))||rows.length!==n||
     new Set(rows.map(x=>x.question_id)).size!==n||!rows.every(x=>manifest.question_indices.includes(Number(x.question_id))&&typeof x.question==='string'&&typeof x.document==='string'&&Array.isArray(x.pages)&&x.pages.length>0&&Array.isArray(x.modalities)&&Array.isArray(x.ranked)&&x.ranked.length<=5&&x.ranked.every(y=>typeof y.document==='string'&&Number.isInteger(y.page)&&typeof y.kind==='string')&&Array.isArray(x.missing_pages)&&finite(x.page_recall_at_5)))throw new Error('Invalid scores or incomplete question coverage.')
  if(!Number.isInteger(s.candidate_count)||Number(s.candidate_count)<=0||(candidates!==undefined&&candidates!==s.candidate_count))throw new Error('Candidate count differs between measured conditions.')
  candidates=s.candidate_count;numRows+=rows.length
 }
 if(numRows!==r.records.length||(r.extraction.some(e=>e.evidence_items>(e.kinds?.page_image||0))&&(r.status.A.status!=='measured'||r.status.B.status!=='measured')))throw new Error('Incomplete ablation.')
 if(r.ranking_comparison){
  const old=r.ranking_comparison
  if(r.ranking_version!=='document_page_element_v1'||!Array.isArray(old.records)||old.records.length!==r.records.length||
     !keys.every(k=>r.summary[k]===null?old.legacy_same_extraction?.[k]===null:validateMetric(old.legacy_same_extraction?.[k],n)))throw new Error('Invalid paired ranking comparison.')
  for(const k of keys){
   const newRows=r.records.filter(x=>x.condition===k),oldRows=old.records.filter(x=>x.condition===k)
   if(oldRows.length!==newRows.length||new Set(oldRows.map(x=>x.question_id)).size!==oldRows.length||
       !oldRows.every(x=>newRows.some(y=>y.question_id===x.question_id)&&finite(x.page_recall_at_5)))throw new Error('Incomplete paired question coverage.')
  }
 }
 if(r.native_visual){
  const v=r.native_visual
  if(!Array.isArray(v.records)||!v.summary||!['measured','not_run'].includes(v.status))throw new Error('Invalid native visual report.')
  if(v.status==='not_run'){if(v.records.length||Object.keys(v.summary).length||typeof v.reason!=='string')throw new Error('Unmeasured native run contains scores.')}
  else {
   const pages=manifest.documents.reduce((n,d)=>n+d.pages,0)
   const measured=nativeKeys.filter(k=>v.summary[k]!==undefined)
   if(typeof v.model!=='string'||!v.model||v.expected_pages!==pages||v.indexed_pages!==pages||
      !measured.includes('pixels')||measured.includes('text')!==measured.includes('fusion')||v.records.length!==n*measured.length)
      throw new Error('Native experiment lacks full page or condition coverage.')
   for(const k of measured){
    const rows=v.records.filter(x=>x.condition===k),m=v.summary[k]
    if(!validateMetric(m,n)||!m.by_modality||!modalities.every(x=>m.by_modality[x]===null||validateMetric(m.by_modality[x]))||
      rows.length!==n||new Set(rows.map(x=>x.question_id)).size!==n||
      !rows.every(x=>manifest.question_indices.includes(Number(x.question_id))&&typeof x.question==='string'&&Array.isArray(x.pages)&&Array.isArray(x.modalities)&&Array.isArray(x.ranked)&&x.ranked.length<=5&&x.ranked.every(y=>typeof y.document==='string'&&Number.isInteger(y.page)&&typeof y.kind==='string')&&Array.isArray(x.missing_pages)&&finite(x.page_recall_at_5)))
      throw new Error('Invalid native visual scores.')
   }
  }
 }
 if(!r.regions.every(x=>typeof x.id==='string'&&typeof x.document==='string'&&finite(x.best_iou)&&Array.isArray(x.labels)&&Array.isArray(x.table_rows)))throw new Error('Invalid region diagnostics.')
 return r
}
export default function MultimediaEvaluation(){
 const [report,setReport]=useState<Report|null>(null),[error,setError]=useState(''),[fileName,setFileName]=useState(''),[variant,setVariant]=useState<Condition>('B'),[type,setType]=useState('all'),[misses,setMisses]=useState(false)
 const native=report?.native_visual
 const nativeOnly=!!native&&!!report&&!keys.some(k=>report.status[k].status==="measured")
 const [nativeVariant,setNativeVariant]=useState<NativeCondition>('pixels')
 const nativeRows=native?.records.filter(r=>r.condition===nativeVariant&&(!misses||r.missing_pages.length>0)&&(type==='all'||r.modalities.includes(type)))||[]
 const rows=report?.records.filter(r=>r.condition===variant&&(type==='all'||r.modalities.includes(type))&&(!misses||r.missing_pages.length>0))||[]
 const pixelVerified=report?.extraction.every(e=>e.crop_pixel_match!==null)
 const pages=manifest.documents.reduce((n,d)=>n+d.pages,0)
 const total=(k:keyof Extraction)=>report?.extraction.reduce((n,r)=>n+Number(r[k]||0),0)
 async function load(file:File){setError('');try{if(file.size>10*1024*1024)throw new Error('Report exceeds 10 MiB.');const next=parse(JSON.parse(await file.text()));setReport(next);setFileName(file.name);setVariant(next.status.D.status==='measured'?'D':'B');setNativeVariant(next.native_visual?.summary.fusion?'fusion':'pixels')}catch(e){setError(e instanceof Error?e.message:'Invalid report.')}}
 function download(){if(!report)return;const url=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='multimedia-result.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
 return <div className="management benchmark-page"><div className="section-title"><div><h3>Multimedia document retrieval</h3><p className="muted">MMLongBench-Doc · whole-PDF subset · fixed evidence candidates</p></div><div className="row"><label className="primary upload"><Upload size={15}/> Import run<input type="file" accept=".json,application/json" onChange={e=>{const f=e.target.files?.[0];if(f)void load(f);e.target.value=''}}/></label>{report&&<button className="button-link" onClick={download}><Download size={15}/> Export run</button>}</div></div>
 <ErrorMessage message={error}/>
 <div className="benchmark-coverage multifunction-stats"><div className="panel"><small>Questions</small><h2>{manifest.question_count}</h2><span className="muted">Frozen source labels</span></div><div className="panel"><small>PDF pages</small><h2>{pages}</h2><span className="muted">{manifest.documents.length} complete documents</span></div><div className="panel"><small>{nativeOnly?'Native pages indexed':'Measured representations'}</small><h2>{nativeOnly?native?.indexed_pages??0:report?keys.slice(0,4).filter(k=>report.status[k].status==='measured').length:0}/{nativeOnly?pages:4}</h2><span className="muted">{report?fileName:'No measured report imported'}</span></div></div>
 {!nativeOnly&&<section className="panel"><h3>Representation ablation</h3><p className="muted">Same corpus and top five evidence elements; score against reference PDF pages. D vs D + OntoRank changes ranking only.</p><div className="table-scroll"><table className="benchmark-table"><thead><tr><th>Representation</th><th>Table</th><th>Vision</th><th>Page Recall@5</th><th>All pages@5</th><th>MRR@5</th><th>Status</th></tr></thead><tbody>{keys.map(k=><tr key={k}><td>{names[k]}</td><td>{['B','D','D_ontorank'].includes(k)?'Yes':'—'}</td><td>{['C','D','D_ontorank'].includes(k)?'Yes':'—'}</td><td>{pct(report?.summary[k]?.page_recall_at_5)}</td><td>{pct(report?.summary[k]?.all_pages_at_5)}</td><td>{pct(report?.summary[k]?.page_mrr_at_5)}</td><td>{report?.status[k].status==='measured'?'Measured':report?.status[k].reason||'Not run'}</td></tr>)}</tbody></table></div>{!report&&<p className="muted">Run the independent evaluator and import its JSON. No placeholder scores are shown.</p>}{report&&<p className="muted">Embedding: {report.embedding_model||'Lexical only'} · Vision: {report.vision_model||'Not recorded'}</p>}</section>}
 {native&&<section className="panel"><h3>Native visual retrieval</h3>{native.status!=='measured'?<p className="muted">Not measured: {native.reason}</p>:<>
 <p className="muted">{native.model} · {native.indexed_pages}/{native.expected_pages} original pages · {native.index_seconds}s indexing (cache may be reused)</p>
 <div className="table-scroll"><table className="benchmark-table"><thead><tr><th>Method</th><th>Page Recall@5</th><th>MRR@5</th><th>p50 incl. query</th>{modalities.map(m=><th key={m}>{m}</th>)}</tr></thead><tbody>{nativeKeys.map(k=><tr key={k}><td>{nativeNames[k]}</td><td>{pct(native.summary[k]?.page_recall_at_5)}</td><td>{pct(native.summary[k]?.page_mrr_at_5)}</td><td>{native.summary[k]?native.summary[k]!.p50_ms+' ms':'—'}</td>{modalities.map(m=><td key={m}>{pct(native.summary[k]?.by_modality[m]?.page_recall_at_5)}</td>)}</tr>)}</tbody></table></div>
 <p className="muted">Pixel-only retrieval uses no OCR or generated captions. Fusion joins the native and text ranks by physical page. {native.text_representation?'Text representation '+native.text_representation+'.':''}</p>
 <div className="row wrap benchmark-filters"><Select aria-label="Native visual method" value={nativeVariant} onChange={e=>setNativeVariant(e.target.value as NativeCondition)}>{nativeKeys.filter(k=>native.summary[k]).map(k=><option key={k} value={k}>{nativeNames[k]}</option>)}</Select><Select aria-label="Native visual evidence type" value={type} onChange={e=>setType(e.target.value)}><option value="all">All evidence types</option>{modalities.map(m=><option key={m}>{m}</option>)}</Select><label><input type="checkbox" checked={misses} onChange={e=>setMisses(e.target.checked)}/> Missing pages only</label></div>
 {nativeRows.map(r=><details key={r.question_id} className="benchmark-case"><summary><span>{r.question}</span><strong>{pct(r.page_recall_at_5)}</strong></summary><p>Reference: {doc(r.document)}, pages {r.pages.join(', ')}</p><p>Missing: {r.missing_pages.join(', ')||'None'}</p><ol>{r.ranked.map(y=><li key={y.id}>{doc(y.document)} · p. {y.page} · {y.kind}</li>)}</ol></details>)}
 <p className="muted">{native.limitations?.join(' ')}</p></>}</section>}
 {!nativeOnly&&<section className="panel"><h3>Ranking comparison</h3><p className="muted">The first run is archived. The paired legacy and page-aware scores use the same current extraction to isolate the ranking change.</p><div className="table-scroll"><table className="benchmark-table"><thead><tr><th>Representation</th><th>Initial run</th><th>Legacy, current extraction</th><th>Page-aware, current extraction</th></tr></thead><tbody>{keys.map(k=><tr key={k}><td>{names[k]}</td><td>{pct(baseline.summary[k].page_recall_at_5)}</td><td>{pct(report?.ranking_comparison?.legacy_same_extraction[k]?.page_recall_at_5)}</td><td>{report?.ranking_comparison?pct(report.summary[k]?.page_recall_at_5):'—'}</td></tr>)}</tbody></table></div><p className="muted">Initial run: {baseline.candidate_count.toLocaleString()} elements, {baseline.vision_enriched}/{baseline.vision_crops} vision-enriched regions. A different extraction is not a controlled ranking comparison.</p></section>}
 {report&&!nativeOnly&&<><section className="panel"><h3>Page Recall@5 by evidence type</h3><div className="table-scroll"><table className="benchmark-table"><thead><tr><th>Evidence type</th>{keys.map(k=><th key={k}>{names[k]}</th>)}</tr></thead><tbody>{modalities.map(m=><tr key={m}><td>{m}</td>{keys.map(k=><td key={k}>{pct(report.summary[k]?.by_modality[m]?.page_recall_at_5)}{report.summary[k]?.by_modality[m]&&<small className="muted"> (n={report.summary[k]!.by_modality[m]!.count})</small>}</td>)}</tr>)}</tbody></table></div><p className="muted">Groups overlap; one question can use several media types.</p></section>
 <section className="panel"><h3>Extraction and provenance</h3><div className="benchmark-coverage multifunction-stats"><div><strong>{total('pages_with_evidence')}/{pages}</strong><p className="muted">Pages represented</p></div><div><strong>{pixelVerified?total('crop_pixel_match')+'/'+total('crops'):'—'}</strong><p className="muted">{pixelVerified?'Crops match page pixels':'Pixel verification unavailable (cached metadata)'}</p></div><div><strong>{total('vision_enriched')}/{total('crops')}</strong><p className="muted">Vision-enriched crops</p></div></div><div className="table-scroll"><table className="benchmark-table"><thead><tr><th>Document</th><th>Elements</th><th>Valid geometry</th><th>Tables</th><th>Vision</th><th>Status</th></tr></thead><tbody>{report.extraction.map(e=><tr key={e.document}><td>{doc(e.document)}</td><td>{e.evidence_items}</td><td>{e.geometry_valid}/{e.evidence_items}</td><td>{e.tables_with_structure}</td><td>{e.vision_enriched}</td><td>{e.error||'Extracted'}</td></tr>)}</tbody></table></div></section>
 <section className="panel"><h3>Reference regions (diagnostic)</h3><div className="table-scroll"><table className="benchmark-table"><thead><tr><th>Region</th><th>Page</th><th>Best IoU</th><th>Raw labels</th><th>Table labels</th><th>Vision labels</th><th>Table rows</th></tr></thead><tbody>{report.regions.map(r=><tr key={r.id}><td>{r.id}</td><td>{r.page}</td><td>{pct(r.best_iou)}</td>{[r.labels_raw,r.labels_table,r.labels_vision].map((v,i)=><td key={i}>{v===null?'—':v+'/'+r.labels.length}</td>)}<td>{r.structured_rows_matched===null?'—':r.structured_rows_matched+'/'+r.table_rows.length}</td></tr>)}</tbody></table></div><p className="muted">Six hand-reviewed regions, not official bounding-box ground truth. Label and row checks are literal diagnostics, not answer accuracy.</p></section>
 <section className="panel"><h3>Question-level evidence</h3><div className="row wrap benchmark-filters"><Select aria-label="Representation" value={variant} onChange={e=>setVariant(e.target.value as Condition)}>{keys.filter(k=>report.status[k].status==='measured').map(k=><option key={k} value={k}>{names[k]}</option>)}</Select><Select aria-label="Evidence type" value={type} onChange={e=>setType(e.target.value)}><option value="all">All evidence types</option>{modalities.map(m=><option key={m}>{m}</option>)}</Select><label><input type="checkbox" checked={misses} onChange={e=>setMisses(e.target.checked)}/> Missing pages only</label></div><p className="muted">{rows.length} questions</p>{rows.map(r=><details key={r.question_id} className="benchmark-case"><summary><span>{r.question}</span><strong>{pct(r.page_recall_at_5)}</strong></summary><p>Reference: {doc(r.document)}, pages {r.pages.join(', ')}</p><p>Missing: {r.missing_pages.join(', ')||'None'}</p><ol>{r.ranked.map(y=><li key={y.id}>{doc(y.document)} · p. {y.page} · {y.kind}</li>)}</ol></details>)}</section></>}
 <section className="panel"><h3>Dataset & protocol</h3><p>{manifest.selection}</p><div className="table-scroll"><table className="benchmark-table"><thead><tr><th>Document</th><th>Pages</th></tr></thead><tbody>{manifest.documents.map(d=><tr key={d.filename}><td>{doc(d.filename)}</td><td>{d.pages}</td></tr>)}</tbody></table></div><p className="muted">Page recall is not answer accuracy. No gold facts are indexed. {report?.limitations.join(' ')}</p><p><a href={manifest.source_repo} target="_blank" rel="noreferrer">Upstream benchmark</a> · Reproduction: docs/evaluation.md</p></section></div>
}

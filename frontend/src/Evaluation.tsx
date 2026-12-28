import { useEffect, useState } from 'react'
import { ArrowLeft, ArrowRight, Database, Download, FlaskConical, Info, Upload } from 'lucide-react'
import { Select } from './Select'
import { ErrorMessage, Spinner } from './ui'
import MultimediaEvaluation from './MultimediaEvaluation'
import CommerceValidation from './CommerceValidation'
import SyntheticEvaluation from './SyntheticEvaluation'
import { comparable, finalMode, modeLabels, parseAgent, parseManifest, parseRetrieval, retrievalModes, sourceLabels, type AgentReport, type AgentRecord, type Failure, type Manifest, type RetrievalReport } from './benchmark'
import manifestUrl from '../../evaluation/tatqa_manifest.json?url&no-inline'
import denseUrl from '../../evaluation/tatqa_dense_result.json?url&no-inline'
import lexicalUrl from '../../evaluation/tatqa_lexical_result.json?url&no-inline'
import pilotUrl from '../../evaluation/tatqa_agent_pilot.json?url&no-inline'
import './evaluation.css'

const pct = (x:number) => (x*100).toFixed(2)+'%'
const msg = (e:unknown) => e instanceof Error ? e.message : 'Could not read evaluation report.'
type RunKind = 'dense'|'lexical'
type Run = {report:RetrievalReport; imported:boolean; name:string}
type RunRefs = Record<RunKind,Run>

async function readJson(url:string){
 const response=await fetch(url)
 if(!response.ok)throw new Error('Reference report unavailable ('+response.status+')')
 return response.json() as Promise<unknown>
}
async function readFile(file:File){
 if(file.size>10*1024*1024)throw new Error('Report exceeds 10 MiB.')
 return JSON.parse(await file.text()) as unknown
}
function ImportRun({onImport,disabled=false}:{onImport:(f:File)=>void;disabled?:boolean}){
 return <label className={'primary upload '+(disabled?'eval-disabled':'')}><Upload size={15}/> Import run<input disabled={disabled} type="file" accept=".json,application/json" onChange={e=>{const f=e.target.files?.[0];if(f)onImport(f);e.target.value=''}}/></label>
}
function DownloadRun({url,name,children}:{url:string;name:string;children:string}){
 return <a href={url} download={name} className="button-link"><Download size={15}/>{children}</a>
}
function Stat({label,value,detail}:{label:string;value:string|number;detail?:string}){
 return <div><small>{label}</small><strong>{value}</strong>{detail&&<small>{detail}</small>}</div>
}
function Ids({title,ids}:{title:string;ids:string[]}){
 return <div className="benchmark-ids"><strong>{title}</strong>{ids.length?<ul>{ids.map((id,i)=><li key={id+'-'+i}><code>{id}</code></li>)}</ul>:<span className="muted">None</span>}</div>
}
function Pages({page,count,size,onChange}:{page:number;count:number;size:number;onChange:(page:number)=>void}){
 const last=Math.max(0,Math.ceil(count/size)-1)
 return <div className="row benchmark-pagination"><small>{count?Math.min(page*size+1,count):0}–{Math.min((page+1)*size,count)} of {count}</small><div className="row"><button disabled={page===0} onClick={()=>onChange(page-1)} aria-label="Previous page"><ArrowLeft size={14}/> Previous</button><button disabled={page>=last} onClick={()=>onChange(page+1)} aria-label="Next page">Next <ArrowRight size={14}/></button></div></div>
}
function FailureList({report}:{report:RetrievalReport}){
 const [source,setSource]=useState('all'),[outcome,setOutcome]=useState('all'),[page,setPage]=useState(0)
 const records=report.failures.filter(r=>(source==='all'||source===r.answer_from)&&(outcome==='all'||(outcome==='zero'&&r.missing.length===r.expected.length)||(outcome==='partial'&&r.missing.length<r.expected.length)))
 return <section className="panel benchmark-failures">
  <div className="panel-title"><div><h3>Incomplete evidence · {modeLabels[finalMode]}</h3><p className="muted">{report.failures.length} questions with missing mapped evidence. The reference preserves IDs and top-five ranks; full imported runs also include question text.</p></div></div>
  <div className="row wrap benchmark-filters">
   <Select aria-label="Filter source type" value={source} onChange={e=>{setSource(e.target.value);setPage(0)}}><option value="all">All source types</option>{Object.entries(sourceLabels).map(([key,label])=><option key={key} value={key}>{label}</option>)}</Select>
   <Select aria-label="Filter evidence outcome" value={outcome} onChange={e=>{setOutcome(e.target.value);setPage(0)}}><option value="all">All incomplete outcomes</option><option value="zero">Zero evidence hits</option><option value="partial">Partial evidence</option></Select>
  </div>
  {records.slice(page*10,page*10+10).map(r=><FailureCase key={r.question_id} record={r}/>)}
  {!records.length&&<p className="muted">No cases match these filters.</p>}
  <Pages page={page} count={records.length} size={10} onChange={setPage}/>
 </section>
}
function FailureCase({record:r}:{record:Failure}){
 const zero=r.missing.length===r.expected.length
 return <details className="validation-case benchmark-case"><summary><span><strong>{r.question||r.question_id}</strong><small>{sourceLabels[r.answer_from]} · {r.expected.length-r.missing.length}/{r.expected.length} evidence</small></span><span className={'badge '+(zero?'failed':'partial')}>{zero?'Zero hit':'Partial'}</span></summary>
 <div className="benchmark-case-content"><small>Question ID: {r.question_id}</small><div className="benchmark-id-grid"><Ids title="Expected" ids={r.expected}/><Ids title="Retrieved (top 5)" ids={r.ranked_ids}/><Ids title="Missing" ids={r.missing}/></div></div></details>
}
function TatqaEvaluation(){
 const [manifest,setManifest]=useState<Manifest|null>(null),[reference,setReference]=useState<RunRefs|null>(null),[runs,setRuns]=useState<RunRefs|null>(null),
 [kind,setKind]=useState<RunKind>('dense'),[loading,setLoading]=useState(true),[error,setError]=useState('')
 useEffect(()=>{
  let active=true
  Promise.all([readJson(manifestUrl),readJson(denseUrl),readJson(lexicalUrl)]).then(([m,d,l])=>{
   const man=parseManifest(m),dense=parseRetrieval(d,man),lexical=parseRetrieval(l,man)
   if(!comparable(dense,lexical))throw Error('Bundled runs are not comparable.')
   const data={dense:{report:dense,imported:false,name:'tatqa_dense_result.json'},lexical:{report:lexical,imported:false,name:'tatqa_lexical_result.json'}}
   if(active){setManifest(man);setReference(data);setRuns(data)}
  }).catch(e=>{if(active)setError(msg(e))}).finally(()=>{if(active)setLoading(false)})
  return ()=>{active=false}
 },[])
 async function load(file:File){
  if(!manifest||!runs)return
  try{
   const report=parseRetrieval(await readFile(file),manifest),selected:RunKind=report.embedding_model?'dense':'lexical'
   const other=runs[selected==='dense'?'lexical':'dense'].report
   if(!comparable(report,other))throw Error('Imported run cannot be compared to the other frozen-corpus run.')
   setRuns(current=>current?{...current,[selected]:{report,imported:true,name:file.name}}:current);setKind(selected);setError('')
  }catch(e){setError(msg(e))}
 }
 const selected=runs?.[kind],report=selected?.report,dense=runs?.dense.report,lexical=runs?.lexical.report
 const imported=!!runs&&(runs.dense.imported||runs.lexical.imported)
 const finalScore=report?.summary[finalMode]
 return <div className="management benchmark-page">
  <div className="section-title"><div><h1>TAT-QA · financial report retrieval</h1><p>Independent frozen test-gold subset. Same corpus and questions for both runs.</p></div><div className="row wrap"><DownloadRun url={manifestUrl} name="tatqa_manifest.json">Manifest</DownloadRun><ImportRun onImport={load} disabled={!manifest}/></div></div>
  <ErrorMessage message={error}/>{loading&&<Spinner label="Loading measured TAT-QA results…"/>}
  {manifest&&report&&dense&&lexical&&finalScore&&<>
   <div className="eval-metadata">
    <Stat label="Questions" value={report.question_count} detail={manifest.split}/>
    <Stat label="Evidence items" value={report.items} detail={manifest.table_uids.length+' tables + '+(report.items-manifest.table_uids.length)+' paragraphs'}/>
    <Stat label="Dense media Recall@5" value={pct(dense.summary.multimodal_hybrid.recall_at_5)} detail="Dense retrieval"/>
    <Stat label="Lexical media Recall@5" value={pct(lexical.summary.multimodal_hybrid.recall_at_5)} detail="Lexical retrieval"/>
   </div>
   <div className="benchmark-note"><Info size={17}/><p>Retrieval-only benchmark on parsed financial tables and paragraphs, not TAT-QA answer EM/F1, OCR or vision accuracy. The recorded reference uses no query-specific document filter, gold-answer retrieval input or benchmark-driven tuning.</p></div>
   <section className="panel">
    <div className="panel-title"><h3><FlaskConical size={17}/> Recall@5 · lexical vs dense</h3><div className="row wrap benchmark-legend"><span><i className="benchmark-swatch lexical"/>Lexical</span><span><i className="benchmark-swatch dense"/>Dense</span></div></div>
    <div className="benchmark-bars">{retrievalModes.map(m=><div className="benchmark-bar-row" key={m}><span>{modeLabels[m]}</span><div className="benchmark-bar-pair">{(['lexical','dense'] as const).map(k=><div className="benchmark-bar-line" key={k}><div className="benchmark-track"><div className={k} style={{width:pct(runs![k].report.summary[m].recall_at_5)}}/></div><strong>{pct(runs![k].report.summary[m].recall_at_5)}</strong></div>)}</div></div>)}</div>
    <p className="muted">Dense media changes Recall@5 by <strong>{((dense.summary.multimodal_hybrid.recall_at_5-lexical.summary.multimodal_hybrid.recall_at_5)*100).toFixed(2)} pts</strong> compared with lexical media. {dense.summary.multimodal_ontorank.recall_at_5===dense.summary.multimodal_hybrid.recall_at_5?'Authority adds no aggregate Recall@5 improvement in this dense run.':'Authority and media-only results differ in this run.'} The frozen observations have no certified graph or usage signals.</p>
   </section>
   <div className="row wrap benchmark-run-controls">
     <div className="row eval-selector"><button className={kind==='dense'?'chosen':''} aria-pressed={kind==='dense'} onClick={()=>setKind('dense')}>Dense run</button><button className={kind==='lexical'?'chosen':''} aria-pressed={kind==='lexical'} onClick={()=>setKind('lexical')}>Lexical run</button></div>
     <div className="row wrap"><DownloadRun url={kind==='dense'?denseUrl:lexicalUrl} name={kind==='dense'?'tatqa_dense_result.json':'tatqa_lexical_result.json'}>Reference JSON</DownloadRun>{imported&&<button onClick={()=>{setRuns(reference);setError('')}}>Reset to reference</button>}</div>
   </div>
   <div className="benchmark-run-meta"><strong>{selected.imported?'Imported run':'Measured reference'}</strong><span>{selected.name}</span><span>{report.run_date||'Date not recorded'}</span><span>{report.embedding_model||'No embeddings'}{report.model_dimension?' · '+report.model_dimension+' dimensions':''}</span></div>
   <section className="panel"><h3>Ranking and latency · {kind}</h3><div className="table-scroll"><table className="benchmark-table"><thead><tr><th>Mode</th><th>Effective mode</th><th>Recall@5</th><th>MRR@5</th><th>nDCG@5</th><th>Hit@1</th><th>p50 (ms)</th><th>p95 (ms)</th></tr></thead><tbody>{retrievalModes.map(m=>{const s=report.summary[m];return <tr key={m}><td>{modeLabels[m]}</td><td><code>{s.effective_modes.join(', ')}</code></td><td>{pct(s.recall_at_5)}</td><td>{pct(s.mrr_at_5)}</td><td>{pct(s.ndcg_at_5)}</td><td>{pct(s.hit_at_1)}</td><td>{s.p50_ms.toFixed(2)}</td><td>{s.p95_ms.toFixed(2)}</td></tr>})}</tbody></table></div><p className="muted">Measured retrieval latency, not model answer latency. Initial model installation and indexing are excluded.</p></section>
   <div className="management-grid eval-grid"><section className="panel"><h3>Recall@5 by source type</h3><div className="table-scroll"><table><thead><tr><th>Mode</th>{Object.keys(sourceLabels).map(k=><th key={k}>{sourceLabels[k]} ({report.summary[finalMode].by_source[k].count})</th>)}</tr></thead><tbody>{retrievalModes.map(m=><tr key={m}><td>{modeLabels[m]}</td>{Object.keys(sourceLabels).map(k=><td key={k}>{pct(report.summary[m].by_source[k].recall_at_5)}</td>)}</tr>)}</tbody></table></div></section>
   <section className="panel"><h3>Evidence coverage · {modeLabels[finalMode]}</h3><div className="benchmark-coverage"><div><strong>{report.full}</strong><small>All evidence</small></div><div><strong>{report.partial}</strong><small>Partial</small></div><div><strong>{report.zero}</strong><small>Zero hit</small></div></div><div className="benchmark-stack" aria-label={'All '+report.full+', partial '+report.partial+', zero '+report.zero}><span className="full" style={{width:pct(report.full/report.question_count)}}/><span className="partial" style={{width:pct(report.partial/report.question_count)}}/><span className="zero" style={{width:pct(report.zero/report.question_count)}}/></div><p className="muted">{pct(finalScore.all_evidence_at_5)} all mapped evidence; {pct(finalScore.zero_hit_at_5)} zero-hit rate. Counts are based on actual incomplete evidence records.</p></section></div>
   <FailureList key={kind+'-'+selected.name} report={report}/>
   <details className="panel benchmark-reproduce"><summary><strong>Dataset provenance and reproduction</strong></summary><p>{manifest.selection}</p><p>Source commit: <code>{manifest.source_commit}</code><br/>Git blob: <code>{manifest.source_git_blob}</code></p><a href="https://github.com/NExTplusplus/TAT-QA" target="_blank" rel="noreferrer">TAT-QA upstream</a><pre>{'mkdir -p data\ncurl -fL '+manifest.source_url+' -o data/tatqa.json\ndocker compose cp data/tatqa.json ontology-mcp:/tmp/tatqa.json\ndocker compose exec ontology-mcp python evaluation/tatqa.py --input /tmp/tatqa.json --dense --output /tmp/tatqa-dense.json\ndocker compose cp ontology-mcp:/tmp/tatqa-dense.json data/tatqa-dense.json'}</pre><p className="muted">For the lexical run, omit <code>--dense</code> and choose a separate output filename. See <code>docs/evaluation.md</code> for the frozen-corpus protocol. Import the resulting full JSON above.</p></details>
  </>}
 </div>
}
function AgentCase({r}:{r:AgentRecord}){
 return <details className="validation-case benchmark-case"><summary><span><strong>{r.question}</strong><small>{sourceLabels[r.answer_from]} · {(r.latency_ms/1000).toFixed(2)} s{r.post_run_content_review?' · review: '+r.post_run_content_review.replaceAll('_',' '):''}</small></span><span className={'badge '+(r.status==='error'?'failed':r.all_evidence_cited?'ready':'partial')}>{r.status==='error'?'Error':r.all_evidence_cited?'All evidence cited':'Incomplete citation'}</span></summary>
 <div className="benchmark-case-content"><small>Question ID: {r.question_id}</small><div className="benchmark-answer"><strong>Gold answer{r.scale?' ('+r.scale+')':''}</strong><p>{typeof r.gold_answer==='string'?r.gold_answer:JSON.stringify(r.gold_answer)}</p><strong>{r.status==='error'?'Provider / runtime error':'Model answer'}</strong><p>{r.status==='error'?r.error:r.answer}</p></div><div className="benchmark-id-grid"><Ids title="Expected evidence" ids={r.expected}/><Ids title="Cited evidence" ids={r.cited_ids||[]}/><Ids title="Retrieved evidence" ids={r.retrieved_ids||[]}/></div>{r.trace&&<details><summary>Tool trace ({r.trace.length} events)</summary><pre>{JSON.stringify(r.trace,null,2)}</pre></details>}</div></details>
}
function LiveAgentEvaluation(){
 const [manifest,setManifest]=useState<Manifest|null>(null),[reference,setReference]=useState<AgentReport|null>(null),[report,setReport]=useState<AgentReport|null>(null),[name,setName]=useState(''),[error,setError]=useState(''),[loading,setLoading]=useState(true),[filter,setFilter]=useState('all'),[page,setPage]=useState(0)
 useEffect(()=>{let active=true;Promise.all([readJson(manifestUrl),readJson(pilotUrl)]).then(([m,p])=>{const man=parseManifest(m),r=parseAgent(p,man);if(active){setManifest(man);setReference(r);setReport(r)}}).catch(e=>{if(active)setError(msg(e))}).finally(()=>{if(active)setLoading(false)});return()=>{active=false}},[])
 async function load(file:File){if(!manifest)return;try{setReport(parseAgent(await readFile(file),manifest));setName(file.name);setFilter('all');setPage(0);setError('')}catch(e){setError(msg(e))}}
 const rows=report?.records.filter(r=>filter==='all'||(filter==='answered'&&r.status==='answered')||(filter==='error'&&r.status==='error')||(filter==='incomplete'&&r.status==='answered'&&!r.all_evidence_cited))||[]
 return <div className="management benchmark-page"><div className="section-title"><div><h1>TAT-QA · live agent pilot</h1><p>Actual agent and MCP requests on an isolated workspace, separate from retrieval scores.</p></div><div className="row wrap"><DownloadRun url={pilotUrl} name="tatqa_agent_pilot.json">Reference JSON</DownloadRun><ImportRun onImport={load} disabled={!manifest}/>{name&&<button onClick={()=>{setReport(reference);setName('');setFilter('all');setPage(0);setError('')}}>Reset to reference</button>}</div></div>
 <ErrorMessage message={error}/>{loading&&<Spinner label="Loading recorded pilot…"/>}
 {report&&<><div className="benchmark-run-meta"><strong>{name?'Imported run':'Measured reference'}</strong><span>{name||'tatqa_agent_pilot.json'}</span><span>{report.run_date||'Date not recorded'}</span><span>{report.model||'Model ID not recorded'}</span><span>{report.embedding_configured===false?'Embeddings disabled':report.embedding_configured===true?'Embeddings configured':'Embedding config not recorded'}</span></div>
 <div className="eval-metadata"><Stat label="Attempted" value={report.attempted}/><Stat label="Answered" value={report.answered+'/'+report.attempted}/><Stat label="Turn errors" value={report.errors+'/'+report.attempted} detail={report.provider_http_429_count===undefined?undefined:report.provider_http_429_count+' observed HTTP 429 responses'}/><Stat label="All evidence cited" value={pct(report.all_evidence_cited_rate)} detail="All attempts included"/></div>
 <div className="benchmark-note"><Info size={17}/><p>This pilot is a separate live-model run. {report.embedding_configured===false?'It used lexical retrieval; the dense retrieval result is not a dense live-answer score. ':''}The strict answer diagnostic is not official TAT-QA EM/F1 or semantic accuracy. Provider failures remain in the denominator.</p></div>
 <section className="panel"><h3>Answer and citation review</h3><div className="benchmark-review-grid"><div><small>Mean citation recall</small><strong>{pct(report.mean_citation_recall)}</strong></div><div><small>Strict answer diagnostic</small><strong>{pct(report.strict_answer_match_rate)}</strong></div>{report.post_run_content_matches!==undefined&&<div><small>Qualitative content match</small><strong>{report.post_run_content_matches}/{report.attempted}</strong></div>}{report.post_run_content_and_citation_matches!==undefined&&<div><small>Content + all evidence match</small><strong>{report.post_run_content_and_citation_matches}/{report.attempted}</strong></div>}</div><p className="muted">{report.answer_metric}</p>{report.review_method&&<p className="muted">{report.review_method}</p>}</section>
 <section className="panel"><div className="panel-title"><h3><Database size={17}/> Attempted questions</h3><Select aria-label="Filter agent outcome" value={filter} onChange={e=>{setFilter(e.target.value);setPage(0)}}><option value="all">All outcomes</option><option value="answered">Answered</option><option value="error">Errors</option><option value="incomplete">Incomplete citations</option></Select></div>{rows.slice(page*10,page*10+10).map(r=><AgentCase key={r.question_id} r={r}/>)}{!rows.length&&<p className="muted">No cases match this filter.</p>}<Pages page={page} count={rows.length} size={10} onChange={setPage}/></section>
 <p className="muted">To reproduce, follow the isolated Compose project instructions in <code>docs/evaluation.md</code>. Do not populate the normal workspace with benchmark gold data.</p></>}
 </div>
}
export default function Evaluation({view='multimedia'}:{view?:string}){
 if(view==='multimedia')return <MultimediaEvaluation/>
 if(view==='agent')return <LiveAgentEvaluation/>
 if(view==='synthetic')return <SyntheticEvaluation/>
 if(view==='commerce')return <CommerceValidation/>
 return <TatqaEvaluation/>
}

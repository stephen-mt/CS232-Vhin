import {useEffect,useState} from 'react'
import {ArrowRight,Database,FileText,Plus,Trash2} from 'lucide-react'
import {api} from './api'
import {Select} from './Select'
import {ReviewRecord} from './ReviewRecord'
import {Badge,Empty,ErrorMessage,Spinner,type Row} from './ui'

type Field={name:string;type:string;description:string;required:boolean}
const emptyField=():Field=>({name:'',type:'text',description:'',required:true})
const namePattern=/^[a-z][a-z0-9_]{0,47}$/
const reserved=new Set(['document_id','source_sha256','filename'])
export function Extraction({docs,health,inspect,refresh,openDataset,initial}:{initial?:{ids:string[];label:string}|null;docs:Row[];health:Row;inspect:(id:string)=>void;refresh:()=>Promise<void>;openDataset:(table:string)=>void}){
 const [name,setName]=useState(initial?.label||''),[fields,setFields]=useState<Field[]>([emptyField()]),[ids,setIds]=useState<string[]>(initial?.ids||[]),[visual,setVisual]=useState(false),[reuse,setReuse]=useState(false)
 const [runs,setRuns]=useState<Row[]>([]),[selected,setSelected]=useState(''),[run,setRun]=useState<Row|null>(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),[loading,setLoading]=useState(true),[version,setVersion]=useState(0)
 const ready=docs.filter(d=>d.status==='ready'),chosen=ready.filter(d=>ids.includes(d.id))
 const eligible=(d:Row)=>!!d.text_evidence_count||(visual&&!!d.visual_evidence_count)
 const valid=namePattern.test(name)&&chosen.length===ids.length&&ids.length>0&&new Set(chosen.map(d=>d.sha256)).size===chosen.length&&chosen.every(eligible)&&fields.every(f=>namePattern.test(f.name)&&!reserved.has(f.name)&&f.description.trim())&&new Set(fields.map(f=>f.name)).size===fields.length
 useEffect(()=>{let active=true,pending=false;async function poll(){if(pending)return;pending=true;try{
   const items=await api<Row[]>('/extractions');if(!active)return;setRuns(items)
   if(selected){const details=await api('/extractions/'+selected);if(active)setRun(details)}
   else if(items.length)setSelected(items[0].id)
 }catch(e:any){if(active)setError(e.message)}finally{pending=false;if(active)setLoading(false)}}
 void poll();const timer=setInterval(poll,3000);return()=>{active=false;clearInterval(timer)}},[selected,version])
 function update(index:number,part:Partial<Field>){setFields(prev=>prev.map((f,i)=>i===index?{...f,...part}:f))}
 function select(id:string){setSelected(id);setRun(null);setError('')}
 async function submit(e:React.FormEvent){e.preventDefault();if(!valid||busy)return;setBusy(true);setError('')
   try{const r=await api('/extractions',{name,fields,document_ids:ids,include_visual:visual,reuse_results:reuse});setRun(r);setSelected(r.id);setVersion(v=>v+1)}
   catch(e:any){setError(e.message)}finally{setBusy(false)}}
 async function review(doc:string,decision:string,candidates?:unknown[]){
   if(!run||busy)return;setBusy(true);setError('')
   try{const r=await api('/extractions/'+run.id+'/review/'+doc,{decision,...(candidates?{candidates}:{})});setRun(r);setVersion(v=>v+1)}finally{setBusy(false)}
 }
 async function publish(){if(!run||busy)return;setBusy(true);setError('')
   try{const p=await api('/extractions/'+run.id+'/publish',{});setRun(r=>r?.id===p.id?{...r,publication:p}:r);setVersion(v=>v+1);await refresh()}
   catch(e:any){setError(e.message)}finally{setBusy(false)}}
 return <div className="extraction-workspace">
 <ErrorMessage message={error}/>
 <form className="panel extraction-form" onSubmit={submit}>
   <div className="toolbar"><h2>Extract structured data</h2>{run&&<button type="button" onClick={()=>{setName(run.request.name);setFields(run.request.fields.map((f:Field)=>({...f})));setVisual(run.request.include_visual)}}>Reuse selected schema</button>}</div>
   <div className="extraction-body">
   <p className="muted">Create one record per document with a field schema. Use the existing processed evidence; files are not parsed again.</p>
   <label>Dataset name<input value={name} onChange={e=>setName(e.target.value)} placeholder="e.g. invoices" maxLength={48} pattern="[a-z][a-z0-9_]{0,47}" required/><small>Lowercase letters, numbers and underscores; start with a letter.</small></label>
   <div><h3>Source documents <small className="muted">{ids.length}/20 selected</small></h3>
   {!ready.length?<p className="muted">Process a document in Library or Volume inbox first.</p>:<div className="extraction-docs">{ready.map(d=>{
     const checked=ids.includes(d.id),duplicate=chosen.some(c=>c.id!==d.id&&c.sha256===d.sha256)
     return <label className="extraction-check" key={d.id}><input type="checkbox" checked={checked} disabled={!checked&&(duplicate||ids.length>=20||!eligible(d))} onChange={e=>setIds(prev=>e.target.checked?[...prev,d.id]:prev.filter(i=>i!==d.id))}/><FileText size={15}/><span>{d.filename}<small>{d.strategy} · v{d.generation||1}{d.active?' · active':''}{!eligible(d)?' · no eligible text or selected visual evidence':''}{d.classification?.label?' · '+d.classification.label:''}{d.processing?.quality==='partial'?' · partial evidence':''}</small></span></label>
   })}</div>}
   {chosen.some(d=>!eligible(d))&&<p className="error-text">Deselect sources without eligible evidence or enable visual transcriptions.</p>}<small className="muted">Select only one processing version of each source.</small></div>
   <div><h3>Fields</h3><div className="extraction-fields">{fields.map((f,i)=><div className="extraction-field" key={i}>
     <label>Name<input value={f.name} onChange={e=>update(i,{name:e.target.value})} placeholder="total_amount" pattern="[a-z][a-z0-9_]{0,47}" required maxLength={48}/></label>
     <label>Type<Select value={f.type} aria-label={'Field '+(i+1)+' type'} options={['text','integer','decimal','date'].map(t=>({value:t,label:t[0].toUpperCase()+t.slice(1)}))} onChange={e=>update(i,{type:e.target.value})}/></label>
     <label className="field-description">What to extract<input value={f.description} onChange={e=>update(i,{description:e.target.value})} placeholder="Final invoice total, without currency" required maxLength={500}/></label>
     <label className="extraction-check"><input type="checkbox" checked={f.required} onChange={e=>update(i,{required:e.target.checked})}/>Required</label>
     <button type="button" className="iconbtn" aria-label={'Remove field '+(i+1)} disabled={fields.length===1} onClick={()=>setFields(p=>p.filter((_,j)=>i!==j))}><Trash2 size={15}/></button>
   </div>)}</div><button type="button" disabled={fields.length>=20} onClick={()=>setFields(p=>[...p,emptyField()])}><Plus size={15}/> Add field</button>
   {(fields.some(f=>reserved.has(f.name))||new Set(fields.filter(f=>f.name).map(f=>f.name)).size!==fields.filter(f=>f.name).length)&&<p className="error-text">Use unique field names; source metadata names are reserved.</p>}</div>
   <label className="extraction-check"><input type="checkbox" checked={visual} onChange={e=>setVisual(e.target.checked)}/><span>Include model-transcribed charts and visual descriptions<small>Values will be marked as visual transcriptions, not verified against original pixels.</small></span></label>
   <label className="extraction-check"><input type="checkbox" checked={reuse} onChange={e=>setReuse(e.target.checked)}/><span>Reuse validated records<small>Reuse prior accepted results only for the same document version, schema and model. Rejected records are evaluated again.</small></span></label>
   {!health.services?.ingest&&<p className="notice">Processing worker is offline. Existing results remain available.</p>}
       {!health.providers?.chat&&<p className="notice">Configure Gemini chat to run schema extraction.</p>}
   <div className="actions"><button className="primary" disabled={!valid||!health.providers?.chat||!health.services?.ingest||busy}>{busy?'Working…':'Run extraction'}</button></div>
   </div>
 </form>
 <section className="panel">
   <div className="toolbar"><h2>Extraction runs</h2><span className="muted">{runs.length}</span></div>
   {loading?<Spinner/>:!runs.length?<Empty title="No extraction runs">Results and source citations will appear here.</Empty>:<div className="table-wrap"><table><thead><tr><th>Dataset</th><th>Status</th><th>Processed</th><th>Accepted</th></tr></thead><tbody>{runs.map(r=><tr className={selected===r.id?'selected':''} key={r.id}><td><button disabled={busy} className="link-button" onClick={()=>select(r.id)}>{r.request.name}</button></td><td><Badge value={r.publication?'published':r.status}/></td><td>{r.processed}/{r.total}</td><td>{r.accepted}</td></tr>)}</tbody></table></div>}
 </section>
 {run&&selected===run.id&&<section className="panel">
   <div className="toolbar"><h2>{run.request.name}</h2><Badge value={run.publication?'published':run.status}/></div>
   <div className="extraction-body"><p className="muted">{run.model} · {run.processed}/{run.total} processed · {run.accepted} accepted · {run.processed-run.accepted} rejected · {run.rows.filter((r:Row)=>r.reused_from).length} reused</p>
   {['queued','running'].includes(run.status)&&<Spinner label={run.status==="running"?"Extracting fields…":"Queued for processing…"}/>}
   <p className="muted">Source-matched values pass literal, citation and type checks, not semantic verification. Review every source-matched record before publishing. Correct or exclude invalid records.</p>
   {run.rows.map((r:Row)=><details key={r.document_id} className="extraction-record"><summary>{r.filename} {r.reused_from&&<small className="muted">· reused</small>} <Badge value={r.status}/>{r.source_quality==='partial'&&<small className="muted"> · partial source evidence</small>}</summary>{r.error&&<p className="error-text">{r.error}</p>}{r.fields.length>0&&<div className="table-wrap"><table><thead><tr><th>Field</th><th>Value</th><th>Validation</th><th>Evidence</th></tr></thead><tbody>{r.fields.map((f:Row)=><tr key={f.name}><td>{f.name}</td><td>{f.value??'NULL'}</td><td>{f.status.replaceAll('_',' ')}{f.reason&&<small>{f.reason}</small>}</td><td>{f.source&&<><button className="link-button" onClick={()=>inspect(f.source.evidence_id)}>Page {f.source.page} <ArrowRight size={13}/></button><small className="break">{f.source.quote}</small></>}</td></tr>)}</tbody></table></div>}<ReviewRecord row={r} run={run} inspect={inspect} busy={busy} onReview={review}/></details>)}
   {run.publication?<div className="extraction-published"><h3><Database size={16}/> Published dataset</h3><code className="break">{run.publication.table}</code><small>Field provenance: {run.publication.evidence_table}</small><small>{run.publication.visual_fields} model-transcribed fields included.</small><pre className="sql">SELECT * FROM {run.publication.table} LIMIT 20;</pre><button onClick={()=>openDataset(run.publication.table)}>Open Data Agent <ArrowRight size={15}/></button></div>:<div className="actions"><button className="primary" disabled={busy||!run.publishable} onClick={publish}><Database size={15}/> Publish reviewed records</button>{run.status==='completed'&&<small className="muted">{run.included||0} included · {run.pending_review||0} awaiting review · {run.excluded||0} excluded</small>}</div>}
   </div>
 </section>}
 </div>
}

import {useEffect,useState} from 'react'
import {ArrowRight,FileText,Plus,Trash2} from 'lucide-react'
import {api} from './api'
import {Badge,Empty,ErrorMessage,Spinner,type Row} from './ui'

type Label={name:string;description:string}
const namePattern=/^[a-z][a-z0-9_]{0,47}$/
const blank=():Label=>({name:'',description:''})
const reserved=new Set(['unknown','failed'])

export function Classification({docs,health,inspect,refresh,extract}:{docs:Row[];health:Row;inspect:(id:string)=>void;refresh:()=>Promise<void>;extract:(ids:string[],label:string)=>void}){
 const [name,setName]=useState(''),[labels,setLabels]=useState<Label[]>([blank(),blank()])
 const [ids,setIds]=useState<string[]>([]),[visual,setVisual]=useState(false),[reuse,setReuse]=useState(true)
 const [runs,setRuns]=useState<Row[]>([]),[selected,setSelected]=useState(''),[run,setRun]=useState<Row|null>(null)
 const [busy,setBusy]=useState(false),[loading,setLoading]=useState(true),[error,setError]=useState(''),[revision,setRevision]=useState(0)
 const ready=docs.filter(d=>d.status==='ready'),chosen=ready.filter(d=>ids.includes(d.id))
 const eligible=(d:Row)=>!!d.text_evidence_count||(visual&&!!d.visual_evidence_count)
 const valid=namePattern.test(name)&&ids.length>0&&ids.length===chosen.length&&new Set(chosen.map(d=>d.sha256)).size===chosen.length&&chosen.every(eligible)&&labels.every(l=>namePattern.test(l.name)&&!reserved.has(l.name)&&l.description.trim())&&new Set(labels.map(l=>l.name)).size===labels.length
 useEffect(()=>{
   let active=true,pending=false
   async function poll(){
     if(pending)return;pending=true
     try{
       const items=await api<Row[]>('/classifications');if(!active)return;setRuns(items)
       if(selected){const details=await api('/classifications/'+selected);if(active)setRun(details)}
       else if(items.length)setSelected(items[0].id)
     }catch(e:any){if(active)setError(e.message)}
     finally{pending=false;if(active)setLoading(false)}
   }
   void poll();const timer=setInterval(poll,3000);return()=>{active=false;clearInterval(timer)}
 },[selected,revision])
 useEffect(()=>{if(run?.status==='completed')void refresh()},[run?.id,run?.status])
 function update(i:number,part:Partial<Label>){setLabels(prev=>prev.map((l,j)=>i===j?{...l,...part}:l))}
 function selectUnclassified(){
   const sources=new Set<string>(),next:string[]=[]
   for(const d of ready){if(!d.active||!eligible(d)||d.classification||sources.has(d.sha256)||next.length>=20)continue;sources.add(d.sha256);next.push(d.id)}
   setIds(next)
 }
 function loadTaxonomy(r:Row){setName(r.request.name);setLabels(r.request.labels.map((l:Label)=>({...l})));setVisual(r.request.include_visual);setError('')}
 async function submit(e:React.FormEvent){
   e.preventDefault();if(!valid||busy)return;setBusy(true);setError('')
   try{
     const result=await api('/classifications',{name,labels,document_ids:ids,include_visual:visual,reuse_results:reuse})
     setRun(result);setSelected(result.id);setRevision(v=>v+1)
   }catch(e:any){setError(e.message)}finally{setBusy(false)}
 }
 return <div className="extraction-workspace">
   <ErrorMessage message={error}/>
   <form className="panel extraction-form" onSubmit={submit}>
     <div className="toolbar"><h2>Classify documents</h2>{run&&<button type="button" onClick={()=>loadTaxonomy(run)}>Reuse selected taxonomy</button>}</div>
     <div className="extraction-body">
       <p className="muted">Define document types for your workflow. The model assigns a type with a source quote, or leaves it unknown.</p>
       <label>Taxonomy name<input required maxLength={48} pattern="[a-z][a-z0-9_]{0,47}" value={name} onChange={e=>setName(e.target.value)} placeholder="e.g. procurement_documents"/></label>
       <div><h3>Document types</h3><div className="classification-labels">{labels.map((l,i)=><div className="classification-label" key={i}>
         <label>Label<input required maxLength={48} pattern="[a-z][a-z0-9_]{0,47}" placeholder={i===0?'invoice':'contract'} value={l.name} onChange={e=>update(i,{name:e.target.value})}/></label>
         <label>Description<input required maxLength={500} placeholder="Describe what distinguishes this type" value={l.description} onChange={e=>update(i,{description:e.target.value})}/></label>
         <button type="button" className="iconbtn" aria-label={'Remove label '+(i+1)} disabled={labels.length<=2} onClick={()=>setLabels(p=>p.filter((_,j)=>j!==i))}><Trash2 size={15}/></button>
       </div>)}</div><button type="button" disabled={labels.length>=20} onClick={()=>setLabels(p=>[...p,blank()])}><Plus size={15}/> Add type</button>
       {new Set(labels.map(l=>l.name).filter(Boolean)).size!==labels.filter(l=>l.name).length&&<p className="error-text">Document type names must be unique.</p>}{labels.some(l=>reserved.has(l.name))&&<p className="error-text">Unknown and failed are reserved status names.</p>}</div>
       <div><div className="classification-heading"><h3>Source documents <small className="muted">{ids.length}/20 selected</small></h3><div className="actions"><button type="button" onClick={selectUnclassified} disabled={!ready.some(d=>d.active&&eligible(d)&&!d.classification)}>Select never classified</button><button type="button" onClick={()=>setIds([])} disabled={!ids.length}>Clear</button></div></div>
       {!ready.length?<p className="muted">Process documents in Library or Volume inbox first.</p>:<div className="extraction-docs">{ready.map(d=>{
         const checked=ids.includes(d.id),duplicate=chosen.some(c=>c.id!==d.id&&c.sha256===d.sha256)
         return <label className="extraction-check" key={d.id}><input type="checkbox" checked={checked} disabled={!checked&&(duplicate||ids.length>=20||!eligible(d))} onChange={e=>setIds(p=>e.target.checked?[...p,d.id]:p.filter(i=>i!==d.id))}/><FileText size={15}/><span>{d.filename}<small>{d.strategy} · v{d.generation||1}{d.active?' · active':''}{!eligible(d)?' · no eligible text or selected visual evidence':''}{d.classification?' · '+(d.classification.label||'unknown'):''}</small></span></label>
       })}</div>}{chosen.some(d=>!eligible(d))&&<p className="error-text">Deselect sources without eligible evidence or enable visual transcriptions.</p>}<small className="muted">One processed version per source.</small></div>
       <label className="extraction-check"><input type="checkbox" checked={visual} onChange={e=>setVisual(e.target.checked)}/><span>Include visual transcriptions<small>Use existing model-generated descriptions, not original pixels.</small></span></label>
       <label className="extraction-check"><input type="checkbox" checked={reuse} onChange={e=>setReuse(e.target.checked)}/><span>Reuse previous results<small>Only for the exact same document version, taxonomy, model and visual option.</small></span></label>
       {!health.services?.ingest&&<p className="notice">Processing worker is offline. Existing results remain available.</p>}
       {!health.providers?.chat&&<p className="notice">Configure Gemini chat before running classification.</p>}
       <div className="actions"><button className="primary" disabled={!valid||!health.providers?.chat||!health.services?.ingest||busy}>{busy?'Submitting…':'Run classification'}</button></div>
     </div>
   </form>
   <section className="panel"><div className="toolbar"><h2>Classification runs</h2></div>
     {loading?<Spinner/>:!runs.length?<Empty title="No classification runs">Document types and source quotes will appear here.</Empty>:<div className="table-wrap"><table><thead><tr><th>Taxonomy</th><th>Status</th><th>Processed</th></tr></thead><tbody>{runs.map(r=><tr key={r.id} className={selected===r.id?'selected':''}><td><button className="link-button" onClick={()=>{setSelected(r.id);setRun(null);setError('')}}>{r.request.name}</button></td><td><Badge value={r.status}/></td><td>{r.processed}/{r.total}</td></tr>)}</tbody></table></div>}
   </section>
   {run&&run.id===selected&&<section className="panel"><div className="toolbar"><h2>{run.request.name}</h2><Badge value={run.status}/></div><div className="extraction-body">
     <p className="muted">{run.model} · {run.processed}/{run.total} processed · {run.rows.filter((r:Row)=>r.reused).length} reused · {run.rows.reduce((sum:number,r:Row)=>sum+(r.model_calls||0),0)} model calls</p>
     {run.status!=='completed'&&<Spinner label={run.status==="running"?"Classifying documents…":"Queued for processing…"}/>}
     {run.status==='completed'&&<><div className="classification-groups">{Object.entries(run.counts).map(([label,count])=><div className="classification-group" key={label}><div><strong>{label.replaceAll('_',' ')}</strong><small>{String(count)} documents</small></div>{!reserved.has(label)&&Number(count)>0&&<button onClick={()=>extract(run.rows.filter((r:Row)=>r.status==='classified'&&r.label===label).map((r:Row)=>r.document_id),label)}>Extract data <ArrowRight size={14}/></button>}</div>)}</div><p className="muted">Predicted types are searchable metadata in Ontology. Source quotes are checked, but class correctness is not certified.</p></>}
     <div className="table-wrap"><table><thead><tr><th>Document</th><th>Type</th><th>Supporting evidence</th></tr></thead><tbody>{run.rows.map((r:Row)=><tr key={r.document_id}><td>{r.filename}{r.source_quality==='partial'&&<small>Partial source evidence</small>}{r.reused&&<small>Reused result</small>}</td><td>{r.label||r.status}{r.error&&<small className="error-text">{r.error}</small>}</td><td>{r.source?<><button className="link-button" onClick={()=>inspect(r.source.evidence_id)}>Page {r.source.page} <ArrowRight size={14}/></button><small className="break">{r.source.quote}</small>{r.source.validation==='visual_transcription'&&<small>Model transcription</small>}</>: '—'}</td></tr>)}</tbody></table></div>
   </div></section>}
 </div>
}

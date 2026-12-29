import {useEffect,useRef,useState,type ReactNode} from 'react'
import {Activity as ActivityIcon,AlertCircle,CheckCircle2,ChevronRight,Clock3,Database,FileSearch,LoaderCircle,SquareCode} from 'lucide-react'
import {buildActivity,stepLabel,toolNames,type ActivityEvent,type ActivityStep} from './activity'

function duration(ms:number){return ms>=1000?(ms/1000).toFixed(1)+' s':Math.round(ms)+' ms'}
function statusText(state:ActivityStep['state']){return state==='done'?'Completed':state==='failed'?'Failed':state==='interrupted'?'Interrupted':'Running'}
function statusIcon(state:ActivityStep['state']){
 return state==='done'?<CheckCircle2 size={15}/>:state==='failed'?<AlertCircle size={15}/>:state==='interrupted'?<Clock3 size={15}/>:<LoaderCircle size={15} className="activity-spin"/>
}
function Step({step,showResult,onInteract}:{step:ActivityStep;showResult:(id:string)=>ReactNode;onInteract:()=>void}){
 const [inspect,setInspect]=useState(false),[resultOpen,setResultOpen]=useState(false)
 const a=step.args,o=step.outcome||{},r=step.result
 const sql=r?.sql||step.sql?.sql||a.sql
 const params=r?.sql_params||step.sql?.sql_params
 const label=stepLabel(step)
 const items=Array.isArray(o.items)?o.items:[]
 const details=!!sql||!!items.length||Object.keys(a).length>0||!!o.error||!!o.warning||!!r
 return <div className={'activity-step '+step.state}>
   <span className="activity-icon" title={statusText(step.state)}>{statusIcon(step.state)}</span>
   <div className="activity-step-content">
     <div className="activity-step-title">
       <button className="activity-step-toggle" disabled={!details} aria-expanded={details?inspect:undefined} onClick={()=>{onInteract();setInspect(v=>!v)}}>
         {details&&<ChevronRight size={14} className={inspect?'rotate':''}/>}<span>{toolNames[step.name]||step.name}</span>
       </button>
       <span className="activity-duration">{step.elapsed!=null?duration(step.elapsed):statusText(step.state)}</span>
     </div>
     {label&&<div className="activity-detail-label" title={String(label)}>{String(label)}</div>}
     <div className="activity-receipt">
       {typeof o.count==='number'&&<span>{o.count} {step.name==='search_documents'?'matches':'items'}{typeof o.total==='number'?' of '+o.total:''}</span>}
       {r&&<span><Database size={13}/> {r.row_count} {r.row_count===1?'row':'rows'}{r.truncated?' · limited':''}</span>}
       {o.status&&<span>{String(o.status).replaceAll('_',' ')}</span>}
       {o.strategy&&<span>{o.strategy}{o.ranker?' / '+o.ranker:''}</span>}
       {o.error&&<span className="activity-error">{o.error}</span>}
       {o.warning&&<span className="activity-error">{o.warning}</span>}
       {sql&&<button className="activity-link" onClick={()=>{onInteract();setInspect(v=>!v)}}><SquareCode size={14}/> {inspect?'Hide SQL':'View SQL'}</button>}
       {r?.result_id&&<button className="activity-link" onClick={()=>{onInteract();setResultOpen(v=>!v)}}>{resultOpen?'Hide result':'View result'}</button>}
     </div>
     {inspect&&<div className="activity-inspection">
       {sql?<><div className="activity-code-title">{r?'Query returned by warehouse':step.state==='failed'?'Attempted SQL':'SQL submitted for execution'}</div><pre className="sql">{sql}{params?.length?'\nParameters: '+JSON.stringify(params):''}</pre></>:Object.keys(a).length? <details><summary>Tool input</summary><pre className="json">{JSON.stringify(a,null,2)}</pre></details>:null}
       {!!items.length&&<div className="activity-items">{items.map((item:any,i:number)=><div key={item.id||i}><FileSearch size={14}/><span>{item.title||item.filename||item.name||item.id}{item.page_num?' · page '+item.page_num:''}{item.element_type?' · '+item.element_type:''}</span></div>)}{o.context_limited&&<small>Provider context was limited.</small>}</div>}
       {o.path&&<small>{o.path}</small>}
     </div>}
     {resultOpen&&r?.result_id&&showResult(r.result_id)}
   </div>
 </div>
}
export function Activity({events,running,complete,showResult}:{events:ActivityEvent[];running:boolean;complete:boolean;showResult:(id:string)=>ReactNode}){
 const {steps,awaitingModel,modelMs,modelCalls,failed}=buildActivity(events,running,complete)
 const [open,setOpen]=useState(running),interacted=useRef(false)
 useEffect(()=>{if(!interacted.current)setOpen(running)},[running])
 if(!running&&!steps.length&&!modelCalls)return null
 const active=steps.find(s=>s.state==='running')
 const status=active?toolNames[active.name]||active.name:awaitingModel?'Waiting for Gemini':running?'Preparing response':'Execution activity'
 return <section className="activity-panel" aria-label="Agent execution activity">
   <button className="activity-summary" onClick={()=>{interacted.current=true;setOpen(v=>!v)}} aria-expanded={open}>
     {running?<LoaderCircle className="activity-spin" size={16}/>:<ActivityIcon size={16}/>}
     <span aria-live="polite">{running?status:'Execution activity'}</span>
     <small>{steps.length?steps.length+(steps.length===1?' tool':' tools'):running?'':'No tools'}{failed?' · '+failed+' failed':''}{!running&&modelMs?' · model '+duration(modelMs):''}</small>
     <ChevronRight size={15} className={open?'rotate':''}/>
   </button>
   {open&&<div className="activity-body">
     {steps.map(s=><Step key={s.id} step={s} showResult={showResult} onInteract={()=>{interacted.current=true}}/>)}
     {running&&!active&&<div className="activity-wait"><LoaderCircle size={15} className="activity-spin"/> {awaitingModel?'Waiting for the model to respond…':'Preparing context and available tools…'}</div>}
     {!running&&modelCalls>0&&<small className="activity-model-time">{modelCalls} model {modelCalls===1?'request':'requests'} · {duration(modelMs)} measured model time</small>}
   </div>}
 </section>
}

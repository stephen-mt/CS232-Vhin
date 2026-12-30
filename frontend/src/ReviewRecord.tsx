import {useEffect,useState} from 'react'
import {api} from './api'
import {Select} from './Select'
import {ErrorMessage,type Row} from './ui'

type Candidate={name:string;value:string|null;evidence_id:string|null;representation:string|null;quote:string|null}
export function ReviewRecord({row,run,inspect,busy,onReview}:{row:Row;run:Row;inspect:(id:string)=>void;busy:boolean;onReview:(doc:string,decision:string,candidates?:Candidate[])=>Promise<void>}){
 const [editing,setEditing]=useState(false),[entries,setEntries]=useState<Row[]>([]),[values,setValues]=useState<Candidate[]>([]),[error,setError]=useState(''),[loading,setLoading]=useState(false)
 useEffect(()=>{setEditing(false)},[run.id,row.reviewed_at])
 async function edit(){
   setLoading(true);setError('')
   try{
     const evidence=await api<Row[]>('/extractions/'+run.id+'/review/'+row.document_id+'/sources');setEntries(evidence)
     setValues(run.request.fields.map((f:Row)=>{
       const source=row.fields.find((c:Row)=>c.name===f.name)?.source
       return {name:f.name,value:source?.literal??null,evidence_id:source?.evidence_id??null,representation:source?.representation??null,quote:source?.quote??null}
     }));setEditing(true)
   }catch(e:any){setError(e.message)}finally{setLoading(false)}
 }
 function patch(i:number,data:Partial<Candidate>){setValues(v=>v.map((c,j)=>i===j?{...c,...data}:c))}
 const content=(e:Row|undefined,k:string)=>e?.representations?.[k]||''
 const representations=(e?:Row)=>e?['raw_text','table_markdown',...(run.request.include_visual?['summary','chart_data']:[])].filter(k=>content(e,k).trim()):[]
 async function submit(decision:string,candidates?:Candidate[]){setError('');try{await onReview(row.document_id,decision,candidates)}catch(e:any){setError(e.message)}}
 const valid=values.every((c,i)=>c.value===null?!run.request.fields[i].required:!!(c.value.trim()&&c.evidence_id&&c.representation&&c.quote?.trim()))
 if(run.status!=='completed'||run.publication)return null
 return <div className="review-record">
 <p><strong>{row.review_decision==='include'?'Included':row.review_decision==='exclude'?'Excluded':row.status==='accepted'?'Needs review':'Rejected · correct or exclude'}</strong>{row.review_corrected?' · manually corrected':''}</p>
 <div className="actions wrap"><button disabled={busy||row.status!=='accepted'} onClick={()=>submit('include')}>Include record</button><button disabled={busy} onClick={()=>submit('exclude')}>Exclude</button><button disabled={busy||loading} onClick={edit}>{loading?'Loading…':'Correct fields'}</button></div>
 <ErrorMessage message={error}/>
 {editing&&<div className="review-editor"><p className="muted">Copy the exact source literal and quote. Corrected values must pass the same citation and type validation as model output.</p>
 {values.map((c,i)=>{
   const field=run.request.fields[i],entry=entries.find(e=>e.id===c.evidence_id),reps=representations(entry),source=entry&&c.representation?content(entry,c.representation):''
   return <section key={c.name} className="review-field"><h3>{c.name} · {field.type}</h3><small>{field.description}</small>
   {!field.required&&<label className="checkbox"><input type="checkbox" checked={c.value===null} onChange={e=>patch(i,e.target.checked?{value:null,evidence_id:null,representation:null,quote:null}:{value:''})}/> Missing (NULL)</label>}
   {(c.value!==null||field.required)&&<><label>Source value<input value={c.value??''} onChange={e=>patch(i,{value:e.target.value})}/></label>
   <label>Evidence region<Select searchable value={c.evidence_id||''} options={[{value:'',label:'Choose source evidence'},...entries.filter(e=>representations(e).length>0).map(e=>({value:e.id,label:'Page '+e.page_num+' · '+e.element_type,description:(Object.values(e.representations||{})[0] as string||'').slice(0,100)}))]} onChange={e=>{const selected=entries.find(r=>r.id===e.target.value);patch(i,{evidence_id:e.target.value||null,representation:representations(selected)[0]||null,quote:''})}}/></label>
   <label>Representation<Select value={c.representation||''} options={reps.map(r=>({value:r,label:r.replaceAll('_',' ')}))} onChange={e=>patch(i,{representation:e.target.value,quote:''})}/></label>
   {entry&&<><button onClick={()=>inspect(entry.id)}>Inspect original</button><pre className="review-source">{typeof source==='string'?source:''}</pre></>}
   <label>Exact source quote<textarea rows={3} value={c.quote??''} onChange={e=>patch(i,{quote:e.target.value})}/></label></>}
   </section>
 })}
 <div className="actions"><button disabled={busy} onClick={()=>setEditing(false)}>Cancel</button><button className="primary" disabled={busy||!valid} onClick={()=>submit('include',values)}>Save correction and include</button></div></div>}
 </div>
}

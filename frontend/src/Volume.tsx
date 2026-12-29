import {useEffect,useState} from 'react'
import {FolderOpen,Upload,RefreshCw,ArrowRight,ChevronLeft,ChevronRight,X} from 'lucide-react'
import {api} from './api'
import {Select} from './Select'
import {Badge,Empty,ErrorMessage,Spinner,bytes,type Row} from './ui'

export function VolumeInbox({docs,onQueued,askAgent,chatAvailable}:{docs:Row[];onQueued:(id:string)=>void;askAgent:()=>void;chatAvailable:boolean}){
 const [report,setReport]=useState<Row|null>(null),[offset,setOffset]=useState(0),[file,setFile]=useState<File|null>(null),[selected,setSelected]=useState<Row|null>(null)
 const [method,setMethod]=useState(''),[preview,setPreview]=useState(''),[previewError,setPreviewError]=useState(false),[loading,setLoading]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[revision,setRevision]=useState(0)
 useEffect(()=>{
   let active=true;setLoading(true);setError('')
   api('/volume/files?offset='+offset).then(r=>{if(active){if(offset&&offset>=r.total){setOffset(Math.max(0,Math.floor((r.total-1)/20)*20))}else setReport(r)}}).catch(e=>{if(active){setError(e.message);setReport(null)}}).finally(()=>{if(active)setLoading(false)})
   return()=>{active=false}
 },[offset,revision])
 async function inspect(name:string){
   setBusy(true);setError('');setSelected(null);setMethod('');setPreview('');setPreviewError(false)
   try{setSelected(await api('/volume/inspect',{name}))}catch(e:any){setError(e.message)}finally{setBusy(false)}
 }
 const fileError=file?(file.size===0?'The file is empty.':file.size>20*1024*1024?'File exceeds 20 MiB.':!/\.(pdf|png|jpe?g)$/i.test(file.name)?'Choose a PDF, PNG or JPEG.':''):''
 const versions=(row:Row)=>docs.filter(d=>d.sha256===row.sha256)
 const existing=selected&&versions(selected).find(d=>d.strategy===method)
 async function stage(e:React.FormEvent){
   e.preventDefault();if(!file||fileError||busy)return;const form=e.currentTarget as HTMLFormElement
   setBusy(true);setError('')
   try{const f=new FormData();f.append('file',file);const r=await api('/volume/files',f);setFile(null);form.reset();setRevision(v=>v+1);await inspect(r.name)}
   catch(e:any){setError(e.message)}finally{setBusy(false)}
 }
 async function queue(){
   if(!selected||!method)return;setBusy(true);setError('')
   try{const r=await api('/volume/process',{name:selected.name,sha256:selected.sha256,strategy:method});setSelected(null);setRevision(v=>v+1);onQueued(r.id)}
   catch(e:any){setError(e.message)}finally{setBusy(false)}
 }
 return <section className="panel volume-panel">
   <div className="toolbar"><h2><FolderOpen size={18}/> Volume inbox <small>{report?.total??0}</small></h2><button className="iconbtn" onClick={()=>setRevision(v=>v+1)} aria-label="Refresh inbox" disabled={busy||loading}><RefreshCw size={16}/></button><button disabled={!chatAvailable||busy} onClick={askAgent} title={!chatAvailable?'Configure Gemini chat first':'Open a new processing conversation'}>Process with agent <ArrowRight size={15}/></button></div>
   <div className="volume-intake"><div><p>Stage files without processing. Choose a method when ready.</p><small className="mono">/data/volume/inbox</small></div><form onSubmit={stage} className="actions"><input aria-label="Stage source file" disabled={busy} type="file" accept=".pdf,.png,.jpg,.jpeg" onChange={e=>setFile(e.target.files?.[0]||null)}/><button type="submit" className="primary" disabled={!file||!!fileError||busy}><Upload size={15}/> Stage file</button>{fileError&&<small className="error-text">{fileError}</small>}</form></div>
   <ErrorMessage message={error}/>
   {loading?<Spinner label="Reading volume…"/>:!report&&error?null:!report?.results?.length?<Empty title="Inbox is empty">Stage a file or copy one into the shared volume.</Empty>:<div className="table-wrap"><table><thead><tr><th>File</th><th>Size</th><th>Processing versions</th><th aria-label="Actions"/></tr></thead><tbody>{report.results.map((r:Row)=><tr key={r.name}><td><strong>{r.name}</strong>{r.error&&<small className="error-text">{r.error}</small>}</td><td>{bytes(r.size)}</td><td>{versions(r).length?<div className="actions wrap">{versions(r).map((v:Row)=><span key={v.id} className="volume-version">{v.strategy} <Badge value={v.status}/></span>)}</div>:<span className="muted">Not processed</span>}</td><td><button disabled={busy||!!r.error} onClick={()=>inspect(r.name)}>Inspect</button></td></tr>)}</tbody></table></div>}
   {report&&report.total>20&&<div className="toolbar"><button disabled={!offset||loading} aria-label="Previous inbox page" onClick={()=>setOffset(v=>Math.max(0,v-20))}><ChevronLeft size={15}/></button><small>{offset+1}–{Math.min(offset+20,report.total)} of {report.total}</small><button disabled={report.next_offset==null||loading} aria-label="Next inbox page" onClick={()=>setOffset(report.next_offset)}><ChevronRight size={15}/></button></div>}
   {selected&&<div className="volume-inspect">
       <div className="actions"><h3>{selected.name}</h3><button className="iconbtn" style={{marginLeft:'auto'}} aria-label="Close source inspection" disabled={busy} onClick={()=>setSelected(null)}><X size={17}/></button></div>
       <div className="actions wrap"><Badge value={selected.mime==='application/pdf'?'PDF':'Image'}/><span>{selected.pages} page(s)</span><span>{bytes(selected.size)}</span>{selected.width&&<span>{selected.width} × {selected.height} pixels</span>}</div>
       {!!selected.sample_pages?.length&&<div className="table-wrap"><table><thead><tr><th>Sample page</th><th>Text characters</th><th>Image placements</th><th>Vector paths</th></tr></thead><tbody>{selected.sample_pages.map((p:Row)=><tr key={p.page}><td>{p.page}</td><td>{p.text_characters}</td><td>{p.image_placements}</td><td>{p.vector_paths}</td></tr>)}</tbody></table></div>}
       <div className="actions"><Select aria-label="Source preview page" value={preview} placeholder="Preview a page" options={Array.from({length:selected.pages},(_,i)=>({value:String(i+1),label:'Page '+(i+1)}))} onChange={e=>{setPreview(e.target.value);setPreviewError(false)}}/>{preview&&<button onClick={()=>setPreview('')}>Hide preview</button>}</div>
       {preview&&(previewError?<p className="notice">Preview unavailable. Inspect the original again to verify the source.</p>:<img onError={()=>setPreviewError(true)} className="volume-preview" alt={'Original source page '+preview} src={'/api/volume/preview?'+new URLSearchParams({name:selected.name,sha256:selected.sha256,page:preview})}/>)}
       <label>Processing method<Select aria-label="Choose volume processing method" disabled={busy} value={method} placeholder="Choose a method" rich options={selected.methods.map((m:Row)=>({value:m.value,label:m.label,description:m.available?m.description:m.unavailable_reason,disabled:!m.available}))} onChange={e=>setMethod(e.target.value)}/></label>
       <small>Text, layout, OCR, vision and rasterization are separate processing choices. Markdown is saved automatically after extraction.</small>
       <div className="actions"><button className="primary" disabled={busy||!method} onClick={queue}>{existing?"Open existing extraction":"Queue processing"} <ArrowRight size={15}/></button><button disabled={busy} onClick={()=>setSelected(null)}>Cancel</button></div>
   </div>}
 </section>
}

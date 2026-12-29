import {useEffect,useRef,useState} from 'react'
import {FileText,Upload,Download,RefreshCw,Files,Eye,X,ArrowRight} from 'lucide-react'
import {api} from './api'
import {Select} from './Select'
import {Badge,Empty,ErrorMessage,Heading,Spinner,FilterInput,fmt,bytes,type Row} from './ui'
import {processing} from './methods'

export function Documents({docs,refresh,inspect,health,navigate}:{docs:Row[];refresh:()=>Promise<void>;inspect:(id:string)=>void;health:Row;navigate:(id:string)=>void}){
 const [upload,setUpload]=useState(false),[file,setFile]=useState<File|null>(null),[strategy,setStrategy]=useState('layout')
 const [busy,setBusy]=useState(false),[error,setError]=useState(''),[selected,setSelected]=useState(''),[regions,setRegions]=useState<Row[]>([]),[filter,setFilter]=useState(''),[loading,setLoading]=useState(false),[page,setPage]=useState(''),[regionType,setRegionType]=useState('')
 const current=docs.find(d=>d.id===selected),request=useRef(0)
 const status=current?.status
 useEffect(()=>{
   const seq=++request.current;setRegions([]);setPage('');setRegionType('')
   if(!selected||status!=='ready'){setLoading(false);return}
   setLoading(true)
   api<Row[]>('/documents/'+selected+'/evidence').then(rows=>{if(seq===request.current)setRegions(rows)}).catch(e=>{if(seq===request.current)setError(e.message)}).finally(()=>{if(seq===request.current)setLoading(false)})
   return()=>{request.current++}
 },[selected,status])
 async function submit(e:React.FormEvent){
   e.preventDefault();if(!file||busy)return;setBusy(true);setError('')
   try{const f=new FormData();f.append('file',file);f.append('strategy',strategy);const result=await api('/documents',f);setUpload(false);setFile(null);setSelected(result.id);await refresh()}
   catch(e:any){setError(e.message)}finally{setBusy(false)}
 }
 const filtered=docs.filter(d=>d.filename.toLowerCase().includes(filter.toLowerCase()))
 const displayed=regions.filter(r=>(!page||String(r.page_num)===page)&&(!regionType||r.element_type===regionType))
 return <>
   <Heading title="Documents" description="Upload, process and inspect source files." action={<button className="primary" onClick={()=>setUpload(v=>!v)}><Upload size={16}/> Upload document</button>}/>
   {upload&&<form className="panel upload-panel" onSubmit={submit}>
     <div className="actions"><h2>New document</h2><button className="iconbtn" style={{marginLeft:'auto'}} type="button" aria-label="Close upload" onClick={()=>setUpload(false)}><X size={18}/></button></div>
     <label className="upload-preview">Source file<input required type="file" accept=".pdf,.png,.jpg,.jpeg" onChange={e=>setFile(e.target.files?.[0]||null)} /><small>PDF, PNG or JPEG · up to 20 MiB</small></label>
     <label>Processing method<Select aria-label="Processing method" value={strategy} options={processing.map(p=>({...p,disabled:p.value==='vision'&&!health.providers?.vision,description:p.value==='vision'&&!health.providers?.vision?'Gemini vision is not configured.':p.description}))} rich onChange={e=>setStrategy(e.target.value)}/></label>
     <div className="actions"><button type="button" onClick={()=>setUpload(false)}>Cancel</button><button className="primary" disabled={!file||busy||(strategy==='vision'&&!health.providers?.vision)}>{busy?'Uploading…':'Process document'}</button></div>
   </form>}
   <ErrorMessage message={error}/>
   <section className="panel">
     <div className="toolbar"><h2>Library <span className="muted">{docs.length}</span></h2><FilterInput label="Filter documents" placeholder="Filter by name" value={filter} onChange={setFilter}/><button className="iconbtn" aria-label="Refresh documents" title="Refresh documents" onClick={refresh}><RefreshCw size={16}/></button></div>
     {!docs.length?<Empty icon={<Files size={24}/>} title="Add your first document" action={<button className="primary" onClick={()=>setUpload(true)}><Upload size={15}/> Upload document</button>}>Upload an image or PDF to build your searchable evidence library.</Empty>:!filtered.length?<Empty title="No matching documents">Try a different filename.</Empty>:<div className="table-wrap"><table className="library-table"><thead><tr><th>Name</th><th>Processing</th><th>Status</th><th>Pages</th><th>Evidence</th><th aria-label="Actions"/></tr></thead><tbody>
       {filtered.map(d=><tr key={d.id} className={selected===d.id?'selected':''}>
         <td><button className="link-button" onClick={()=>setSelected(d.id)}><FileText size={17}/>{d.filename}</button></td>
         <td>{processing.find(p=>p.value===d.strategy)?.label||d.strategy}</td>
         <td><Badge value={d.processing?.quality==='partial'&&d.status==='ready'?'partial':d.status}/>{d.status==='processing'&&<small>{d.stage} · {d.progress}%</small>}{d.error&&<small className="error-text">{d.error}</small>}</td>
         <td>{fmt(d.pages)}</td><td>{fmt(d.evidence_count)}</td>
         <td><div className="actions"><a title="Download original" aria-label={'Download '+d.filename} href={'/api/documents/'+d.id+'/source'}><Download size={16}/></a>{d.status==='failed'&&<button onClick={async()=>{try{await api('/documents/'+d.id+'/retry',{});await refresh()}catch(e:any){setError(e.message)}}}>Retry</button>}</div></td>
       </tr>)}
     </tbody></table></div>}
   </section>
   {current&&<section className="panel document-detail">
     <div className="document-detail-head"><FileText size={22}/><div><h2>{current.filename}</h2><small>{processing.find(p=>p.value===current.strategy)?.label}</small></div><Badge value={current.status}/><button className="iconbtn" aria-label="Close document details" onClick={()=>setSelected('')}><X size={17}/></button></div>
     <div className="document-meta"><span><strong>{fmt(current.pages)}</strong> pages</span><span><strong>{fmt(current.evidence_count)}</strong> evidence items</span>{current.processing&&<><span><strong>{fmt(current.processing.elapsed_seconds)} s</strong> processing</span><span><strong>{bytes(current.processing.asset_bytes)}</strong> assets</span></>}</div>
     {current.processing?.quality==='partial'&&<p className="notice">Some regions could not be extracted or enriched. Available evidence remains inspectable.</p>}
     {current.status==='ready'&&<div className="fields" style={{padding:'0 16px'}}><label>Page<Select aria-label="Filter page" value={page} options={[{value:'',label:'All pages'},...Array.from(new Set(regions.map(r=>r.page_num))).sort((a,b)=>a-b).map(n=>({value:String(n),label:'Page '+n}))]} onChange={e=>setPage(e.target.value)}/></label><label>Evidence type<Select aria-label="Evidence type" value={regionType} options={[{value:'',label:'All types'},...Array.from(new Set(regions.map(r=>r.element_type))).sort().map(t=>({value:t,label:t.replaceAll('_',' ')}))]} onChange={e=>setRegionType(e.target.value)}/></label><div className="actions"><button onClick={()=>navigate('search')}>Search library <ArrowRight size={15}/></button></div></div>}
     {loading?<Spinner label="Loading evidence…"/>:!displayed.length?<Empty title={current.status==='ready'?'No evidence in this view':'Waiting for evidence'}>{current.status==='failed'?'Retry processing from the library.':current.status==='ready'?'Change the page or type filter.':'Evidence appears when processing finishes.'}</Empty>:<div className="table-wrap"><table><thead><tr><th>Page</th><th>Type</th><th>Content</th><th aria-label="Inspect"/></tr></thead><tbody>{displayed.map(r=><tr key={r.id}><td>{r.page_num}</td><td>{r.element_type.replaceAll('_',' ')}</td><td className="snippet">{r.table_markdown||r.summary||r.raw_text||'Original page image'}</td><td><button onClick={()=>inspect(r.id)}><Eye size={15}/> Inspect</button></td></tr>)}</tbody></table></div>}
   </section>}
 </>
}

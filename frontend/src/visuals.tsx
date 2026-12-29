import { lazy, Suspense, useEffect, useState } from 'react'
import { Download, FileText } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { api } from './api'
import { ErrorMessage, Spinner, type Row } from './ui'
const LazyChart=lazy(()=>import('./charts').then(m=>({default:m.Chart})))
export function Chart({spec}:{spec:Row}){return <Suspense fallback={<Spinner label="Loading chart…"/>}><LazyChart spec={spec}/></Suspense>}
export function Evidence({id}:{id:string}){
 const [e,setE]=useState<Row|null>(null),[error,setError]=useState(''),[attempt,setAttempt]=useState(0),[pageError,setPageError]=useState(false)
 useEffect(()=>{let active=true;setE(null);setError('');setPageError(false);api('/evidence/'+id).then(v=>{if(active)setE(v)}).catch(x=>{if(active)setError(x.message)});return()=>{active=false}},[id,attempt])
 if(error)return <><ErrorMessage message={error}/><button onClick={()=>setAttempt(x=>x+1)}>Retry</button></>
 if(!e)return <Spinner label="Loading evidence…"/>
 const box=e.bbox
 return <div className="evidence"><div className="evidence-title"><FileText size={19}/><div><strong>{e.filename}</strong><small>Page {e.page_num} · {String(e.element_type).replaceAll('_',' ')}</small></div></div>
 {e.page_image_path&&!pageError?<><div className="pageimg"><img src={'/api/evidence/'+id+'/image/page'} alt={'Original page '+e.page_num} onError={()=>setPageError(true)}/>{box&&<div className="bounding" style={{left:box[0]*100+'%',top:box[1]*100+'%',width:(box[2]-box[0])*100+'%',height:(box[3]-box[1])*100+'%'}}/>}</div><a className="subtle-link" href={'/api/evidence/'+id+'/image/page'} target="_blank" rel="noreferrer"><Download size={14}/> Open page image</a></>:<p className="muted">{pageError?'Page preview unavailable.':'No page image in this parsed source.'}</p>}
 {e.crop_image_path&&<details><summary>Region crop</summary><img className="crop" src={'/api/evidence/'+id+'/image/crop'} alt="Evidence region"/></details>}
 {e.table_markdown&&<section><h3>Table structure</h3><div className="markdown"><ReactMarkdown remarkPlugins={[remarkGfm]}>{e.table_markdown}</ReactMarkdown></div></section>}
 {e.table_html&&<details><summary>HTML representation</summary><pre className="json">{e.table_html}</pre></details>}
 {e.summary&&<section><h3>Visual description</h3><p className="pre">{e.summary}</p></section>}
 {e.chart_data&&<section><h3>Chart data</h3><p className="muted">Model transcription · check against the original image</p>{e.chart_data.title&&<strong>{e.chart_data.title}</strong>}<p className="muted">{[e.chart_data.kind,e.chart_data.x_label,e.chart_data.y_label,e.chart_data.unit].filter(Boolean).join(' · ')}</p><div className="table-wrap"><table><thead><tr><th>Series</th><th>Category</th><th>Value</th></tr></thead><tbody>{e.chart_data.series.flatMap((s:Row,i:number)=>s.points.map((p:Row,j:number)=><tr key={i+':'+j}><td>{s.name}</td><td>{p.category}</td><td>{p.value??'Unreadable'}</td></tr>))}</tbody></table></div></section>}
 {e.raw_text&&<details open={!e.table_markdown&&!e.summary}><summary>Extracted text</summary><p className="pre">{e.raw_text}</p></details>}
 <details><summary>Provenance</summary><p className="mono break">{e.id}</p>{box&&<p>Normalized bounds: {box.map((n:number)=>n.toFixed(3)).join(', ')}</p>}</details></div>
}

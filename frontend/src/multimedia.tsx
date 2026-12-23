import React,{useEffect,useRef,useState} from 'react'
import {BarChart3,BookOpen,ExternalLink,FileText,Upload} from 'lucide-react'
import * as echarts from 'echarts/core'
import {BarChart,LineChart,PieChart,ScatterChart} from 'echarts/charts'
import {GridComponent,TooltipComponent,LegendComponent} from 'echarts/components'
import {CanvasRenderer} from 'echarts/renderers'
import {api,post,display,type Dataset,type Domain,type Health,type Result} from './api'
echarts.use([BarChart,LineChart,PieChart,ScatterChart,GridComponent,TooltipComponent,LegendComponent,CanvasRenderer])
type ChartKind='bar'|'line'|'pie'|'donut'|'scatter'|'kpi'
export type ChartData={id:string,profile_id:string,kind:ChartKind,result_id:string,x:string|null,y:string,values:{label:string|number,value:number}[],truncated:boolean}
export function ChartView({result,initial}:{result:Result,initial?:ChartData|null}){
 const [kind,setKind]=useState<ChartKind>(initial?.kind||'bar'),[x,setX]=useState(initial?.x||result.columns[0]||''),[y,setY]=useState(initial?.y||result.columns[1]||result.columns[0]||'')
 const [data,setData]=useState<ChartData|null>(initial||null),[error,setError]=useState(''),[busy,setBusy]=useState(false)
 const ref=useRef<HTMLDivElement>(null)
 useEffect(()=>{if(!ref.current||!data||data.kind==='kpi')return
  const instance=echarts.init(ref.current)
  const base={color:['#176b54','#73a79a','#c7a46d','#5175ac','#9c758a'],tooltip:{trigger:'item' as const}}
  if(data.kind==='pie'||data.kind==='donut')instance.setOption({...base,series:[{type:'pie',radius:data.kind==='donut'?['42%','69%']:'65%',data:data.values.map(v=>({name:String(v.label),value:v.value}))}]})
  else if(data.kind==='scatter')instance.setOption({...base,grid:{left:52,right:20,top:25,bottom:55},xAxis:{type:'value',name:data.x},yAxis:{type:'value',name:data.y},series:[{type:'scatter',data:data.values.map(v=>[v.label,v.value])}]})
  else instance.setOption({...base,grid:{left:52,right:20,top:25,bottom:60},xAxis:{type:'category',data:data.values.map(v=>String(v.label)),axisLabel:{rotate:data.values.length>5?25:0}},yAxis:{type:'value',name:data.y},series:[{type:data.kind,data:data.values.map(v=>v.value)}]})
  const observer=new ResizeObserver(()=>instance.resize());observer.observe(ref.current)
  return()=>{observer.disconnect();instance.dispose()}
 },[data])
 async function create(){setBusy(true);setError('');setData(null);try{setData(await post<ChartData>('/charts',{result_id:result.id,kind,x:kind==='kpi'?null:x,y}))}catch(e){setError((e as Error).message)}finally{setBusy(false)}}
 return <div className="visualization"><div className="subhead"><BarChart3 size={16}/> Visualize executed result</div>
  <div className="chart-inputs"><label>Chart<select value={kind} onChange={e=>{setKind(e.target.value as ChartKind);setData(null)}}>{(['bar','line','pie','donut','scatter','kpi'] as const).map(k=><option value={k} key={k}>{k.toUpperCase()}</option>)}</select></label>{kind!=='kpi'&&<label>X field<select value={x} onChange={e=>{setX(e.target.value);setData(null)}}>{result.columns.map(c=><option key={c}>{c}</option>)}</select></label>}<label>Y field<select value={y} onChange={e=>{setY(e.target.value);setData(null)}}>{result.columns.map(c=><option key={c}>{c}</option>)}</select></label><button className="secondary" disabled={busy} onClick={create}>{busy?'Validating…':'Render'}</button></div>
  {error&&<p className="notice" role="alert">{error}</p>}
  {data&&(data.kind==='kpi'?<div className="kpi"><span>{data.y}</span><strong>{new Intl.NumberFormat().format(data.values[0].value)}</strong></div>:<div className="chart-canvas" ref={ref} role="img" aria-label={data.kind+' chart of '+data.y+' by '+data.x}/>)}
  {data&&<div className="result-footer">Chart {data.id.slice(0,10)} · source result {data.result_id.slice(0,10)}{data.truncated?' · plotted returned rows only':''}</div>}
 </div>
}
type Doc={id:string,filename:string,status:string,extraction_status?:string,page_count?:number,pages?:{page:number,blocks:{kind:string,text:string}[]}[],source?:string,dataset_id?:string,error?:string}
type Page={name:string,display_name:string,domain:string,state:string,body?:string}
export function Documents({datasets,health,setError}:{datasets:Dataset[],health:Health|null,setError:(s:string)=>void}){
 const [docs,setDocs]=useState<Doc[]>([]),[selected,setSelected]=useState<Doc|null>(null),[dataset,setDataset]=useState(''),[confirmed,setConfirmed]=useState(false),[busy,setBusy]=useState(false)
 async function refresh(){try{setDocs(await api<Doc[]>('/documents'))}catch(e){setError((e as Error).message)}}
 useEffect(()=>{void refresh()},[])
 async function select(id:string){try{setSelected(await api<Doc>('/documents/'+id));setConfirmed(false);setDataset('')}catch(e){setError((e as Error).message)}}
 async function upload(file:File){setBusy(true);try{const body=new FormData();body.append('file',file);setSelected(await api<Doc>('/documents/upload',{method:'POST',body}));setConfirmed(false);setDataset('')}catch(e){setError((e as Error).message)}finally{setBusy(false);void refresh()}}
 async function sync(){if(!selected||!confirmed)return;setBusy(true);try{setSelected(await post<Doc>('/documents/'+selected.id+'/sync',{dataset_id:dataset,confirmed}));setConfirmed(false);await refresh()}catch(e){setError((e as Error).message)}finally{setBusy(false)}}
 return <div className="datasetgrid"><section className="panel"><div className="panelhead"><div><FileText size={18}/><b>PDF documents</b></div><label className={'upload-btn '+(busy?'disabled':'')}><Upload size={15}/>{busy?'Processing…':'Upload PDF'}<input type="file" accept=".pdf,application/pdf" disabled={busy} onChange={e=>{const f=e.target.files?.[0];if(f)void upload(f);e.target.value=''}}/></label></div>
 <p className="doc-note">Text and tables extracted by Docling. 20 MiB / 30 pages; scanned-only PDFs are unsupported.</p>
 {docs.map(d=><button className={'datasetrow '+(selected?.id===d.id?'active':'')} onClick={()=>select(d.id)} key={d.id}><FileText size={19}/><div><b>{d.filename}</b><small>{d.status.replaceAll('_',' ')} · {d.page_count??0} pages</small></div></button>)}
 {!docs.length&&<div className="doc-note">Upload a PDF to inspect the extracted evidence.</div>}</section>
 <section className="panel"><div className="panelhead"><div><BookOpen size={18}/><b>{selected?.filename||'Page evidence'}</b></div>{selected&&<a className="linkbtn" href={'/api/documents/'+selected.id+'/file'} target="_blank" rel="noreferrer">Original PDF <ExternalLink size={14}/></a>}</div>
 {selected?<div className="formbody"><div className="notice">{selected.status.replaceAll('_',' ')}{selected.error?' · '+selected.error:''}</div>
 {selected.pages?.map(p=><article className="doc-page" key={p.page}><a href={'/api/documents/'+selected.id+'/file#page='+p.page} target="_blank" rel="noreferrer">Page {p.page} <ExternalLink size={13}/></a>{p.blocks.map((b,i)=>b.kind==='table'?<pre key={i} className="doc-table">{b.text}</pre>:<p key={i}>{b.text}</p>)}</article>)}
 {selected.status==='review_required'&&<><label>Link to readable dataset<select value={dataset} onChange={e=>setDataset(e.target.value)}><option value="">Choose a dataset</option>{datasets.map(d=><option value={d.id} key={d.id}>{d.id}</option>)}</select></label><label className="dataset-option"><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/> I reviewed the extracted text and tables; publish as native Unity snippets.</label><button className="primary" disabled={busy||!confirmed||!dataset||!health?.admin_configured||selected.extraction_status!=='success'} onClick={sync}>{busy?'Syncing…':'Sync reviewed evidence'}</button></>}
 {selected.source&&<div className="notice success">Native source {selected.source} · {selected.dataset_id}</div>}</div>:<div className="doc-note">Select a PDF to review its source pages.</div>}</section></div>
}
export function KnowledgePages({health,setError}:{health:Health|null,setError:(s:string)=>void}){
 const [pages,setPages]=useState<Page[]>([]),[domain,setDomain]=useState(''),[domains,setDomains]=useState<Domain[]>([]),[title,setTitle]=useState(''),[body,setBody]=useState(''),[busy,setBusy]=useState(false),[selected,setSelected]=useState<string|null>(null),[confirmed,setConfirmed]=useState(false)
 async function load(){try{setPages(await api<Page[]>('/knowledge/pages'))}catch(e){setError((e as Error).message)}}
 useEffect(()=>{if(health?.admin_configured)void load()},[health?.admin_configured])
 useEffect(()=>{let alive=true;api<{domains:Domain[]}>("/knowledge/domains").then(x=>{if(alive)setDomains(x.domains)}).catch(e=>{if(alive)setError(e.message)});return()=>{alive=false}},[setError])
 async function draft(){setBusy(true);try{await post('/knowledge/drafts',{domain,title,body});setTitle('');setBody('');await load()}catch(e){setError((e as Error).message)}finally{setBusy(false)}}
 async function publish(page:Page){setBusy(true);try{await post('/knowledge/pages/'+page.name.split('/').pop()+'/publish',{confirmed});setSelected(null);setConfirmed(false);await load()}catch(e){setError((e as Error).message)}finally{setBusy(false)}}
 return <div className="datasetgrid"><section className="panel"><div className="panelhead"><div><BookOpen size={18}/><b>Create native draft</b></div></div><div className="formbody"><label>Domain<select value={domain} onChange={e=>setDomain(e.target.value)}><option value="">Select native domain</option>{domains.map(d=><option key={d.name} value={d.name}>{d.display_name||d.name}</option>)}</select></label><label>Title<input value={title} onChange={e=>setTitle(e.target.value)}/></label><label>Business definition<textarea rows={5} value={body} onChange={e=>setBody(e.target.value)}/></label><button className="primary" disabled={busy||!health?.admin_configured||!domain||!title.trim()||!body.trim()} onClick={draft}>Save draft</button><p className="notice">Only reviewed human-authored knowledge is published. Chat content is not promoted automatically.</p></div></section>
 <section className="panel"><div className="panelhead"><div><FileText size={18}/><b>Native knowledge pages</b></div></div>{pages.map(p=><article key={p.name} className="knowledgeitem"><div className="knowledge-meta"><span>{p.domain}</span><span>{p.state}</span></div><h3>{p.display_name}</h3><p>{p.body}</p>{p.state==='DRAFT'&&(selected===p.name?<div className="formbody"><label className="dataset-option"><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/> I reviewed this definition.</label><button className="primary" disabled={!confirmed||busy} onClick={()=>publish(p)}>Publish reviewed draft</button></div>:<button className="secondary" onClick={()=>{setSelected(p.name);setConfirmed(false)}}>Review</button>)}</article>)}{!pages.length&&<p className="doc-note">No native pages available.</p>}</section></div>
}

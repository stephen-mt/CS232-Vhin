import {useState} from 'react'
import {Search,Database,Eye,FileText} from 'lucide-react'
import {api} from './api'
import {Select} from './Select'
import {IndexCoverage} from './IndexCoverage'
import {methods,rankers,selection,addDocumentVersion} from './methods'
import {bytes,Empty,ErrorMessage,Heading,fmt,Spinner,FilterInput,type Row} from './ui'
export function Retrieval({docs,inspect,health,navigate}:{docs:Row[];inspect:(id:string)=>void;health:Row;navigate:(id:string)=>void}){
 const [strategy,setStrategy]=useState('structure'),[ranker,setRanker]=useState('bm25'),[page,setPage]=useState(false),[doc,setDoc]=useState<string[]>([]),[query,setQuery]=useState('')
 const [result,setResult]=useState<Row|null>(null),[index,setIndex]=useState<Row|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(''),[submitted,setSubmitted]=useState('')
 const cfg=selection(strategy,ranker,page,doc),ready=docs.filter(d=>d.status==='ready')
 const unavailable=cfg.ranker==='maxsim'?!health.native_visual?.enabled:cfg.ranker!=='bm25'&&!health.providers?.embedding
 function changed(){setResult(null);setIndex(null);setError('')}
 async function run(action:string){
   if(busy||unavailable||!ready.length||(action==='search'&&!query.trim()))return
   setError('');setBusy(action)
   try{if(action!=='search'){setIndex(null);setIndex(await api('/index',{...cfg,rebuild:action==='rebuild'}))}else{setResult(null);setSubmitted(query.trim());setResult(await api('/search',{...cfg,query:query.trim(),top_k:5}))}}
   catch(e:any){setError(e.message)}finally{setBusy('')}
 }
 return <>
   <Heading title="Search" description="Find evidence using an explicitly selected retrieval method."/>
   <section className="panel search-controls">
     <form className="search-form" onSubmit={e=>{e.preventDefault();run('search')}}><FilterInput label="Search query" placeholder="Find a fact, table, figure or policy…" value={query} onChange={setQuery}/><button className="primary" disabled={!!busy||!query.trim()||!ready.length||unavailable}><Search size={16}/>{busy==='search'?'Searching…':'Search'}</button></form>
     <div className="fields">
       <label>Document scope<Select aria-label="Document scope" disabled={!!busy} value="" searchable options={[{value:'',label:doc.length?'Select another document':'Active documents'},...ready.filter(d=>!doc.includes(d.id)).map(d=>({value:d.id,label:d.filename,description:d.strategy+' · v'+(d.generation||1)+(d.active?' · active':'')+(doc.some(id=>ready.find(x=>x.id===id)?.sha256===d.sha256)?' · Replace selected version':'')}))]} onChange={e=>{if(e.target.value){setDoc(old=>addDocumentVersion(old,e.target.value,ready as {id:string;sha256:string}[]));changed()}}}/></label>
       <label>Representation<Select aria-label="Representation" disabled={!!busy} options={methods} value={strategy} onChange={e=>{setStrategy(e.target.value);changed()}}/></label>
       <label>Ranking<Select aria-label="Ranking algorithm" disabled={!!busy} options={strategy==='native'?[{value:'maxsim',label:'MaxSim'}]:rankers} value={cfg.ranker} onChange={e=>{setRanker(e.target.value);changed()}}/></label>
     </div>
     {!doc.length&&<small className="muted">One active version per source. Select historical versions for comparison.</small>}
     {!!doc.length&&<div className="actions wrap"><span className="muted">Selected versions:</span>{doc.map(id=><button type="button" key={id} disabled={!!busy} onClick={()=>{setDoc(old=>old.filter(x=>x!==id));changed()}}>{ready.find(d=>d.id===id)?.filename||'Unavailable'} · {ready.find(d=>d.id===id)?.strategy} ×</button>)}<button type="button" disabled={!!busy} onClick={()=>{setDoc([]);changed()}}>Clear selection</button></div>}
     <div className="actions wrap" style={{justifyContent:'space-between'}}>{strategy!=='native'?<label className="checkbox"><input type="checkbox" disabled={!!busy} checked={page} onChange={e=>{setPage(e.target.checked);changed()}}/> Fuse region and page ranks</label>:<span className="muted">Native retrieval ranks original pages.</span>}{cfg.ranker!=='bm25'&&<div className="actions wrap"><button type="button" disabled={!!busy||!ready.length||unavailable} onClick={()=>run('index')}><Database size={15}/>{busy==='index'?'Building index…':'Update missing index'}</button><button type="button" title="Re-encode selected evidence; original files are preserved" disabled={!!busy||!ready.length||unavailable} onClick={()=>run('rebuild')}>{busy==='rebuild'?'Rebuilding…':'Rebuild index'}</button></div>}</div>
     {unavailable&&<p className="notice">{strategy==='native'?'Enable the native visual Compose override to use MaxSim.':'Configure an embedding model for dense or hybrid ranking.'}</p>}
     <IndexCoverage config={cfg} docs={docs} revision={index} enabled={!unavailable}/>
     {index&&<p className="notice">{index.indexed? (index.rebuilt?"Index rebuilt":"Index complete"):"No eligible evidence for this representation"} · {fmt(index.indexed)} items · {fmt(index.index_seconds)} s · {bytes(index.vector_bytes)}</p>}
   </section>
   <ErrorMessage message={error}/>
   {busy==='search'?<section className="panel"><Spinner label="Retrieving evidence…"/></section>:result?<section className="panel">
     <div className="toolbar"><h2>{result.results.length} matches</h2><span className="muted">{fmt(result.total_query_ms)} ms · {fmt(result.candidate_count)} candidates</span></div>
     <div className="toolbar"><span className="muted">Query</span><strong style={{overflowWrap:'anywhere',whiteSpace:'normal'}}>{submitted}</strong><span className="badge" style={{marginLeft:'auto'}}>{result.strategy} / {result.ranker}</span></div>
     {result.warning&&<p className="notice">{result.warning}</p>}
     {!result.results.length?<Empty title="No matching evidence">Try a different query or document.</Empty>:result.results.map((r:Row)=><div className="hit" key={r.id}>
       {r.crop_image_path||r.element_type==='page_image'?<img loading="lazy" className="hit-thumb" src={'/api/evidence/'+r.id+'/image/'+(r.crop_image_path?'crop':'page')} alt="Evidence preview"/>:<span className="empty-icon"><FileText size={20}/></span>}
       <div className="hit-body"><button className="link-button" onClick={()=>inspect(r.id)}>{r.filename}</button><small>{r.processing_strategy} · Page {r.page_num??"—"} · {r.element_type.replaceAll('_',' ')} · Score {fmt(r.score)}</small><p>{(r.table_markdown||r.raw_text||r.summary||'Original page image').slice(0,450)}</p></div>
       <button aria-label={'Inspect evidence on page '+r.page_num} onClick={()=>inspect(r.id)}><Eye size={16}/> Inspect</button>
     </div>)}
   </section>:<section className="panel"><Empty icon={<Search size={24}/>} title={ready.length?'Search the library':'No ready documents'} action={!ready.length&&<button onClick={()=>navigate('documents')}>Go to documents</button>}>{ready.length?'Enter a query to retrieve ranked evidence.':'Process a document before searching.'}</Empty></section>}
 </>
}

import {useEffect,useRef,useState} from 'react'
import {Plus,Send,Download,Database,MessageSquare,ArrowRight,SlidersHorizontal,FileText,Network,ChartNoAxesCombined,Square,Trash2} from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import {api,stream} from './api'
import {Activity} from './Activity'
import {Select} from './Select'
import {IndexCoverage} from './IndexCoverage'
import {methods,rankers,selection,addDocumentVersion} from './methods'
import {Chart} from './visuals'
import {AssetDetail} from './Ontology'
import {Badge,ErrorMessage,Heading,Spinner,FilterInput,Tabs,fmt,type Row} from './ui'



function QueryResult({sessionId,resultId,initialChart,initialResult}:{sessionId:string;resultId:string;initialChart?:Row;initialResult?:Row}){
 const [result,setResult]=useState<Row|null>(initialResult||null),[spec,setSpec]=useState<Row|null>(initialChart||null),[error,setError]=useState(''),[tab,setTab]=useState(initialChart&&initialChart.kind!=='table'?'chart':'table')
 const [x,setX]=useState(''),[y,setY]=useState(''),[kind,setKind]=useState('bar'),[chartBusy,setChartBusy]=useState(false)
 useEffect(()=>{
   let active=true;setError('');setResult(initialResult||null);setSpec(initialChart||null);setTab(initialChart&&initialChart.kind!=='table'?'chart':'table');setX('');setY('')
   if(!initialResult)api('/sessions/'+sessionId+'/results/'+resultId).then(r=>{if(active)setResult(r)}).catch(e=>{if(active)setError(e.message)})
   return()=>{active=false}
 },[sessionId,resultId,initialResult,initialChart])
 if(!result)return <div className="query-result">{error?<ErrorMessage message={error}/>:<Spinner label="Loading result…"/>}</div>
 const fields=(result.columns||[]).map((c:string)=>({value:c,label:c}))
 return <section className="query-result">
   <div className="toolbar"><h2><Database size={16}/> Query result</h2><small>{fmt(result.row_count)} rows{result.truncated?' · limited':''}</small><a className="subtle-link" title="Download CSV" href={'/api/sessions/'+sessionId+'/results/'+resultId+'/csv'}><Download size={15}/> CSV</a></div>
   {result.metric?<p className="muted">Standard metric · {result.metric.definition.name}</p>:
    result.metric_inputs?.length?<p className="muted">Custom analysis using {result.metric_inputs.map((input:Row)=>input.definition.name).join(', ')}</p>:
    result.analysis_kind==='custom_sql'?<p className="muted">Custom SQL</p>:null}
   <Tabs label="Query result" value={tab} onChange={setTab} tabs={[{id:'table',label:'Table'},{id:'chart',label:'Chart'},{id:'sql',label:'SQL'}]}/>
   {tab==='table'?<div className="table-wrap"><table><thead><tr>{result.columns.map((c:string,i:number)=><th key={i}>{c}</th>)}</tr></thead><tbody>{result.rows.map((r:any[],i:number)=><tr key={i}>{r.map((v,j)=><td key={j}>{v==null?'NULL':String(v)}</td>)}</tr>)}</tbody></table></div>:tab==='sql'?<pre className="sql">{result.sql}{result.sql_params?.length?'\nParameters: '+JSON.stringify(result.sql_params):''}</pre>:<>
     {spec&&spec.kind!=='table'&&<Chart spec={spec}/>}
     <details open={!spec}><summary>{spec?'Change visualization':'Configure visualization'}</summary><div className="fields" style={{paddingTop:12}}>
       <label>Chart type<Select aria-label="Chart type" value={kind} options={['bar','line','pie','donut','scatter','kpi'].map(k=>({value:k,label:k[0].toUpperCase()+k.slice(1)}))} onChange={e=>setKind(e.target.value)}/></label>
       {kind!=='kpi'&&<label>X field<Select aria-label="X field" value={x} options={[{value:'',label:'Select field'},...fields]} onChange={e=>setX(e.target.value)}/></label>}
       <label>Y field<Select aria-label="Y field" value={y} options={[{value:'',label:'Select field'},...fields]} onChange={e=>setY(e.target.value)}/></label>
       <button disabled={chartBusy||!y||(kind!=='kpi'&&(!x||y===x))} onClick={async()=>{setChartBusy(true);setError('');try{setSpec(await api('/sessions/'+sessionId+'/chart',{result_id:resultId,kind,x:kind==='kpi'?null:x,y}))}catch(e:any){setError(e.message)}finally{setChartBusy(false)}}}>{chartBusy?'Creating…':'Create chart'}</button>
     </div></details>
   </>}
   {tab==='sql'&&result.sanity_warnings?.length>0&&<p className="notice">{result.sanity_warnings.join(' · ').replaceAll('_',' ')}</p>}
   <ErrorMessage message={error}/>
 </section>
}

function Turn({t,sessionId,inspect,developerDetails}:{t:Row;sessionId:string;inspect:(id:string)=>void;developerDetails:boolean}){
 const [showResult,setShowResult]=useState(false),[partialResult,setPartialResult]=useState('')
 const running=t.status==='running'
 const error=t.error_kind||developerDetails?t.error:'The turn did not complete.'
 return <article className="turn">
   <div className="question">{t.question}</div>
   <div className="answer-label"><img src="/vhin.svg" alt="" width="23" height="23"/> Vhin</div>
   <Activity events={t.trace||[]} running={running} complete={t.status==='done'||!!t.answer} developerDetails={developerDetails} showResult={id=><QueryResult sessionId={sessionId} resultId={id}/>}/>
   {developerDetails&&t.error_kind&&<small>Failure type: {t.error_kind}{t.provider_status!=null?' · HTTP '+t.provider_status:''}</small>}
   {t.status==='partial'&&<p className="notice">Partial analysis{!t.answer&&error?' · '+error:''}</p>}
   {t.answer?<div className="markdown"><ReactMarkdown remarkPlugins={[remarkGfm]}>{t.answer}</ReactMarkdown></div>:t.status==='failed'?<ErrorMessage message={error||'The turn did not complete.'}/>:null}
   {t.grounding_status==='unverified'&&<p className="notice">This answer does not cite an inspected source or executed result.</p>}
   {!!t.processing_jobs?.length&&<div className="processing-jobs">{t.processing_jobs.map((job:Row)=><div className="processing-job" key={job.id}><div><strong>{job.filename}</strong><small>{job.strategy} · {job.stage}</small>{job.reason&&<small>{job.reason}</small>}</div><Badge value={job.status}/>{job.markdown?.status==='ready'&&<a className="subtle-link" href={'/api/documents/'+job.id+'/markdown'}><Download size={14}/> Markdown</a>}</div>)}<small>Job status at response time. Refresh in Documents or ask for current status.</small></div>}
   {t.warning&&<p className="notice">{t.warning}</p>}
   {!!t.evidence_ids?.length&&<div className="actions wrap">{t.evidence_ids.map((id:string,i:number)=><button key={id} onClick={()=>inspect(id)}><FileText size={14}/> Source {i+1}</button>)}</div>}
   {t.result_id&&<><button className="link-button" style={{justifySelf:'start'}} onClick={()=>setShowResult(v=>!v)}><ChartNoAxesCombined size={16}/>{showResult?'Hide query result':'View query result'}</button>{showResult&&<QueryResult sessionId={sessionId} resultId={t.result_id} initialChart={t.chart}/>}</>}
   {(t.status==='partial'||t.status==='failed')&&!!t.partial_result_ids?.length&&<div className="actions wrap">
     {t.partial_result_ids.map((id:string,i:number)=><button key={id} aria-expanded={id===partialResult} onClick={()=>setPartialResult(old=>old===id?'':id)}>Saved query result {i+1}</button>)}
   </div>}
   {partialResult&&<QueryResult key={partialResult} sessionId={sessionId} resultId={partialResult}/>}
   {!!t.ontology_citations?.length&&<details className="citation"><summary><Network size={14} style={{verticalAlign:'middle',marginRight:5}}/> Semantic context ({t.ontology_citations.length})</summary>{t.ontology_citations.map((a:Row)=><details className="citation" key={a.id}><summary>{a.title}</summary><AssetDetail asset={a} inspect={inspect}/></details>)}</details>}

 </article>
}

export function Agent({docs,inspect,health,navigate,agentRequest}:{docs:Row[];inspect:(id:string)=>void;health:Row;navigate:(id:string)=>void;agentRequest:{id:number;table?:string;documentId?:string}|null}){
 const [sessions,setSessions]=useState<Row[]>([]),[session,setSession]=useState<Row|null>(null),[historyFilter,setHistoryFilter]=useState(''),[settings,setSettings]=useState(false)
 const [deleteTarget,setDeleteTarget]=useState<Row|null>(null),[deleting,setDeleting]=useState(false),[deleteError,setDeleteError]=useState('')
 const deleteDialog=useRef<HTMLDialogElement>(null)
 const [indexBusy,setIndexBusy]=useState(false),[indexRevision,setIndexRevision]=useState(0)
 const [developerDetails,setDeveloperDetails]=useState(()=>{
   try{return localStorage.getItem('vhin.agent.developerDetails')==='on'}catch{return false}
 })
 useEffect(()=>{
   try{localStorage.setItem('vhin.agent.developerDetails',developerDetails?'on':'off')}catch{/* browser storage is optional */}
 },[developerDetails])
 const [allowOntologyWrite,setAllowOntologyWrite]=useState(false)
 const [allowIngest,setAllowIngest]=useState(false),[allowVisionIngest,setAllowVisionIngest]=useState(false),lastProcessingRequest=useRef(0)
 const [document,setDocument]=useState<string[]>([]),[strategy,setStrategy]=useState('structure'),[ranker,setRanker]=useState('bm25'),[pageAware,setPageAware]=useState(false)
 const [question,setQuestion]=useState(''),[live,setLive]=useState<Row|null>(null),[busy,setBusy]=useState(false),[loading,setLoading]=useState(false),[error,setError]=useState(''),[tab,setTab]=useState('chat')
 const [sql,setSql]=useState(''),[catalogManifest,setManifest]=useState<Row|null>(null),[metrics,setMetrics]=useState<Row[]>([]),[metric,setMetric]=useState(''),[dimension,setDimension]=useState('')
 const [results,setResults]=useState<Row[]>([]),[resultId,setResultId]=useState(''),[manualResult,setManualResult]=useState<Row|null>(null)
 const chatRef=useRef<HTMLDivElement>(null),composer=useRef<HTMLTextAreaElement>(null),request=useRef(0),running=useRef(false),controller=useRef<AbortController|null>(null),follow=useRef(true)
 const readyDocs=docs.filter(d=>d.status==='ready')
 const serverRunning=!!session?.turns?.some((t:Row)=>t.status==='running')
 useEffect(()=>{api('/sessions').then(setSessions).catch(e=>setError(e.message))},[])
 useEffect(()=>{
   let active=true
   if(health.services?.warehouse){Promise.all([api('/manifest'),api('/metrics')]).then(([m,ms])=>{if(active){setManifest(m);setMetrics(ms)}}).catch(()=>{if(active){setManifest(null);setMetrics([])}})}
   else{setManifest(null);setMetrics([])}
   return()=>{active=false}
 },[health.services?.warehouse,health.snapshot_id])
 useEffect(()=>{if(!session?.id||!serverRunning||busy)return;const id=session.id,seq=request.current;let active=true,polling=false;const timer=setInterval(async()=>{if(polling)return;polling=true;try{const s=await api('/sessions/'+id);if(!active||seq!==request.current)return;if(!s.turns?.some((t:Row)=>t.status==='running')){const [ss,rs]=await Promise.all([api('/sessions'),api('/sessions/'+id+'/results')]);if(!active||seq!==request.current)return;setSessions(ss);setResults(rs)}setSession(s)}catch{}finally{polling=false}},2500);return()=>{active=false;clearInterval(timer)}},[session?.id,serverRunning,busy])
 useEffect(()=>{if(follow.current&&chatRef.current)chatRef.current.scrollTop=chatRef.current.scrollHeight},[session?.turns?.length,live,tab])
 useEffect(()=>{
   if(!agentRequest||lastProcessingRequest.current===agentRequest.id||running.current||serverRunning)return
   lastProcessingRequest.current=agentRequest.id
   void load('')
   if(agentRequest.table){setSql('SELECT * FROM '+agentRequest.table+' LIMIT 20;');setTab('sql');return}
   if(agentRequest.documentId){setDocument([agentRequest.documentId]);setSettings(true);return}
   setDocument([]);setStrategy('structure');setRanker('bm25');setPageAware(false);setAllowIngest(true);setAllowVisionIngest(false);setSettings(true)
   setQuestion('Inspect pending files in the volume inbox, choose appropriate extraction methods and queue processing. Explain each choice; use local methods unless I explicitly authorize Gemini visual enrichment.')
 },[agentRequest,busy,serverRunning])
 const cfg=session?.settings||{...selection(strategy,ranker,pageAware,document),allow_ontology_write:allowOntologyWrite,allow_ingest:allowIngest&&!document.length,allow_vision_ingest:allowIngest&&!document.length&&allowVisionIngest}
 const manifest=catalogManifest&&{...catalogManifest,tables:Object.fromEntries(Object.entries(catalogManifest.tables||{}).filter(([,meta]:any)=>!cfg.document_ids||!(meta.source_document_ids||[]).some((id:string)=>!cfg.document_ids.includes(id))))}
 const metricDefinition=metrics.find(m=>m.id===metric)
 const unavailable=cfg.ranker==='maxsim'?!health.native_visual?.enabled:cfg.ranker!=='bm25'&&!health.providers?.embedding
 const indexConfig={strategy:cfg.strategy,ranker:cfg.ranker,page_aware:cfg.page_aware,document_ids:cfg.document_ids}
 async function updateIndex(){setIndexBusy(true);setError('');try{await api('/index',indexConfig);setIndexRevision(v=>v+1)}catch(e:any){setError(e.message)}finally{setIndexBusy(false)}}
 async function getSession(){if(session)return session.id;const s=await api('/sessions',{...selection(strategy,ranker,pageAware,document),allow_ontology_write:allowOntologyWrite,allow_ingest:allowIngest&&!document.length,allow_vision_ingest:allowIngest&&!document.length&&allowVisionIngest});setSession({...s,turns:[]});return s.id}
 async function reload(id:string){
   const [s,ss,rs]=await Promise.all([api('/sessions/'+id),api('/sessions'),api('/sessions/'+id+'/results')]);setSession(s);setSessions(ss);setResults(rs);return s
 }
 async function load(id:string){
   if(running.current)return
   const seq=++request.current;setError('');setLive(null);setQuestion('');follow.current=true;setResultId('');setManualResult(null);setResults([])
   if(!id){setLoading(false);setSession(null);setTab('chat');setSql('');setMetric('');setDimension('');setDocument([]);setStrategy('structure');setRanker('bm25');setPageAware(false);setAllowIngest(false);setAllowVisionIngest(false);setAllowOntologyWrite(false);setSettings(false);composer.current?.focus();return}
   setLoading(true);setSession(null)
   try{const [s,rs]=await Promise.all([api('/sessions/'+id),api('/sessions/'+id+'/results')]);if(seq===request.current){setSession(s);setResults(rs);setTab('chat')}}
   catch(e:any){if(seq===request.current)setError(e.message)}finally{if(seq===request.current)setLoading(false)}
 }
 function confirmDelete(target:Row){
   setDeleteTarget(target)
   setDeleteError('')
   deleteDialog.current?.showModal()
 }
 async function deleteConversation(){
   if(!deleteTarget||deleting)return
   setDeleting(true)
   setDeleteError('')
   try{
     await api('/sessions/'+encodeURIComponent(deleteTarget.id),undefined,'DELETE')
     setSessions(items=>items.filter(item=>item.id!==deleteTarget.id))
     deleteDialog.current?.close()
     if(session?.id===deleteTarget.id)await load('')
   }catch(e){
     setDeleteError(e instanceof Error?e.message:'Could not delete this conversation.')
   }finally{setDeleting(false)}
 }
 async function ask(e?:React.FormEvent){
   e?.preventDefault();const q=question.trim();if(running.current||loading||serverRunning||!q||!health.providers?.chat)return
   running.current=true;setBusy(true);setError('');setQuestion('');follow.current=true
   const known=new Set((session?.turns||[]).map((t:Row)=>t.id));setLive({question:q,status:'running',trace:[]});let id='',terminal=false,turnId='',failure=''
   const abort=new AbortController();controller.current=abort
   try{
     id=await getSession()
     await stream('/sessions/'+id+'/messages',q,(kind,data)=>{
       if(kind==='start'){turnId=data.turn_id;setLive(v=>v?{...v,id:turnId}:v)}
       else if(kind==='final'||kind==='error'){
         terminal=true
         setLive(v=>v?{...v,...data,id:data.turn_id||v.id,status:data.status||(kind==='final'?'done':'failed')}:v)
       }else if(['model_request','model_response','tool','tool_result','sql','result'].includes(kind)){
         setLive(v=>v?{...v,trace:[...(v.trace||[]),{type:kind,...data}]}:v)
       }
     },abort.signal)
   }catch(e:any){
     const message=abort.signal.aborted?'Response stream stopped. Any submitted jobs or saved results may still be available.':e.message
     if(!terminal)setLive(v=>v?{...v,status:'failed',error:message}:v)
     failure=message
   }finally{
     if(id)try{const s=await reload(id);const persisted=s.turns?.find((t:Row)=>turnId?t.id===turnId:!known.has(t.id)&&t.question===q);if(persisted){setLive(null);failure=''}else if(!abort.signal.aborted&&!terminal){setLive(null);setQuestion(v=>v||q)}}catch{setError('Could not refresh the saved conversation. The received activity is shown below; reopen the conversation to refresh.')}
     if(!id&&!abort.signal.aborted){setLive(null);setQuestion(v=>v||q)}
     if(failure&&!turnId&&!abort.signal.aborted)setError(failure)
     controller.current=null;running.current=false;setBusy(false);composer.current?.focus()
   }
 }
 async function runQuery(metricRun=false){
   if(running.current||loading||serverRunning)return;running.current=true;setBusy(true);setError('')
   try{const id=await getSession();const r=await api('/sessions/'+id+(metricRun?'/metric':'/sql'),metricRun?{metric_id:metric,dimensions:dimension?[dimension]:[]}:{sql:sql.trim()});await reload(id);setManualResult(r);setResultId(r.id)}
   catch(e:any){setError(e.message)}finally{running.current=false;setBusy(false)}
 }
 const starters:string[]=[]
 if(cfg.allow_ingest)starters.push('Inspect the volume inbox and suggest processing methods without queuing files.')
 if(manifest&&Object.keys(manifest.tables||{}).length)starters.push('Which datasets and metrics are available?')
 if(metrics.length)starters.push('Show '+metrics[0].name.toLowerCase()+(metrics[0].allowed_dimensions?.[0]?' by '+metrics[0].allowed_dimensions[0]:'')+'.')
 if(readyDocs.length)starters.push('Summarize the key information in the documents and cite the original evidence.','Find relevant tables or figures and explain what they show.')
 const visibleTurns=(session?.turns||[]).filter((t:Row)=>!live?.id||t.id!==live.id)
 const displayTurns=live?[...visibleTurns,live]:visibleTurns
 const scopedName=cfg.document_ids==null?'Active documents':cfg.document_ids.length===0?'No documents':cfg.document_ids.length===1?(readyDocs.find(d=>d.id===cfg.document_ids[0])?.filename||'Selected document'):cfg.document_ids.length+' documents'
 return <>
   <Heading title="Data Agent" description="Explore your documents and data with natural language."/>
   <div className="agent-shell">
     <aside className="history" aria-label="Conversations">
       <button className="primary" disabled={busy} onClick={()=>load('')}><Plus size={16}/> New conversation</button>
       <div className="history-title">Conversations</div>
       <FilterInput label="Find conversations" placeholder="Filter chats" value={historyFilter} onChange={setHistoryFilter}/>
       <div className="history-list">{sessions.filter(s=>s.title.toLowerCase().includes(historyFilter.toLowerCase())).map(s=>
         <div className="history-row" key={s.id}>
           <button className={s.id===session?.id?'active':''} disabled={busy} title={s.title} onClick={()=>load(s.id)}><MessageSquare size={15}/><span>{s.title}</span></button>
           <button type="button" className="history-delete iconbtn" aria-label={'Delete conversation: '+s.title} title="Delete conversation"
             disabled={busy||loading||(s.id===session?.id&&serverRunning)} onClick={()=>confirmDelete(s)}>
             <Trash2 size={15}/>
           </button>
         </div>
       )}</div>
       {!sessions.length&&<small>Conversations appear here after your first question or query.</small>}
     </aside>
     <section className="agent-main">
       <div className="agent-top"><Tabs label="Data Agent mode" value={tab} onChange={setTab} tabs={[{id:'chat',label:'Conversation'},{id:'sql',label:'SQL & metrics'}]}/><button className="iconbtn" aria-label="Conversation settings" title="Conversation settings" onClick={()=>setSettings(v=>!v)} aria-expanded={settings}><SlidersHorizontal size={18}/></button><small title={scopedName} style={{maxWidth:200,overflow:'hidden',textOverflow:'ellipsis',whiteSpace:'nowrap'}}>{scopedName}</small></div>
       {settings&&<div className="agent-settings">
         <label className="checkbox"><input type="checkbox" checked={developerDetails} onChange={e=>setDeveloperDetails(e.target.checked)}/> Developer Details</label>
         <div className="fields"><label>Document scope<Select aria-label="Document scope" disabled={!!session||busy} searchable value="" options={[{value:'',label:session?scopedName:document.length?'Add document':'Active documents'},...readyDocs.filter(d=>!document.includes(d.id)).map(d=>({value:d.id,label:d.filename,description:d.strategy+' · v'+(d.generation||1)+(d.active?' · active':'')}))]} onChange={e=>{if(e.target.value){setDocument(old=>addDocumentVersion(old,e.target.value,readyDocs as {id:string;sha256:string}[]));setAllowIngest(false);setAllowVisionIngest(false)}}}/></label></div><details><summary>Advanced retrieval settings</summary><div className="fields"><label>Representation<Select aria-label="Retrieval method" disabled={!!session||busy} options={methods} value={cfg.strategy} onChange={e=>setStrategy(e.target.value)}/></label><label>Ranking<Select aria-label="Ranking" disabled={!!session||busy} options={cfg.strategy==='native'?[{value:'maxsim',label:'MaxSim'}]:rankers} value={cfg.ranker} onChange={e=>setRanker(e.target.value)}/></label></div>{cfg.strategy!=='native'&&<label className="checkbox"><input type="checkbox" checked={cfg.page_aware} disabled={!!session||busy} onChange={e=>setPageAware(e.target.checked)}/> Fuse region and page ranks</label>}<IndexCoverage config={indexConfig} docs={docs} revision={indexRevision} enabled={!unavailable}/>{cfg.ranker!=='bm25'&&<button type="button" disabled={indexBusy||busy||serverRunning||unavailable} onClick={updateIndex}>{indexBusy?'Indexing…':'Update missing index'}</button>}</details>
         {!!cfg.document_ids?.length&&<div className="actions wrap">{cfg.document_ids.map((id:string)=><button type="button" key={id} disabled={!!session||busy} onClick={()=>setDocument(old=>old.filter(x=>x!==id))}>{readyDocs.find(d=>d.id===id)?.filename||id} · {readyDocs.find(d=>d.id===id)?.strategy}{!session?' ×':''}</button>)}{!session&&<button type="button" onClick={()=>setDocument([])} disabled={busy}>Clear selection</button>}</div>}
         {!cfg.document_ids&&<small>Search uses the active processing version of each source at the start of each turn.</small>}
         <label className="checkbox"><input type="checkbox" checked={!!cfg.allow_ontology_write} disabled={!!session||busy} onChange={e=>setAllowOntologyWrite(e.target.checked)}/> Allow agent to draft ontology Pages (human review required)</label>
         <label className="checkbox"><input type="checkbox" checked={!!cfg.allow_ingest} disabled={!!session||busy||!!document.length} onChange={e=>{setAllowIngest(e.target.checked);if(!e.target.checked)setAllowVisionIngest(false)}}/> Enable volume processing tools</label>{cfg.allow_ingest&&<small>Allows source inspection, queuing and Markdown export when requested. Source excerpts may be passed to the configured chat model.</small>}{cfg.allow_ingest&&<label className="checkbox"><input type="checkbox" checked={!!cfg.allow_vision_ingest} disabled={!!session||busy||!health.providers?.vision} onChange={e=>setAllowVisionIngest(e.target.checked)}/> Allow Gemini page previews and crop enrichment (external API)</label>}
         {session&&<small>Start a new conversation to change retrieval settings.</small>}
       </div>}
       {agentRequest&&lastProcessingRequest.current!==agentRequest.id&&(busy||serverRunning)&&<p className="notice">Opening the requested workspace after this operation finishes.</p>}
       {error&&<div style={{padding:'12px 16px 0'}}><ErrorMessage message={error}/></div>}
       {loading?<Spinner label="Opening conversation…"/>:tab==='chat'?<div className="chat">
         <div className="conversation" ref={chatRef} onScroll={e=>{const el=e.currentTarget;follow.current=el.scrollHeight-el.scrollTop-el.clientHeight<100}}><div className="chat-inner">
           {!displayTurns.length?<div className="starters"><img src="/vhin.svg" alt="" width="42" height="42"/><h2>What would you like to find out?</h2><p className="muted">Ask about a document, metric or dataset.</p>{!!starters.length&&<div className="starter-list">{starters.map(q=><button key={q} onClick={()=>{setQuestion(q);composer.current?.focus()}}><span>{q}</span><ArrowRight size={16}/></button>)}</div>}{!readyDocs.length&&<div><button className="link-button" onClick={()=>navigate('documents')}><FileText size={15}/> Add source documents</button></div>}</div>:displayTurns.map((t:Row)=><Turn key={t.id||'pending'} t={t} sessionId={session?.id||''} inspect={inspect} developerDetails={developerDetails}/>)}
         </div></div>
         <div className="composer-area">
           {!health.providers?.chat&&<p className="notice" style={{maxWidth:790,margin:'0 auto 8px'}}>Gemini chat is not configured. You can still search documents and query data.</p>}
           {unavailable&&<p className="notice" style={{maxWidth:790,margin:'0 auto 8px'}}>The selected retrieval model is unavailable. Document search may fail; structured queries remain available.</p>}
           <form className="composer" onSubmit={ask}><textarea ref={composer} aria-label="Ask a question" placeholder="Ask a question…" value={question} onChange={e=>setQuestion(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();void ask()}}} rows={2}/>{busy&&controller.current?<button type="button" aria-label="Stop response" title="Stop response" onClick={()=>controller.current?.abort()}><Square size={15}/> Stop</button>:<button type="submit" className="primary" aria-label="Send question" disabled={busy||serverRunning||loading||!question.trim()||!health.providers?.chat}><Send size={17}/></button>}</form>
           <div className="composer-note">Review source evidence and query results for accuracy.</div>
         </div>
       </div>:<div className="sql-workspace">
         {!manifest?<p className="notice">Warehouse unavailable.</p>:<>
           {metrics.length>0&&<section className="metric-control"><h2>Run a metric</h2><div className="fields"><label>Metric<Select aria-label="Metric" searchable disabled={busy} value={metric} options={[{value:'',label:'Choose a metric'},...metrics.map(m=>({value:m.id,label:m.name,description:m.description}))]} onChange={e=>{setMetric(e.target.value);setDimension('')}}/></label><label>Group by<Select aria-label="Group by" value={dimension} disabled={!metricDefinition||busy} options={[{value:'',label:'Total'},...(metricDefinition?.allowed_dimensions||[]).map((d:string)=>({value:d,label:d}))]} onChange={e=>setDimension(e.target.value)}/></label><button className="primary" disabled={!metricDefinition||busy||serverRunning} onClick={()=>runQuery(true)}>Run metric</button></div>{metricDefinition&&<small>{metricDefinition.description}</small>}</section>}
           <details className="schema"><summary>Registered datasets ({Object.keys(manifest.tables||{}).length})</summary>{Object.entries(manifest.tables||{}).map(([k,v]:any)=><details key={k}><summary>{k} <span className="muted">· {fmt(v.row_count)} rows</span></summary><div className="table-wrap"><table><thead><tr><th>Column</th><th>Type</th><th>Examples</th></tr></thead><tbody>{v.columns?.map((c:Row)=><tr key={c.name}><td>{c.name}</td><td>{c.type}</td><td>{c.values?.slice(0,4).join(', ')||'—'}</td></tr>)}</tbody></table></div></details>)}</details>
           <label>SQL query<textarea className="mono" value={sql} onChange={e=>setSql(e.target.value)} rows={6} placeholder="SELECT … FROM …" spellCheck={false}/></label><div className="actions"><button className="primary" disabled={busy||serverRunning||!sql.trim()} onClick={()=>runQuery()}>{busy?'Running…':'Run query'}</button><small>Read-only DuckDB query</small></div>
         </>}
         {!!results.length&&<label>Previous results<Select searchable aria-label="Previous results" value={resultId} options={[{value:'',label:'Choose a result'},...results.map(r=>({value:r.id,label:r.sql?.slice(0,90)||r.id,description:fmt(r.row_count)+' rows'}))]} onChange={e=>{setManualResult(null);setResultId(e.target.value)}}/></label>}
         {session&&resultId&&<QueryResult key={resultId} sessionId={session.id} resultId={resultId} initialResult={manualResult||undefined}/>}
       </div>}
     </section>
   </div>
   <dialog ref={deleteDialog} className="conversation-delete-dialog" aria-labelledby="conversation-delete-title"
     aria-describedby="conversation-delete-description" onClose={()=>setDeleteTarget(null)} onCancel={e=>{if(deleting)e.preventDefault()}}>
     <h2 id="conversation-delete-title">Delete conversation?</h2>
     <p id="conversation-delete-description">This permanently deletes “{deleteTarget?.title}” and its saved query results.</p>
     <ErrorMessage message={deleteError}/>
     <div className="actions">
       <button type="button" autoFocus disabled={deleting} onClick={()=>deleteDialog.current?.close()}>Cancel</button>
       <button type="button" className="danger" disabled={deleting||!deleteTarget} onClick={deleteConversation}>{deleting?'Deleting…':'Delete conversation'}</button>
     </div>
   </dialog>
 </>
}

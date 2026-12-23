import React,{useCallback,useEffect,useMemo,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {Activity,ArrowDown,ArrowDownRight,ArrowUpRight,BookOpen,Braces,Check,ChevronDown,ChevronRight,Database,FileText,History,Layers3,LoaderCircle,MessageSquare,Plus,RefreshCw,Search,Send,Settings2,SquareTerminal,Table2,Upload,X} from 'lucide-react'
import {api,post,display,type Column,type Conversation,type Dataset,type Domain,type Health,type Knowledge,type Profile,type Result,type ResultSummary} from './api'
import './style.css'
import {ChartView,Documents,KnowledgePages,type ChartData} from './multimedia'
type Area='analyze'|'agents'|'knowledge'
const fmt=(n:number)=>new Intl.NumberFormat('en-US').format(n)
const time=(n:number)=>new Date(n*1000).toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'})
function Status({ok,label}:{ok:boolean,label:string}){return <span className={'status '+(ok?'good':'warn')}><i/>{label}</span>}
function Empty({title,desc}:{title:string,desc:string}){return <div className="empty"><Layers3 size={24}/><strong>{title}</strong><span>{desc}</span></div>}
function ErrorBox({error,onClose}:{error:string,onClose:()=>void}){return error?<div className="error" role="alert"><span>{error}</span><button onClick={onClose} aria-label="Dismiss error"><X size={16}/></button></div>:null}
function App(){
 const [area,setArea]=useState<Area>('analyze')
 const [health,setHealth]=useState<Health|null>(null),[profiles,setProfiles]=useState<Profile[]>([]),[datasets,setDatasets]=useState<Dataset[]>([]),[sessions,setSessions]=useState<Conversation[]>([])
 const [profileId,setProfileId]=useState(''),[active,setActive]=useState<Conversation|null>(null),[error,setError]=useState('')
 const [refreshing,setRefreshing]=useState(false)
 const selection=React.useRef(0)
 const load=useCallback(async()=>{
  setRefreshing(true)
  const checks=await Promise.allSettled([api<Health>('/health'),api<Profile[]>('/agents'),api<Dataset[]>('/datasets'),api<Conversation[]>('/sessions')])
  if(checks[0].status==='fulfilled')setHealth(checks[0].value)
  if(checks[1].status==='fulfilled'){const list=checks[1].value;setProfiles(list);setProfileId(p=>list.some(x=>x.id===p)?p:list[0]?.id||'')}
  if(checks[2].status==='fulfilled')setDatasets(checks[2].value)
  if(checks[3].status==='fulfilled')setSessions(checks[3].value)
  const bad=checks.find(x=>x.status==='rejected')
  if(bad?.status==='rejected')setError(String(bad.reason?.message||bad.reason))
  setRefreshing(false)
 },[])
 useEffect(()=>{void load()},[load])
 const profile=profiles.find(p=>p.id===profileId)
 const chooseProfile=(id:string)=>{selection.current++;setProfileId(id);setActive(null)}
 async function selectSession(id:string){const request=++selection.current;try{const s=await api<Conversation>('/sessions/'+id);if(request===selection.current){setActive(s);setProfileId(s.profile_id);setArea('analyze')}}catch(e){setError((e as Error).message)}}
 async function createSession(){if(!profile)return;try{const s=await post<Conversation>('/sessions',{profile_id:profile.id,title:'New analysis'});setSessions(l=>[s,...l]);await selectSession(s.id)}catch(e){setError((e as Error).message)}}
 return <div className="shell">
  <aside className="rail">
   <div className="brand"><div className="mark"><Layers3 size={23}/></div><div><b>vhin<span>.</span></b><small>ANALYTICAL WORKSPACE</small></div></div>
   <div className="workspace"><div className="avatar"><Database size={17}/></div><div><b>Local catalog</b><small>Local workspace</small></div></div>
   <nav aria-label="Workspace navigation">
    {([{id:'analyze',label:'Analyze',Icon:MessageSquare},{id:'agents',label:'Agents',Icon:Settings2},{id:'knowledge',label:'Knowledge',Icon:BookOpen}] as const).map(({id,label,Icon})=><button key={id} className={'navitem '+(area===id?'selected':'')} onClick={()=>setArea(id)}><Icon size={18}/>{label}{area===id&&<span className="navdot"/>}</button>)}
   </nav>
   <div className="historyhead"><span>CONVERSATIONS</span><button className="iconbutton" title="New analysis" disabled={!profile?.active} onClick={createSession}><Plus size={17}/></button></div>
   <div className="history">
    {sessions.map(s=><button key={s.id} className={'historyitem '+(s.id===active?.id?'chosen':'')} onClick={()=>selectSession(s.id)}><History size={14}/><span>{s.title||'Analysis'}</span></button>)}
    {!sessions.length&&<p>No saved conversations yet.</p>}
   </div>
   <div className="railbottom"><Status ok={!!health?.omni&&!!health?.unity} label={health?.omni&&health?.unity?'Services connected':'Services offline'}/><span>Local · single owner</span></div>
  </aside>
  <main className="main">
   <header className="topbar"><div className="breadcrumbs">Workspace <ChevronRight size={14}/><b>{area[0].toUpperCase()+area.slice(1)}</b></div><div className="topright"><Status ok={!!health?.inference_enabled} label={health?.inference_enabled?'Inference ready':health?.host_ready&&!health?.model_ready?'Model unavailable':'Inference paused'}/><button className="iconbutton" aria-label="Refresh workspace" onClick={load}><RefreshCw size={17} className={refreshing?'spin':''}/></button></div></header>
   <ErrorBox error={error} onClose={()=>setError('')}/>
   {area==='analyze'&&<Analyze {...{profile,profiles,profileId,setProfileId:chooseProfile,health,active,setActive,createSession,setError,datasets}}/>}
   {area==='agents'&&<Agents profiles={profiles} datasets={datasets} health={health} onSave={load} setError={setError}/>}
   {area==='knowledge'&&<KnowledgeView profiles={profiles} datasets={datasets} health={health} refresh={load} setError={setError}/>}
  </main>
  <div className="mobilebar">{(['analyze','agents','knowledge'] as const).map(a=><button key={a} onClick={()=>setArea(a)} className={area===a?'active':''}>{a}</button>)}</div>
 </div>
}
type AnalyzeProps={profile?:Profile,profiles:Profile[],profileId:string,setProfileId:(s:string)=>void,health:Health|null,active:Conversation|null,setActive:React.Dispatch<React.SetStateAction<Conversation|null>>,createSession:()=>void,setError:(s:string)=>void,datasets:Dataset[]}
function Analyze({profile,profiles,profileId,setProfileId,health,active,setActive,createSession,setError,datasets}:AnalyzeProps){
 const [draft,setDraft]=useState(''),[delta,setDelta]=useState(''),[sending,setSending]=useState(false)
 const [sql,setSql]=useState(''),[selectedChart,setSelectedChart]=useState<ChartData|null>(null)
 const [result,setResult]=useState<Result|null>(null),[results,setResults]=useState<ResultSummary[]>([]),[running,setRunning]=useState(false)
 const [tab,setTab]=useState<'sql'|'activity'|'sources'>('sql')
 const [connection,setConnection]=useState('')
 useEffect(()=>{if(active?.status==='running')setTab('activity')},[active?.status])
 const scopeRef=React.useRef(profileId);scopeRef.current=profileId
 const sessionRef=React.useRef(active?.id);sessionRef.current=active?.id
 const loadResults=useCallback(async()=>{if(!profileId)return;try{const list=await api<ResultSummary[]>('/results?profile_id='+encodeURIComponent(profileId));if(scopeRef.current===profileId)setResults(list)}catch(e){setError((e as Error).message)}},[profileId,setError])
 useEffect(()=>{setResult(null);setSelectedChart(null);setResults([]);setSql('');void loadResults()},[loadResults])
 useEffect(()=>{
  if(!active?.id)return
  const sid=active.id;let disposed=false
  const apply=(s:Conversation)=>{if(!disposed)setActive(old=>old?.id===sid?s:old)}
  const stream=new EventSource('/api/sessions/'+sid+'/events')
  stream.onopen=()=>setConnection('Live')
  stream.onerror=()=>setConnection('Reconnecting')
  stream.onmessage=e=>{
   if(disposed)return;try{const data=JSON.parse(e.data)
    if(data.type==='snapshot'){apply(data.session);setDelta('');setConnection('Live')}
    else if(data.type==='delta')setDelta(x=>x+data.text)
    else if(data.type==='item'){setDelta('');void api<Conversation>('/sessions/'+sid).then(apply).catch(()=>{});void loadResults()}
    else if(data.type==='disconnected'){setConnection('Reconnecting');void api<Conversation>('/sessions/'+sid).then(apply).catch(()=>{})}
   }catch{setConnection('Stream error')}
  }
  return()=>{disposed=true;stream.close();setDelta('');setConnection('')}
 },[active?.id,loadResults,setActive])
 async function run(){if(!profileId)return;setRunning(true);try{const res=await post<Result>('/query',{profile_id:profileId,sql});if(scopeRef.current===profileId){setSelectedChart(null);setResult(res)};await loadResults()}catch(e){setError((e as Error).message)}finally{setRunning(false)}}
 async function send(){if(!active||!draft.trim())return;setSending(true);try{const sid=active.id;const text=draft;await post('/sessions/'+sid+'/turn',{text});if(sessionRef.current===sid)setDraft(old=>old===text?'':old)}catch(e){setError((e as Error).message)}finally{setSending(false)}}
 async function openResult(id:string){try{const r=await api<Result>('/results/'+id);if(r.profile_id===scopeRef.current){setSql(r.sql);setSelectedChart(null);setResult(r);setTab('sql')}}catch(e){setError((e as Error).message)}}
 async function openChart(id:string){const scope=scopeRef.current;try{const c=await api<ChartData>('/charts/'+id);const r=await api<Result>('/results/'+c.result_id);if(scope===scopeRef.current&&c.profile_id===scope&&r.profile_id===scope){setSql(r.sql);setResult(r);setSelectedChart(c);setTab('sql')}}catch(e){setError((e as Error).message)}}
 const activity=active?.items?.filter(i=>i.kind==='function_call'||i.kind==='function_call_output'||i.kind==='error')||[]
 const messages=active?.items?.filter(i=>i.kind==='message')||[]
 const sources=[...new Map(activity.flatMap(i=>i.sources||[]).map(s=>[s.url,s])).values()]
 return <div className="analyze">
  <div className="pagehead"><div><span className="eyebrow"><Activity size={14}/> ANALYZE</span><h1>Analysis</h1><p>Query approved data and inspect recorded execution evidence.</p></div><button className="primary" onClick={createSession} disabled={!profile?.active}><Plus size={17}/> New analysis</button></div>
  <div className="profilebar"><div className="profileicon"><Layers3 size={20}/></div><div className="profilechoose"><label htmlFor="agent">Analytical agent</label><select id="agent" value={profileId} onChange={e=>setProfileId(e.target.value)}>{profiles.map(p=><option value={p.id} key={p.id}>{p.name}{p.active?'':' (inactive)'}</option>)}</select></div><div className="profilemeta"><Database size={15}/><b>{profile?.datasets.length||0}</b> approved datasets</div><div className="profilemeta"><BookOpen size={15}/><b>{profile?.domains.length||0}</b> domains</div><div className="profilemodel"><span>MODEL</span><b>{health?.model||'Not configured'}</b><small>{health?.harness||'codex'}</small></div></div>
  <div className="analysisgrid">
   <section className="conversation panel">
    <div className="panelhead"><div><MessageSquare size={17}/><b>{active?.title||'Conversation'}</b></div><span className="muted small">{active?connection:'No session'}</span></div>
    <div className="messages">
     {!messages.length&&!delta?<div className="welcome"><h2>Start an investigation</h2><p>{profile?.description||'Choose a configured analytical agent.'}</p></div>:messages.map(i=><div key={i.id} className={'message '+i.role}><div className="msg-label">{i.role==='user'?'You':'Vhin'}</div><div className="msg-text">{i.text}</div></div>)}
     {delta&&<div className="message assistant"><div className="msg-label">Vhin · streaming</div><div className="msg-text">{delta}</div></div>}
     {active?.status==='failed'&&<p className="notice">Upstream turn failed before successful completion. Check the local runner logs.</p>}{active?.history_truncated&&<p className="notice">Showing latest 200 persisted items.</p>}
    </div>
    <div className="composer">
     {!health?.inference_enabled&&<div className="notice"><Activity size={15}/> Model turns are paused. SQL and ontology tools remain available.</div>}
     <textarea value={draft} onChange={e=>setDraft(e.target.value)} placeholder="Ask a question about your data…" rows={3}/>
     <div className="composerbottom"><span>{active?.status||"No active session"}</span><div>{active?.status==='running'&&<button className="secondary" onClick={()=>post('/sessions/'+active.id+'/cancel',{}).catch(e=>setError(e.message))}>Cancel</button>}<button className="send" aria-label="Send question" onClick={send} disabled={!draft.trim()||!active||!health?.inference_enabled||sending||active.status!=='idle'}><Send size={18}/></button></div></div>
    </div>
   </section>
   <section className="panel evidence">
    <div className="panelhead"><div><SquareTerminal size={18}/><b>Evidence & execution</b></div><Status ok={!!health?.unity} label={health?.unity?'Connected':'Offline'}/></div>
    <div className="tabs"><button className={tab==='sql'?'on':''} onClick={()=>setTab('sql')}><Braces size={15}/> SQL workspace</button><button className={tab==='activity'?'on':''} onClick={()=>setTab('activity')}><Activity size={15}/> Activity {activity.length>0&&<span>{activity.length}</span>}</button><button className={tab==='sources'?'on':''} onClick={()=>setTab('sources')}><BookOpen size={15}/> Sources {sources.length>0&&<span>{sources.length}</span>}</button></div>
    {tab==='sql'?<div className="querywrap">
     <div className="sqlhead"><span>READ-ONLY QUERY</span><button className="primary smallbtn" disabled={running||!profile||!health?.unity||!sql.trim()} onClick={run}>{running?<LoaderCircle className="spin" size={14}/>:<ArrowDownRight size={15}/>} {running?'Running…':'Run query'}</button></div>
     <textarea className="sql" aria-label="SQL query" rows={5} placeholder="Enter SQL against an approved table" value={sql} onChange={e=>setSql(e.target.value)} spellCheck={false}/>
     {result?<ResultView result={result} chart={selectedChart}/>:<Empty title="No result selected" desc="Run an approved query to see the returned data and execution metadata."/>}
     <div className="result-history"><div className="subhead">Recent results</div>{results.slice().reverse().slice(0,5).map(r=><button key={r.id} onClick={()=>openResult(r.id)}><Table2 size={16}/><div><b>{r.sql.replace(/\s+/g,' ').slice(0,62)}</b><small>{r.row_count} rows · {r.elapsed_ms} ms</small></div><ChevronRight size={16}/></button>)}{!results.length&&<p className="muted small">No executed queries for this profile.</p>}</div>
    </div>:tab==='sources'?<div className="activity-list">{sources.length?sources.map(s=><div key={s.url} className="activity-item"><div className="activity-icon"><BookOpen size={15}/></div><div><b>{s.title}</b><p><a href={s.url} target="_blank" rel="noreferrer">Open cited source</a></p></div></div>):<Empty title="No cited sources" desc="Sources appear only from recorded ontology tool responses."/>}</div>:<div className="activity-list">{activity.length?activity.map((a,i)=><div className="activity-item" key={a.id||i}><div className="activity-icon"><Activity size={15}/></div><div><b>{a.name||(a.call_id&&activity.find(c=>c.kind==='function_call'&&c.call_id===a.call_id)?.name)||a.kind.replaceAll('_',' ')}</b><p>{a.status||a.text||a.kind.replaceAll('_',' ')}</p>{a.result_id&&<button className="linkbtn" onClick={()=>openResult(a.result_id!)}>Inspect result <ArrowUpRight size={13}/></button>}{a.chart_id&&<button className="linkbtn" onClick={()=>openChart(a.chart_id!)}>Inspect chart <ArrowUpRight size={13}/></button>}</div></div>):<Empty title="No tool activity" desc="Real public tool events appear here when a model turn executes."/>}</div>}
   </section>
  </div>
 </div>
}
function ResultView({result:r,chart}:{result:Result,chart:ChartData|null}){return <div className="result"><div className="result-head"><div><Status ok label="Executed"/><span className="muted small">{r.elapsed_ms} ms</span></div><span className="small">{fmt(r.row_count)} rows{r.truncated?' · truncated':''}</span></div><div className="table-scroll"><table><thead><tr>{r.columns.map((c,i)=><th key={i}>{c}</th>)}</tr></thead><tbody>{r.rows.map((row,i)=><tr key={i}>{row.map((v,j)=><td key={j}>{display(v)}</td>)}</tr>)}</tbody></table></div><div className="result-footer">Result {r.id.slice(0,10)} · {time(r.created_at)}</div><ChartView key={chart?.id||r.id} result={r} initial={chart}/></div>}
function Agents({profiles,datasets,health,onSave,setError}:{profiles:Profile[],datasets:Dataset[],health:Health|null,onSave:()=>void,setError:(s:string)=>void}){
 const [activating,setActivating]=useState<string|null>(null)
 const [name,setName]=useState(''),[desc,setDesc]=useState(''),[instructions,setInstructions]=useState(''),[selected,setSelected]=useState<string[]>([]),[domains,setDomains]=useState<string[]>([]),[availableDomains,setAvailableDomains]=useState<Domain[]>([]),[saving,setSaving]=useState(false),[notice,setNotice]=useState('')
 useEffect(()=>{let alive=true;api<{domains:Domain[]}>('/knowledge/domains').then(x=>{if(alive)setAvailableDomains(x.domains)}).catch(e=>{if(alive)setError(e.message)});return()=>{alive=false}},[setError])
 async function activate(id:string){setActivating(id);try{await post("/agents/"+id+"/activate",{});setNotice("Profile registered.");onSave()}catch(e){setError((e as Error).message)}finally{setActivating(null)}}
 async function save(){setSaving(true);try{const saved=await post<Profile & {notice:string}>('/agents',{name,description:desc,instructions,datasets:selected,domains});setNotice(saved.notice);setName('');setDesc('');setSelected([]);setDomains([]);onSave()}catch(e){setError((e as Error).message)}finally{setSaving(false)}}
 return <div className="sectionpage"><div className="pagehead"><div><span className="eyebrow"><Settings2 size={14}/> AGENTS</span><h1>Analytical agents</h1><p>Describe a business role, configure its domains, and approve its data access.</p></div></div>
  <div className="agentgrid"><div className="agentlist">{profiles.map(p=><div className="panel agentcard" key={p.id}><div className="agentcardtop"><div className="profileicon"><Layers3 size={21}/></div><Status ok={p.active} label={p.active?'Registered':'Inactive'}/></div><h2>{p.name}</h2><p>{p.description}</p><div className="tags">{p.datasets.map(d=><span key={d}><Database size={12}/>{d}</span>)}</div><div className="cardfoot"><span>{p.domains.length} domains</span><span>{health?.harness||'codex'} harness</span></div>{!p.active&&<button className="secondary" disabled={activating!==null} onClick={()=>activate(p.id)}>{activating===p.id?"Activating…":"Activate"}</button>}</div>)}{!profiles.length&&<Empty title="No agent profiles" desc="Create a profile to register a description-driven agent."/>}</div>
  <section className="panel formpanel"><div className="panelhead"><div><Plus size={18}/><b>Create agent profile</b></div></div><div className="formbody"><label>Name<input value={name} onChange={e=>setName(e.target.value)} placeholder="e.g. Sales analyst"/></label><label>Description<textarea value={desc} onChange={e=>setDesc(e.target.value)} rows={3} placeholder="Describe the agent's responsibilities…"/></label><label>Instructions<textarea value={instructions} onChange={e=>setInstructions(e.target.value)} rows={3} placeholder="Metric rules, clarification, and answer style"/></label><label>Ontology domains</label><div className="dataset-options">{availableDomains.map(d=><label key={d.name} className="dataset-option"><input type="checkbox" checked={domains.includes(d.name)} onChange={e=>setDomains(s=>e.target.checked?[...s,d.name]:s.filter(x=>x!==d.name))}/><BookOpen size={15}/><span>{d.display_name||d.name}</span></label>)}{!availableDomains.length&&<p className="muted small">No native domains loaded.</p>}</div><label>Approved datasets</label><div className="dataset-options">{datasets.map(d=><label key={d.id} className="dataset-option"><input type="checkbox" checked={selected.includes(d.id)} onChange={e=>setSelected(s=>e.target.checked?[...s,d.id]:s.filter(x=>x!==d.id))}/><Database size={15}/><span>{d.id}</span></label>)}</div><div className="notice">Model: {health?.model||'Unconfigured'} · credentials are configured on the server.</div>{notice&&<div className="notice success">{notice}</div>}<button className="primary" disabled={saving||!name.trim()||!desc.trim()||!selected.length||!domains.length} onClick={save}>{saving?'Saving…':'Save profile'}<ArrowUpRight size={17}/></button></div></section></div>
 </div>
}
function KnowledgeView({profiles,datasets,health,refresh,setError}:{profiles:Profile[],datasets:Dataset[],health:Health|null,refresh:()=>void,setError:(s:string)=>void}){
 const [tab,setTab]=useState<'ontology'|'datasets'|'documents'|'pages'>('ontology'),[q,setQ]=useState(''),[scope,setScope]=useState(''),[hits,setHits]=useState<Knowledge[]>([]),[searched,setSearched]=useState(false),[loading,setLoading]=useState(false),[partial,setPartial]=useState(false)
 const [selected,setSelected]=useState<Dataset|null>(null),[importing,setImporting]=useState(false)
 async function importDataset(file:File){setImporting(true);try{const body=new FormData();body.append('file',file);await api('/datasets/upload',{method:'POST',body});refresh()}catch(e){setError((e as Error).message)}finally{setImporting(false)}}
 async function search(){setLoading(true);try{const data=await api<{results:Knowledge[],partial:boolean}>('/knowledge/search?q='+encodeURIComponent(q)+(scope?'&profile_id='+encodeURIComponent(scope):''));setHits(data.results);setPartial(data.partial);setSearched(true)}catch(e){setError((e as Error).message)}finally{setLoading(false)}}
 const safeLink=(value:string)=>{try{const u=new URL(value);return ['https:','http:'].includes(u.protocol)?u.href:null}catch{return null}}
 return <div className="sectionpage"><div className="pagehead"><div><span className="eyebrow"><BookOpen size={14}/> KNOWLEDGE</span><h1>Knowledge</h1><p>Inspect the authoritative ontology and the data available to your agent.</p></div><Status ok={!!health?.unity} label={health?.unity?'Unity Catalog connected':'Unity Catalog offline'}/></div>
  <div className="knowledge-tabs tabs"><button className={tab==='ontology'?'on':''} onClick={()=>setTab('ontology')}><BookOpen size={16}/> Ontology</button><button className={tab==='datasets'?'on':''} onClick={()=>setTab('datasets')}><Database size={16}/> Datasets</button><button className={tab==='documents'?'on':''} onClick={()=>setTab('documents')}><FileText size={16}/> PDFs</button><button className={tab==='pages'?'on':''} onClick={()=>setTab('pages')}><BookOpen size={16}/> Review</button></div>
  {tab==='ontology'?<section className="panel knowledgepanel"><div className="panelhead"><div><Search size={18}/><b>Native ontology search</b></div></div><div className="searchbar"><select aria-label="Knowledge search scope" value={scope} disabled={loading} onChange={e=>{setScope(e.target.value);setHits([]);setSearched(false);setPartial(false)}}><option value="">All readable knowledge</option>{profiles.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select><Search size={19}/><input value={q} onChange={e=>setQ(e.target.value)} onKeyDown={e=>e.key==='Enter'&&search()} placeholder="Search business terms"/><button className="primary" disabled={loading||!q.trim()} onClick={search}>{loading?'Searching…':'Search'}</button></div>{partial&&<p className="notice">Native search results may be partial (authorization or search limit).</p>}{hits.map(h=><article className="knowledgeitem" key={h.id}><div className="knowledge-meta"><span><FileText size={13}/> {h.kind}</span><span>{h.source||'Unity Catalog'}</span></div><h3>{h.title}</h3><p>{h.body||h.description}</p><div className="tags">{h.domains?.map(d=><span key={d}>{d.replace('domains/','')}</span>)}</div><div className="links">{h.links?.map((l,i)=>{const href=safeLink(l.asset_id);return href?<a key={i} href={href} target="_blank" rel="noreferrer">Source <ArrowUpRight size={13}/></a>:<span key={i}><Database size={13}/>{l.asset_id}</span>})}</div></article>)}{!hits.length&&<Empty title={searched?'No matching evidence':'Search native knowledge'} desc={searched?'Try a shorter term or clarify the metric.':'Search business terms. Results are retrieved from Unity Catalog.'}/>}</section>
   :tab==='documents'?<Documents datasets={datasets} health={health} setError={setError}/>:tab==='pages'?<KnowledgePages health={health} setError={setError}/>:<div className="datasetgrid"><section className="panel"><div className="panelhead"><div><Database size={18}/><b>Readable datasets</b></div><div className="dataset-actions"><label className={'upload-btn '+(!health?.admin_configured||importing?'disabled':'')}><Upload size={15}/>{importing?'Importing…':'Import CSV / Parquet'}<input type="file" accept=".csv,.parquet" disabled={!health?.admin_configured||importing} onChange={e=>{const f=e.target.files?.[0];if(f)void importDataset(f);e.target.value=''}}/></label><button className="iconbutton" onClick={refresh} aria-label="Refresh datasets"><RefreshCw size={16}/></button></div></div>{datasets.map(d=><button className={'datasetrow '+(selected?.id===d.id?'active':'')} key={d.id} onClick={()=>setSelected(d)}><Database size={19}/><div><b>{d.name}</b><small>{d.id} · {d.columns.length} columns</small></div><ChevronRight size={16}/></button>)}{!datasets.length&&<Empty title="No readable datasets" desc="Check the Unity Catalog principal and server."/>}</section><section className="panel"><div className="panelhead"><div><Table2 size={18}/><b>{selected?.name||'Table schema'}</b></div></div>{selected?<div className="schema"><p>{selected.description}</p><table><thead><tr><th>Column</th><th>Type</th></tr></thead><tbody>{selected.columns.map(c=><tr key={c.name}><td>{c.name}</td><td><code>{c.type}</code></td></tr>)}</tbody></table></div>:<Empty title="Choose a dataset" desc="View native table schema and column types."/>}</section></div>}
 </div>
}
createRoot(document.getElementById('root')!).render(<React.StrictMode><App/></React.StrictMode>)

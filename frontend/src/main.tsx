import {useCallback,useEffect,useState,useRef,lazy,Suspense,type ReactNode} from 'react'
import {createRoot} from 'react-dom/client'
import {Files,Search,ChartNoAxesCombined,MessagesSquare,Network,ChevronRight,X,RefreshCw,Menu} from 'lucide-react'
import '@fontsource-variable/dm-sans'
import '@fontsource/dm-mono'
import './style.css'
import './picker.css'
import {api} from './api'
import {ErrorMessage,Spinner,type Row} from './ui'

const Documents=lazy(()=>import('./Documents').then(m=>({default:m.Documents})))
const Retrieval=lazy(()=>import('./Retrieval').then(m=>({default:m.Retrieval})))
const Evaluation=lazy(()=>import('./Evaluation').then(m=>({default:m.Evaluation})))
const Ontology=lazy(()=>import('./Ontology').then(m=>({default:m.Ontology})))
const Agent=lazy(()=>import('./Agent').then(m=>({default:m.Agent})))
const Evidence=lazy(()=>import('./visuals').then(m=>({default:m.Evidence})))

const groups=[
 {label:'Prepare data',routes:[{id:'documents',label:'Documents',icon:Files},{id:'ontology',label:'Ontology',icon:Network}]},
 {label:'Explore data',routes:[{id:'search',label:'Search',icon:Search},{id:'agent',label:'Data Agent',icon:MessagesSquare}]},
 {label:'Experiments',routes:[{id:'evaluation',label:'Evaluation',icon:ChartNoAxesCombined}]}
]
const routes=groups.flatMap(g=>g.routes)
function currentPage(){const id=location.hash.slice(1);return routes.some(r=>r.id===id)?id:'documents'}
function App(){
 const [page,setPage]=useState(currentPage),[visited,setVisited]=useState(()=>new Set([currentPage()]))
 const [docs,setDocs]=useState<Row[]>([]),[health,setHealth]=useState<Row>({}),[error,setError]=useState(''),[evidence,setEvidence]=useState(''),[mobile,setMobile]=useState(false)
 const [agentRequest,setAgentRequest]=useState<{id:number;table?:string;documentId?:string}|null>(null)
 const [refreshing,setRefreshing]=useState(false),inFlight=useRef(false)
 const refresh=useCallback(async()=>{
   if(inFlight.current)return;inFlight.current=true;setRefreshing(true)
   const [d,h]=await Promise.allSettled([api<Row[]>('/documents'),api<Row>('/health')])
   if(d.status==='fulfilled'){setDocs(d.value);setError('')}else setError('Could not refresh the document library.')
   setHealth(h.status==='fulfilled'?h.value:{})
   inFlight.current=false;setRefreshing(false)
 },[])
 useEffect(()=>{void refresh();const timer=setInterval(refresh,5000);return()=>clearInterval(timer)},[refresh])
 useEffect(()=>{
   const update=()=>{const id=currentPage();setPage(id);setVisited(v=>new Set(v).add(id));setEvidence('');setMobile(false)}
   window.addEventListener('hashchange',update);return()=>window.removeEventListener('hashchange',update)
 },[])
 useEffect(()=>{const key=(e:KeyboardEvent)=>{if(e.key==='Escape'){setEvidence('');setMobile(false)}};window.addEventListener('keydown',key);return()=>window.removeEventListener('keydown',key)},[])
 function navigate(id:string){if(id===page){setMobile(false);return}location.hash=id}
 const title=routes.find(r=>r.id===page)?.label
 const pages:Record<string,ReactNode>={
   documents:<Documents docs={docs} refresh={refresh} inspect={setEvidence} health={health} navigate={navigate} openDataset={table=>{setAgentRequest(v=>({id:(v?.id||0)+1,table}));navigate("agent")}} askDocument={documentId=>{setAgentRequest(v=>({id:(v?.id||0)+1,documentId}));navigate("agent")}} askAgent={()=>{setAgentRequest(v=>({id:(v?.id||0)+1}));navigate("agent")}}/>,
   ontology:<Ontology docs={docs} inspect={setEvidence} snapshotId={health.snapshot_id}/>,
   search:<Retrieval docs={docs} inspect={setEvidence} health={health} navigate={navigate}/>,
   agent:<Agent docs={docs} inspect={setEvidence} health={health} navigate={navigate} agentRequest={agentRequest}/>,
   evaluation:<Evaluation/>
 }
 return <div className="shell">
   {mobile&&<button className="mobile-scrim" aria-label="Close navigation" onClick={()=>setMobile(false)}/>}
   <aside className={'rail '+(mobile?'rail-open':'')}>
      <button className="brand" onClick={()=>navigate('documents')} aria-label="Vhin documents"><img src="/vhin.svg" alt="" width="34" height="34"/><strong>vhin</strong></button>
      <nav aria-label="Workspace">{groups.map(g=><div className="nav-group" key={g.label}><div className="nav-label">{g.label}</div>{g.routes.map(r=><button key={r.id} className={page===r.id?'nav-active':''} aria-current={page===r.id?'page':undefined} onClick={()=>navigate(r.id)}><r.icon size={18}/><span>{r.label}</span></button>)}</div>)}</nav>
      <div className="rail-footer"><span className={'dot '+(health.ready?'online':'')}/><span>{health.ready?'Local workspace':'Reconnecting…'}</span><button className="iconbtn" aria-label="Refresh workspace" title="Refresh workspace" onClick={refresh} disabled={refreshing}><RefreshCw size={15} className={refreshing?'rotate':''}/></button></div>
   </aside>
   <main className="workspace">
     <header className="topbar"><div className="breadcrumbs"><button className="iconbtn mobile-menu" aria-label="Open navigation" onClick={()=>setMobile(true)}><Menu size={20}/></button><span>Workspace</span><ChevronRight size={14}/><strong>{title}</strong></div><div className="service-status" title={health.services?.warehouse?'Warehouse connected':'Warehouse not ready'}><span className={'dot '+(health.services?.warehouse?'online':'')}/>{health.services?.warehouse?'Warehouse connected':'Warehouse offline'}</div></header>
     <div className={'workspace-body '+(evidence?'with-inspector':'')}>
       <div className="view-stack"><ErrorMessage message={error}/>{routes.filter(r=>visited.has(r.id)).map(r=><section key={r.id} hidden={r.id!==page} className={'view content '+(r.id==='agent'?'agent-view':'')} aria-label={r.label}><Suspense fallback={<Spinner/>}>{pages[r.id]}</Suspense></section>)}</div>
       {evidence&&<aside className="inspector" aria-label="Evidence inspector"><div className="toolbar"><h2>Evidence</h2><button className="iconbtn" aria-label="Close inspector" onClick={()=>setEvidence('')}><X size={18}/></button></div><Suspense fallback={<Spinner/>}><Evidence id={evidence}/></Suspense></aside>}
     </div>
   </main>
 </div>
}
createRoot(document.getElementById('root')!).render(<App/>)

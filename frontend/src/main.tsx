import React,{useEffect,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {Files,Search,ChartNoAxesCombined,MessagesSquare,Layers3,X,Network} from 'lucide-react'
import '@fontsource-variable/dm-sans'
import '@fontsource/dm-mono'
import './style.css'
import './picker.css'
import {api} from './api'
import {Documents} from './Documents'
import {Retrieval} from './Retrieval'
import {Evaluation} from './Evaluation'
import {Ontology} from './Ontology'
import {Agent} from './Agent'
import {Evidence} from './visuals'
import {ErrorMessage,type Row} from './ui'
const routes=[{id:'documents',label:'Documents',icon:Files},{id:'search',label:'Search',icon:Search},{id:'ontology',label:'Ontology',icon:Network},{id:'evaluation',label:'Evaluation',icon:ChartNoAxesCombined},{id:'agent',label:'Data Agent',icon:MessagesSquare}]
function App(){
 const [page,setPage]=useState('documents'),[docs,setDocs]=useState<Row[]>([]),[health,setHealth]=useState<Row>({}),[error,setError]=useState(''),[evidence,setEvidence]=useState('')
 async function refresh(){try{const [d,h]=await Promise.all([api('/documents'),api('/health')]);setDocs(d);setHealth(h);setError('')}catch(e:any){setError(e.message)}}
 useEffect(()=>{refresh();const timer=setInterval(refresh,4000);return()=>clearInterval(timer)},[])
 useEffect(()=>{const key=(e:KeyboardEvent)=>{if(e.key==='Escape')setEvidence('')};window.addEventListener('keydown',key);return()=>window.removeEventListener('keydown',key)},[])
 const title=routes.find(r=>r.id===page)?.label
 return <div className="shell"><aside className="rail"><div className="brand"><div className="brandmark"><Layers3 size={21}/></div><div><strong>Vhin</strong><small>Document workspace</small></div></div><nav aria-label="Workspace">{routes.map((r,i)=><React.Fragment key={r.id}>{i===4&&<div className="nav-label">Applications</div>}<button className={page===r.id?'nav-active':''} aria-current={page===r.id?'page':undefined} onClick={()=>{setPage(r.id);setEvidence('')}}><r.icon size={18}/>{r.label}</button></React.Fragment>)}</nav><div className="rail-footer"><span className={'dot '+(health.ready?'online':'')}/>{health.ready?'Document service ready':'Connecting…'}</div></aside><main><div className="topbar"><span>Workspace <span className="muted">/</span> <strong>{title}</strong></span><span className="muted">{health.providers?.chat?'Agent configured':'Local document workspace'}</span></div><div className="content"><ErrorMessage message={error}/>{page==='documents'?<Documents docs={docs} refresh={refresh} inspect={setEvidence} health={health}/>:page==='search'?<Retrieval docs={docs} inspect={setEvidence} health={health}/>:page==='ontology'?<Ontology inspect={setEvidence}/>:page==='evaluation'?<Evaluation/>:<Agent docs={docs} inspect={setEvidence} health={health}/>}</div></main>{evidence&&<aside className="inspector" aria-label="Evidence inspector"><div className="toolbar"><h2>Source evidence</h2><button aria-label="Close inspector" onClick={()=>setEvidence('')}><X size={18}/></button></div><Evidence id={evidence}/></aside>}</div>
}
createRoot(document.getElementById('root')!).render(<App/>)

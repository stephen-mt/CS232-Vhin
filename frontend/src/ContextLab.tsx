import { Select } from './Select'
import {useState} from 'react'
import {ArrowRight,BookOpen,CheckCircle2,Database,GitCompareArrows,Search,ShieldAlert,Layers,Network,LoaderCircle} from 'lucide-react'
import {api} from './api'

type Row=Record<string,any>
const presets=[
 {label:'Authority resolution',query:'parcel success ratio'},
 {label:'Certified conflict',query:'carrier claim deadline'},
 {label:'Graph expansion',query:'OTD'},
 {label:'Scope isolation',query:'confidential supplier rebate'},
]
const modeLabels:Record<string,string>={keyword_strict:'Keyword strict',hybrid_text:'Hybrid text',multimodal_hybrid:'Multimodal hybrid',hybrid_authority:'Hybrid authority',multimodal_ontorank:'Ontology ranking'}
function percent(n:number|null|undefined){return n==null?'—':Math.round(n*100)+'%'}
function EvidenceList({result,other,onOpen}:{result:Row,other:Row,onOpen:(id:string)=>void}){
 const rank=new Map((other.results||[]).map((r:Row,i:number)=>[r.id,i+1]))
 return <section className="panel lab-results"><div className="panel-title"><h3><Layers size={17}/>{modeLabels[result.mode]||result.mode}</h3><span className="badge">{result.results.length} results</span></div>
 <div className="lab-coverage"><span>Effective mode <code>{result.effective_mode}</code></span><span>Vector coverage <strong>{percent(result.vector_coverage_ratio)}</strong></span></div>
 {result.vector_unavailable&&<p className="lab-notice">Embeddings unavailable; this is a lexical comparison.</p>}
 {!result.results.length&&<div className="empty small">No eligible matches.</div>}
 {result.results.map((r:Row,i:number)=>{const before=rank.get(r.id) as number|undefined;const breakdown=r.score_breakdown||{};return <article className="lab-hit" key={r.id}><div className="rank-number">{i+1}</div><div className="grow"><div className="row wrap"><button className="lab-title" onClick={()=>onOpen(r.id)}>{r.title}</button><span className={'badge '+r.status}>{r.status}</span>{breakdown.authority_resolution===1&&<span className="badge certified">Governed precedence</span>}{breakdown.graph_expansion===1&&<span className="badge learned">Graph neighbor</span>}</div><small>{r.domain_id} · {r.concept_key}</small><p>{r.body}</p><details><summary>Ranking signals</summary><div className="signal-grid">{Object.entries(breakdown).filter(([k])=>['bm25_score','vector_score','rrf_score','normalized_relevance','personalized_graph_score','status_boost','source_kind_boost','graph_boost','usage_boost','final_ontorank_score','authority_inherited_relevance','authority_inherited_score'].includes(k)).map(([k,v])=><div key={k}><small>{k.replaceAll('_',' ')}</small><strong>{typeof v==='number'?v.toFixed(4):'—'}</strong></div>)}</div></details></div>{before===undefined?<span className="rank-new">New</span>:before!==i+1?<span className="rank-new" title="Rank in other result">#{before}</span>:null}</article>})}
 </section>
}
export default function ContextLab({profiles,initialProfile,isDemo,onOpen}:{profiles:Row[],initialProfile:string,isDemo:boolean,onOpen:(id:string)=>void}){
 const [profile,setProfile]=useState(initialProfile),[query,setQuery]=useState(isDemo?'parcel success ratio':''),[baseline,setBaseline]=useState('multimodal_hybrid'),[busy,setBusy]=useState(false),[error,setError]=useState(''),[pair,setPair]=useState<[Row,Row]|null>(null)
 const selected=profiles.find(p=>p.id===profile)
 async function run(q=query){if(!selected||!q.trim()||busy)return;setBusy(true);setError('');setPair(null);try{const scope={domains:selected.domains,datasets:selected.datasets};const body={query:q,scope,top_k:8};const a=await api('/search',{...body,mode:baseline});const b=await api('/search',{...body,mode:'multimodal_ontorank'});setPair([a,b])}catch(e:any){setError(e.message)}finally{setBusy(false)}}
 const governed=pair?.[1]
 return <div className="management platform-page"><div className="section-title"><div><h1>Context lab</h1><p>Compare real retrieval results under the same agent scope.</p></div><span className="quiet-pill"><GitCompareArrows size={15}/> Live ablation</span></div>
 <section className="panel lab-query"><div className="lab-fields"><label>Agent profile<Select aria-label="Agent profile" value={profile} disabled={busy} onChange={e=>{setProfile(e.target.value);setPair(null)}}>{profiles.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</Select></label><label>Baseline<Select aria-label="Baseline" value={baseline} disabled={busy} onChange={e=>{setBaseline(e.target.value);setPair(null)}}>{['keyword_strict','hybrid_text','multimodal_hybrid','hybrid_authority'].map(m=><option key={m} value={m}>{modeLabels[m]}</option>)}</Select></label></div>
 <form className="lab-search" onSubmit={e=>{e.preventDefault();run()}}><Search size={19}/><input aria-label="Context query" placeholder="Search a business term, policy or source" value={query} onChange={e=>setQuery(e.target.value)} disabled={busy}/><button className="primary" disabled={busy||!query.trim()||!selected}>{busy?<LoaderCircle className="spin" size={16}/>:<GitCompareArrows size={16}/>} Compare retrieval</button></form>
 {isDemo&&<div className="row wrap lab-presets">{presets.map(p=><button key={p.label} disabled={busy} onClick={()=>{setQuery(p.query);setPair(null)}}>{p.label}<ArrowRight size={13}/></button>)}</div>}
 {selected&&<div className="lab-scope"><span><Database size={15}/>{selected.datasets.join(', ')}</span><span><Network size={15}/>{selected.domains.join(', ')}</span></div>}</section>
 {error&&<div role="alert" className="error">{error}</div>}
 {busy&&<div className="panel lab-loading"><LoaderCircle className="spin" size={23}/> Running both retrieval pipelines…</div>}
 {pair&&governed&&<><div className="lab-summary"><div className="manager-stat"><small>Eligible knowledge</small><strong>{governed.eligible_items}</strong></div><div className="manager-stat"><small>Authority resolutions</small><strong>{governed.resolutions?.length||0}</strong></div><div className="manager-stat"><small>Certified conflicts</small><strong>{governed.conflicts?.length||0}</strong></div><div className="manager-stat"><small>Graph-expanded matches</small><strong>{governed.results.filter((r:Row)=>r.score_breakdown?.graph_expansion===1).length}</strong></div></div>
 {governed.conflicts?.map((c:Row)=><div className="lab-alert" key={c.concept_key}><ShieldAlert size={20}/><div><strong>Conflicting certified definitions · {c.concept_key}</strong><p>These Pages conflict within a retrieved concept. Resolve it before applying that concept or its certified metric.</p><div className="row wrap">{c.item_ids.map((id:string)=><button key={id} onClick={()=>onOpen(id)}>{id}</button>)}</div></div></div>)}
 {governed.resolutions?.map((r:Row)=><div className="lab-resolution" key={r.learned_id}><CheckCircle2 size={18}/><div><strong>Governed Page takes precedence · {r.concept_key}</strong><p>Observation: {r.learned_id}. Approved: {r.governed_ids.join(', ')}.</p></div></div>)}
 <div className="lab-columns"><EvidenceList result={pair[0]} other={pair[1]} onOpen={onOpen}/><EvidenceList result={pair[1]} other={pair[0]} onOpen={onOpen}/></div><small>Rank movement is a comparison, not proof that the answer is correct. Both searches use the selected profile's datasets and domains.</small></>}
 {!pair&&!busy&&!error&&<div className="lab-placeholder"><BookOpen size={36}/><h3>Inspect the context before asking an agent</h3><p>See how lexical or dense candidates change when source authority, certified relationships and usage are applied.</p></div>}
 </div>
}

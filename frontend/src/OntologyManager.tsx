import {useEffect,useState} from 'react'
import {api} from './api'
import {KnowledgeEditor} from './Knowledge'
import {Heading,Tabs,ErrorMessage,Spinner,type Row} from './ui'
import {Select} from './Select'

export function OntologyManager({docs,inspect,onClose}:{docs:Row[];inspect:(id:string)=>void;onClose:()=>void}){
 const [tab,setTab]=useState('pages'),[report,setReport]=useState<Row|null>(null),[pages,setPages]=useState<Row[]>([]),[snippets,setSnippets]=useState<Row[]>([]),[domains,setDomains]=useState<Row[]>([])
 const [editor,setEditor]=useState<Row|null>(null),[editing,setEditing]=useState(false),[history,setHistory]=useState<Row[]>([]),[historyId,setHistoryId]=useState('')
 const [busy,setBusy]=useState(false),[error,setError]=useState(''),[message,setMessage]=useState('')
 const [domainTitle,setDomainTitle]=useState(''),[parent,setParent]=useState('')
 const [doc,setDoc]=useState(''),[evidence,setEvidence]=useState<Row[]>([]),[sourceId,setSourceId]=useState('')
 const [sourceKind,setSourceKind]=useState('document'),[sessions,setSessions]=useState<Row[]>([]),[session,setSession]=useState(''),[receipts,setReceipts]=useState<Row[]>([])
 const [query,setQuery]=useState(''),[ranker,setRanker]=useState('authority'),[results,setResults]=useState<Row|null>(null)
 async function refresh(){
   const [m,p,s,d]=await Promise.all([api('/ontology/manager'),api('/ontology/pages'),api('/ontology/snippets'),api('/ontology/domains')])
   setReport(m);setPages(p);setSnippets(s);setDomains(d)
 }
 useEffect(()=>{void refresh().catch(e=>setError(e.message));api('/sessions').then(setSessions).catch(e=>setError(e.message))},[])
 useEffect(()=>{let active=true;setSourceId('');setEvidence([]);if(doc)api('/documents/'+encodeURIComponent(doc)+'/evidence').then((r:Row[])=>{if(active)setEvidence(r.filter(e=>e.raw_text||e.table_markdown))}).catch(e=>{if(active)setError(e.message)});return()=>{active=false}},[doc])
 useEffect(()=>{let active=true;setSourceId('');setReceipts([]);if(session)api('/sessions/'+session+'/results').then((r:Row[])=>{if(active)setReceipts(r)}).catch(e=>{if(active)setError(e.message)});return()=>{active=false}},[session])
 async function act(fn:()=>Promise<unknown>,ok:string){setBusy(true);setError('');setMessage('');try{await fn();await refresh();setMessage(ok)}catch(e:any){setError(e.message)}finally{setBusy(false)}}
 function transition(p:Row,action:string){void act(()=>api('/ontology/pages/'+p.id+'/transition',{revision:p.revision,action}), 'Page '+action+' completed.')}
 async function viewHistory(id:string){try{if(historyId===id){setHistoryId('');return}setHistory(await api('/ontology/pages/'+id+'/history'));setHistoryId(id)}catch(e:any){setError(e.message)}}
 const counts=report?.counts||{}
 return <>
   <Heading title="Ontology Manager" description="Review modeled Pages, source-linked learned knowledge and context usage." action={<><button onClick={onClose}>Back to catalog</button><button disabled={busy} onClick={()=>void act(refresh,'Refreshed.')}>Refresh</button></>}/>
   <ErrorMessage message={error}/>{message&&<p className="notice" role="status">{message}</p>}
   {!report?<Spinner/>:<div className="ontology-kpis">{[['Domains',counts.domains],['Draft Pages',counts.drafts],['Active snippets',counts.active_snippets],['Context searches',report.usage.searches]].map(([k,v])=><div className="panel" key={k}><small>{k}</small><h2>{v}</h2></div>)}</div>}
   <Tabs label="Ontology manager" tabs={[{id:'pages',label:'Pages'},{id:'snippets',label:'Snippets'},{id:'sources',label:'Learning sources'},{id:'context',label:'Context search'},{id:'health',label:'Health'}]} value={tab} onChange={setTab}/>
   {tab==='pages'&&<section className="panel ontology-manager">
     <div className="toolbar"><h2>Modeled knowledge</h2><button className="primary" onClick={()=>{setEditor(null);setEditing(true)}}>Create Page</button></div>
     <details><summary>Domains and subdomains</summary>
       <div className="ontology-domain-list">{domains.map(d=><div key={d.id}><strong>{d.title}</strong>{d.parent_id&&<small> · {domains.find(p=>p.id===d.parent_id)?.title||d.parent_id}</small>}</div>)}</div>
       <form className="actions wrap" onSubmit={e=>{e.preventDefault();void act(async()=>{await api('/ontology/domains',{title:domainTitle,parent_id:parent||null});setDomainTitle('');setParent('')},'Domain created.')}}>
         <input aria-label="Domain name" required placeholder="New domain name" value={domainTitle} onChange={e=>setDomainTitle(e.target.value)}/>
         <Select aria-label="Parent domain" value={parent} options={[{value:'',label:'No parent'},...domains.map(d=>({value:d.id,label:d.title}))]} onChange={e=>setParent(e.target.value)}/>
         <button disabled={busy||!domainTitle.trim()}>Create domain</button>
       </form>
     </details>
     {editing?<KnowledgeEditor key={editor?.id||'new'} mode="page" entry={editor||undefined} docs={docs} onClose={()=>setEditing(false)} onSaved={()=>{setEditing(false);void act(refresh,'Draft saved.')}}/>:
     pages.length?pages.map(p=><article className="ontology-entry" key={p.id}>
       <div className="toolbar"><strong>{p.title}</strong><small>{p.state} · rev {p.revision}</small></div>
       <p>{p.description}</p><small>{p.concept_key} · {domains.find(d=>d.id===p.domain_id)?.title||p.domain_id}{!p.available?' · source unavailable':''}{p.effective_revision&&p.effective_revision!==p.revision?' · serving rev '+p.effective_revision:''}</small>
       <div className="actions wrap"><button disabled={busy} onClick={()=>{setEditor(p);setEditing(true)}}>Edit draft</button>{p.state==='draft'&&<button disabled={busy||!p.available} onClick={()=>transition(p,'publish')}>Publish</button>}{p.state==='published'&&<button disabled={busy||!p.available} onClick={()=>transition(p,'certify')}>Certify</button>}{p.state!=='archived'&&<button disabled={busy} onClick={()=>transition(p,'archive')}>Archive</button>}<button onClick={()=>void viewHistory(p.id)}>History</button></div>
       {historyId===p.id&&<div>{history.map(h=><p key={h.revision}><strong>v{h.revision} · {h.state}</strong> {h.description}</p>)}</div>}
       {p.evidence_links?.map((ev:Row)=><button key={ev.id} onClick={()=>inspect(ev.id)}>Source · {ev.filename} p. {ev.page_num}</button>)}
     </article>):<p className="muted">No Pages yet. Create a domain and draft a reusable business definition.</p>}
   </section>}
   {tab==='snippets'&&<section className="panel ontology-manager"><h2>Learned knowledge</h2><p className="muted">Source-linked observations, not certified facts.</p>{snippets.length?snippets.map(s=><article className="ontology-entry" key={s.id}>
    <div className="toolbar"><strong>{s.title}</strong><small>{s.available?'Available':s.state==='rejected'?'Rejected':'Inactive source'} · {s.source_kind}</small></div><p>{s.description}</p><blockquote>{s.quote}</blockquote><small>{s.concept_key} · {s.model||'Observation'}</small>
    <div className="actions wrap">{s.evidence_links?.map((ev:Row)=><button key={ev.id} onClick={()=>inspect(ev.id)}>Inspect source · p. {ev.page_num}</button>)}<button disabled={busy} onClick={()=>void act(()=>api('/ontology/snippets/'+s.id+'/review',{state:s.state==='rejected'?'active':'rejected'}),'Snippet updated.')}>{s.state==='rejected'?'Restore':'Reject'}</button></div>
   </article>):<p className="muted">No snippets. Learn from an authorized source.</p>}</section>}
   {tab==='sources'&&<section className="panel ontology-manager"><h2>Learning sources</h2><p>Automatic learning: <strong>{report?.auto_learn?'Enabled':'Off'}</strong></p><p className="muted">Automatic mode is set in .env. Manual learning sends the selected text or SQL excerpt to Gemini. It does not send query result rows.</p>
     <label>Source type<Select value={sourceKind} options={[{value:'document',label:'Document evidence'},{value:'sql',label:'Saved SQL receipt'}]} onChange={e=>{setSourceKind(e.target.value);setSourceId('')}}/></label>
     {sourceKind==='document'?<><label>Document<Select value={doc} searchable options={docs.filter(d=>d.status==='ready'&&d.active).map(d=>({value:d.id,label:d.filename}))} placeholder="Choose active document" onChange={e=>setDoc(e.target.value)}/></label><label>Evidence<Select value={sourceId} searchable options={evidence.map(e=>({value:e.id,label:'Page '+e.page_num+' · '+(e.raw_text||e.table_markdown||'').slice(0,100)}))} placeholder="Choose evidence" onChange={e=>setSourceId(e.target.value)}/></label></>:<><label>Conversation<Select value={session} searchable options={sessions.map(s=>({value:s.id,label:s.title}))} placeholder="Choose conversation" onChange={e=>setSession(e.target.value)}/></label><label>Receipt<Select value={sourceId} searchable options={receipts.map(r=>({value:r.id,label:(r.sql||r.id).slice(0,100)}))} placeholder="Choose executed SQL" onChange={e=>setSourceId(e.target.value)}/></label></>}
     <button className="primary" disabled={busy||!sourceId} onClick={()=>void act(()=>api('/ontology/learn',{source_kind:sourceKind,source_id:sourceId,session_id:sourceKind==='sql'?session:null,authorize_model:true}),'Learning run finished; review results.')}>Authorize and learn</button>
     <h3>Recent runs</h3>{report?.learning_runs?.map((r:Row)=><div className="ontology-entry" key={r.id}><strong>{r.source_kind} · {r.state}</strong><p>{r.accepted} accepted · {r.rejected} rejected {r.error||''}</p><small>{r.updated_at}</small></div>)}
   </section>}
   {tab==='context'&&<section className="panel ontology-manager"><h2>Context ranking</h2><form className="actions wrap" onSubmit={e=>{e.preventDefault();void act(async()=>setResults(await api('/ontology/context-search',{query,ranker})),'Search complete.')}}><input required aria-label="Context question" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Business definition…"/><Select value={ranker} options={[{value:'bm25',label:'BM25'},{value:'authority',label:'Authority-aware'},{value:'hybrid',label:'Hybrid + authority'}]} onChange={e=>setRanker(e.target.value)}/><button className="primary" disabled={busy||!query.trim()}>Search</button><button type="button" disabled={busy} onClick={()=>void act(()=>api('/ontology/context-index',{}),'Context embedding index built.')}>Build embedding index</button></form>
     {results?.possible_conflicts?.map((c:Row)=><p className="notice" key={c.domain_id+':'+c.concept_key}>Possible conflict: {c.concept_key} · {c.status.replaceAll('_',' ')}</p>)}
     {results?.results?.map((r:Row)=><article className="ontology-entry" key={r.id}><strong>{r.title}</strong><small> · {r.kind} {r.score!=null?' · '+r.score.toFixed(3):''}</small><p>{r.description}</p>{r.signals&&<small>{Object.entries(r.signals).map(([k,v])=>k+': '+v).join(' · ')}</small>}<div className="actions"><button disabled={busy} onClick={()=>void act(()=>api('/ontology/feedback',{search_id:results.search_id,asset_id:r.id,rating:'helpful'}),'Feedback saved.')}>Helpful</button><button disabled={busy} onClick={()=>void act(()=>api('/ontology/feedback',{search_id:results.search_id,asset_id:r.id,rating:'unhelpful'}),'Feedback saved.')}>Not helpful</button></div></article>)}
   </section>}
   {tab==='health'&&<section className="panel ontology-manager"><h2>Knowledge health</h2><p>Usage window: {report?.usage.window}</p><p>{report?.usage.empty_searches||0} searches without results · {report?.counts.inactive_snippets||0} inactive snippets</p><h3>Review suggestions</h3>{report?.learned_only?.map((g:Row,i:number)=><p className="notice" key={'learned-'+i}>Consider a reviewed Page for {g.concept_key} ({g.assets.length} learned observations).</p>)}{report?.usage.recent_misses?.map((q:string,i:number)=><p className="notice" key={i}>Consider adding context for “{q}”</p>)}{report?.possible_conflicts?.map((c:Row,i:number)=><article className="ontology-entry" key={i}><strong>Review concept · {c.concept_key}</strong><p>{c.assets.map((a:Row)=>a.title+' ('+a.kind+')').join(' · ')}</p><small>Shared concept key indicates possible overlap; inspect definitions before resolving.</small></article>)}<h3>Context use</h3><div className="table-wrap"><table><thead><tr><th>Asset ID</th><th>Retrieved</th><th>Cited</th><th>Helpful</th><th>Unhelpful</th></tr></thead><tbody>{Object.entries(report?.usage.assets||{}).map(([id,v])=>{const a=v as Row;return <tr key={id}><td className="mono break">{id}</td><td>{a.retrieved}</td><td>{a.cited}</td><td>{a.helpful}</td><td>{a.unhelpful}</td></tr>})}</tbody></table></div></section>}
 </>
}

import {useEffect,useState} from 'react'
import {api} from './api'
import {Select} from './Select'
import {ErrorMessage,Spinner,type Row} from './ui'

export function OntologyAssets({domains,onChanged,onLearn}:{domains:Row[];onChanged:()=>void;onLearn:(id:string)=>void}){
 const [kind,setKind]=useState('dataset'),[domain,setDomain]=useState(''),[query,setQuery]=useState(''),[q,setQ]=useState(''),[offset,setOffset]=useState(0)
 const [result,setResult]=useState<Row|null>(null),[selected,setSelected]=useState(''),[asset,setAsset]=useState<Row|null>(null),[trust,setTrust]=useState<Row|null>(null)
 const [status,setStatus]=useState('certified'),[reason,setReason]=useState(''),[assign,setAssign]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false),[message,setMessage]=useState(''),[revision,setRevision]=useState(0)
 const domainOptions=domains.map(d=>({value:d.id,label:d.title}))
 useEffect(()=>{let active=true;setResult(null);const params=new URLSearchParams({kind,query:q,offset:String(offset),limit:'40'});if(domain)params.set('domain_id',domain);api('/ontology?'+params).then(r=>{if(active)setResult(r)}).catch(e=>{if(active)setError(e.message)});return()=>{active=false}},[kind,domain,q,offset,revision])
 useEffect(()=>{let active=true;setAsset(null);setTrust(null);setReason('');setMessage('');if(selected)Promise.all([api('/ontology/assets/'+encodeURIComponent(selected)),api('/ontology/assets/'+encodeURIComponent(selected)+'/trust')]).then(([a,t])=>{if(active){setAsset(a);setTrust(t);setStatus(t.trust.state)}}).catch(e=>{if(active)setError(e.message)});return()=>{active=false}},[selected,revision])
 async function mutate(fn:()=>Promise<unknown>,ok:string){setBusy(true);setError('');try{await fn();setRevision(r=>r+1);onChanged();setMessage(ok)}catch(e:any){setError(e.message)}finally{setBusy(false)}}
 const assigned=(asset?.relationships||[]).filter((r:Row)=>r.kind==='contains'&&r.to===selected&&r.from.startsWith('domain:')).map((r:Row)=>r.from)
 return <section className="panel ontology-manager">
   <h2>Asset trust and domain membership</h2>
   <p className="muted">Review live datasets, metrics, documents and concepts. Certification is bound to an asset version. Deprecated assets are excluded from automatic context and dependent knowledge.</p>
   <ErrorMessage message={error}/>{message&&<p className="notice">{message}</p>}
   <form className="actions wrap" onSubmit={e=>{e.preventDefault();setQ(query);setOffset(0)}}>
     <Select aria-label="Asset kind" value={kind} options={['dataset','metric','concept','document'].map(k=>({value:k,label:k}))} onChange={e=>{setKind(e.target.value);setOffset(0)}}/>
     <Select aria-label="Domain filter" value={domain} options={[{value:'',label:'All domains'},...domainOptions]} onChange={e=>{setDomain(e.target.value);setOffset(0)}}/>
     <input value={query} placeholder="Search assets" onChange={e=>setQuery(e.target.value)}/><button>Search</button>
   </form>
   {!result?<Spinner/>:<><div className="table-wrap"><table><thead><tr><th>Name</th><th>Trust</th><th>Context</th></tr></thead><tbody>{result.results.map((r:Row)=><tr key={r.id}><td><button className="link-button" onClick={()=>setSelected(r.id)}>{r.title}</button></td><td>{r.trust?.state||'unreviewed'}{r.trust?.stale?' · stale review':''}</td><td>{r.context_excluded?r.context_excluded.replaceAll('_',' '):'Eligible'}</td></tr>)}</tbody></table></div><div className="actions"><button disabled={!offset} onClick={()=>setOffset(o=>Math.max(0,o-40))}>Previous</button><small>{result.total} assets</small><button disabled={offset+40>=result.total} onClick={()=>setOffset(o=>o+40)}>Next</button></div></>}
   {selected&&(!asset||!trust?<Spinner/>:<article className="ontology-entry">
     <div className="toolbar"><strong>{asset.title}</strong><button onClick={()=>setSelected('')}>Close</button></div><p>{asset.description}</p>
     <small>Current trust: {trust.trust.state} {trust.trust.stale?'· previous certification not current':''} · Version {trust.version.slice(0,12)}</small>
     {trust.context_excluded&&<p className="notice">Excluded: {trust.context_excluded.replaceAll('_',' ')}</p>}
     <form className="ontology-rank-config" onSubmit={e=>{e.preventDefault();void mutate(()=>api('/ontology/assets/'+encodeURIComponent(selected)+'/trust',{state:status,reason,expected_version:trust.version},'PUT'),'Trust decision recorded.')}}>
       <label>Trust state<Select value={status} options={['unreviewed','certified','deprecated'].map(s=>({value:s,label:s}))} onChange={e=>setStatus(e.target.value)}/></label>
       <label>Reason<textarea required maxLength={1000} rows={2} value={reason} onChange={e=>setReason(e.target.value)}/></label>
       <button disabled={busy||!reason.trim()}>Save trust decision</button>
     </form>
     {trust.history.length>0&&<details><summary>Review history ({trust.history.length})</summary>{trust.history.map((r:Row)=><p key={r.revision}><strong>{r.state}</strong> · {r.reason} <small>{r.created_at}</small></p>)}</details>}
     <h3>Direct domain memberships</h3>
     <div className="actions wrap">{assigned.map((id:string)=><button disabled={busy} key={id} onClick={()=>void mutate(()=>api('/ontology/domains/'+encodeURIComponent(id)+'/membership',{asset_id:selected,assigned:false},'PUT'),'Membership removed.')}>{domains.find(d=>d.id===id)?.title||id} · Remove</button>)}</div>
     <div className="actions wrap"><Select value={assign} options={domainOptions.filter(d=>!assigned.includes(d.value))} placeholder="Assign to domain" onChange={e=>setAssign(e.target.value)}/><button disabled={busy||!assign||assigned.includes(assign)} onClick={()=>void mutate(()=>api('/ontology/domains/'+encodeURIComponent(assign)+'/membership',{asset_id:selected,assigned:true},'PUT'),'Domain assigned.')}>Assign</button></div>
     {['dataset','metric','concept'].includes(asset.kind)&&!asset.context_excluded&&<button onClick={()=>onLearn(selected)}>Learn from catalog metadata</button>}
   </article>)}
 </section>
}

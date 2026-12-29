import { useEffect, useRef, useState } from 'react'
import { ArrowRight, BookOpen, Database, FileText, Sigma } from 'lucide-react'
import { api } from './api'
import { Select } from './Select'
import { Empty, ErrorMessage, Heading, Spinner, type Row } from './ui'

const icons = { dataset: Database, metric: Sigma, concept: BookOpen, document: FileText }
const kinds = [
  {value:'',label:'All assets'}, {value:'dataset',label:'Datasets'},
  {value:'metric',label:'Metrics'}, {value:'concept',label:'Concepts'},
  {value:'document',label:'Documents'},
]

export function AssetDetail({ asset, choose, inspect }: {
  asset: Row
  choose?: (id: string) => void
  inspect?: (id: string) => void
}) {
  const [error, setError] = useState('')
  useEffect(()=>setError(''),[asset.id])
  const m = asset.definition
  async function openSource() {
    try {
      const entries: Row[] = await api('/documents/'+asset.document_id+'/evidence')
      const item = entries.find(e=>e.page_image_path)||entries[0]
      if(!item) throw Error('This document has no evidence')
      inspect?.(item.id)
    } catch(e:any) { setError(e.message) }
  }
  return <div className="asset-detail">
    <h2>{asset.title}</h2>
    <p>{asset.description}</p>
    <div className="muted">Source: {asset.source}{asset.snapshot_id && <span title={asset.snapshot_id}> · Snapshot {asset.snapshot_id.slice(-8)}</span>}</div>
    {asset.grain&&<section><h3>Data grain</h3><p>{asset.grain}</p>{asset.key?.length>0&&<small>Key: {asset.key.join(', ')} · {asset.key_check?.replaceAll('_',' ')}</small>}</section>}
    {m&&<section><h3>Metric definition</h3><p>Base table: <strong>{m.base_table}</strong></p><pre className="sql">{m.sql_expression}</pre><p>Fixed filters: {Object.entries(m.default_filters||{}).map(([k,v])=>k+' = '+v).join(', ')||'None'}</p><p>Grouping: {m.allowed_dimensions.join(', ')||'Total'} · Date: {m.time_column}</p></section>}
    {asset.columns&&<section><h3>Columns</h3><div className="table-wrap"><table><thead><tr><th>Name</th><th>Type</th><th>Examples</th></tr></thead><tbody>{asset.columns.map((c:Row)=><tr key={c.name}><td>{c.name}</td><td>{c.type}</td><td>{c.values?.slice(0,4).join(', ')||'—'}</td></tr>)}</tbody></table></div></section>}
    {asset.kind==='document'&&<section><p>{asset.pages} pages · {asset.processing_strategy} · {asset.evidence_count??'—'} evidence items</p><p className="mono break">{asset.sha256}</p>{inspect&&<button onClick={openSource}>Inspect source evidence</button>}<ErrorMessage message={error}/></section>}
    {!!asset.relationships?.length&&<section><h3>Relationships</h3>{asset.relationships.map((r:Row,i:number)=><div className="relation" key={i}><strong>{r.from} <ArrowRight size={13}/> {r.to}</strong><small>{r.kind.replaceAll('_',' ')}{r.cardinality?' · '+r.cardinality:''}</small>{r.join_condition&&<p className="mono">{r.join_condition}</p>}{r.note&&<p>{r.note}</p>}</div>)}</section>}
    {!!asset.related_assets?.length&&<section><h3>Related assets</h3><div className="actions wrap">{asset.related_assets.map((r:Row)=>
      choose ? <button key={r.id} onClick={()=>choose(r.id)}>{r.title}</button> : <span className="badge" key={r.id}>{r.title}</span>)}</div></section>}
  </div>
}

export function Ontology({inspect}:{inspect:(id:string)=>void}) {
  const [kind,setKind]=useState('')
  const [query,setQuery]=useState('')
  const [search,setSearch]=useState('')
  const [offset,setOffset]=useState(0)
  const [report,setReport]=useState<Row|null>(null)
  const [asset,setAsset]=useState<Row|null>(null)
  const [loading,setLoading]=useState(true)
  const [error,setError]=useState('')
  const request=useRef(0)
  useEffect(()=>{
    let active=true
    const params=new URLSearchParams({query:search,limit:'30',offset:String(offset)})
    if(kind)params.set('kind',kind)
    setLoading(true);setError('')
    api('/ontology?'+params).then(d=>{if(active)setReport(d)}).catch(e=>{if(active)setError(e.message)}).finally(()=>{if(active)setLoading(false)})
    return()=>{active=false}
  },[search,kind,offset])
  async function choose(id:string) {
    const seq=++request.current
    setError('');setAsset(null)
    try {const item=await api('/ontology/assets/'+encodeURIComponent(id));if(seq===request.current)setAsset(item)}
    catch(e:any){if(seq===request.current)setError(e.message)}
  }
  return <>
    <Heading title="Ontology" description="Inspect the semantic definitions, registered data, relationships and source assets used by the Data Agent."/>
    <section className="panel controls">
      <form className="fields" onSubmit={e=>{e.preventDefault();setOffset(0);setSearch(query.trim())}}>
        <label>Find an asset<input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Revenue, customer grain, refund events…"/></label>
        <label>Asset type<Select aria-label="Asset type" options={kinds} value={kind} onChange={e=>{setKind(e.target.value);setOffset(0)}}/></label>
        <button className="primary">Search catalog</button>
      </form>
      {report&&<p className="muted">{report.counts.dataset} datasets · {report.counts.metric} metrics · {report.counts.concept} concepts · {report.counts.document} documents</p>}
      {report?.warnings?.map((w:string)=><p className="notice" key={w}>{w}</p>)}
    </section>
    <ErrorMessage message={error}/>
    <div className="catalog-grid">
      <section className="panel">
        <div className="toolbar"><h2>Assets</h2><span className="muted">{report?.total??0} matches</span></div>
        {loading?<Spinner label="Loading catalog…"/>:!report?.results?.length?<Empty title="No matching assets">Try a different name or asset type.</Empty>:<div className="catalog-list">
          {report.results.map((a:Row)=>{const Icon=icons[a.kind as keyof typeof icons]||BookOpen;return <button key={a.id} className={'asset-row '+(asset?.id===a.id?'selected':'')} onClick={()=>choose(a.id)}><Icon size={18}/><span><strong>{a.title}</strong><small>{a.kind} · {a.id}</small></span><ArrowRight size={15}/></button>})}
        </div>}
        {report&&report.total>30&&<div className="toolbar"><button disabled={offset===0||loading} onClick={()=>setOffset(Math.max(0,offset-30))}>Previous</button><span>{offset+1}–{Math.min(offset+30,report.total)}</span><button disabled={offset+30>=report.total||loading} onClick={()=>setOffset(offset+30)}>Next</button></div>}
      </section>
      <section className="panel controls">{asset?<AssetDetail asset={asset} choose={choose} inspect={inspect}/>:<Empty title="Select an asset">View definitions, schema, or declared relationships here.</Empty>}</section>
    </div>
  </>
}

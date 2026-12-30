import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import {useEffect,useRef,useState} from 'react'
import {ArrowRight,BookOpen,Database,FileText,Sigma,Network,RefreshCw,ChevronLeft,ChevronRight,FolderTree,NotebookPen,Plus,Trash2,Pencil} from 'lucide-react'
import {api} from './api'
import {Select} from './Select'
import {KnowledgeEditor} from './Knowledge'
import {OntologyManager} from './OntologyManager'
import {Empty,ErrorMessage,Heading,Spinner,FilterInput,Tabs,fmt,type Row} from './ui'

const icons={domain:FolderTree,dataset:Database,metric:Sigma,concept:BookOpen,document:FileText,knowledge:NotebookPen,page:BookOpen,snippet:FileText}
const kinds=[{value:'domain',label:'Domains'},{value:'dataset',label:'Datasets'},{value:'metric',label:'Metrics'},{value:'concept',label:'Concepts'},{value:'document',label:'Documents'},{value:'knowledge',label:'Knowledge'},{value:'page',label:'Pages'},{value:'snippet',label:'Snippets'}]
function AssetIcon({kind,size=17}:{kind:string;size?:number}){const Icon=icons[kind as keyof typeof icons]||BookOpen;return <Icon size={size}/>}

function Columns({asset}:{asset:Row}){
 const [filter,setFilter]=useState('')
 const cols=(asset.columns||[]).filter((c:Row)=>c.name.toLowerCase().includes(filter.toLowerCase()))
 return <div className="asset-detail"><FilterInput label="Filter columns" placeholder="Filter columns" value={filter} onChange={setFilter}/><div className="table-wrap"><table><thead><tr><th>Column</th><th>Type</th><th>Sample values</th></tr></thead><tbody>{cols.map((c:Row)=><tr key={c.name}><td><strong>{c.name}</strong>{asset.key?.includes(c.name)&&<small>Declared key</small>}</td><td className="mono">{c.type}</td><td>{c.values?.slice(0,4).join(', ')||'—'}</td></tr>)}</tbody></table></div>{!cols.length&&<Empty title="No matching columns"/>}</div>
}
function Relations({asset,choose}:{asset:Row;choose?:(id:string)=>void}){
 const title=(id:string)=>asset.related_assets?.find((r:Row)=>r.id===id)?.title||(id===asset.id?asset.title:id)
 const link=(id:string)=>choose&&id!==asset.id?<button className="link-button" onClick={()=>choose(id)}>{title(id)}</button>:<span>{title(id)}</span>
 return <div className="asset-detail">{asset.relationships?.length?asset.relationships.map((r:Row,i:number)=><div className="relation" key={i}><strong>{link(r.from)}<ArrowRight size={14}/>{link(r.to)}</strong><small>{r.kind.replaceAll('_',' ')}{r.cardinality?' · '+r.cardinality:''}</small>{r.join_condition&&<pre className="sql">{r.join_condition}</pre>}{r.note&&<p>{r.note}</p>}</div>):<Empty icon={<Network size={22}/>} title="No declared relationships">This asset has no explicit links in the current ontology.</Empty>}</div>
}
export function AssetDetail({asset,choose,inspect,full=false}:{asset:Row;choose?:(id:string)=>void;inspect?:(id:string)=>void;full?:boolean}){
 const [error,setError]=useState(''),[tab,setTab]=useState('overview')
 useEffect(()=>{setError('');setTab('overview')},[asset.id])
 const m=asset.definition
 async function openSource(){
   try{const entries:Row[]=await api('/documents/'+asset.document_id+'/evidence');const item=entries.find(e=>e.element_type==='page_image')||entries[0];if(!item)throw Error('No evidence available for this document.');inspect?.(item.id)}
   catch(e:any){setError(e.message)}
 }
 const tabs=[{id:'overview',label:'Overview'},...(asset.columns?[{id:'columns',label:'Columns ('+asset.columns.length+')'}]:[]),{id:'relations',label:'Relationships ('+(asset.relationships?.length||0)+')'}]
 const overview=<div className="asset-detail"><p>{asset.description}</p>
   {asset.trust&&<div className="notice">Trust: {asset.trust.state}{asset.trust.stale?' · earlier review is stale':''}{asset.context_excluded?' · excluded from context: '+asset.context_excluded.replaceAll('_',' '):''}</div>}
   {asset.body&&<section className="markdown"><ReactMarkdown remarkPlugins={[remarkGfm]} components={{img:()=>null}}>{asset.body}</ReactMarkdown></section>}
   {!!asset.source_asset_ids?.length&&<section><h3>Source assets</h3>{asset.source_asset_ids.map((id:string)=><div key={id}>{choose?<button onClick={()=>choose(id)}>{asset.related_assets?.find((a:Row)=>a.id===id)?.title||id}</button>:id}</div>)}</section>}
   <dl className="meta-grid">
     <div><dt>Asset type</dt><dd style={{textTransform:'capitalize'}}>{asset.kind}</dd></div>
     {asset.row_count!=null&&<div><dt>Rows</dt><dd>{fmt(asset.row_count)}</dd></div>}
     {asset.columns&&<div><dt>Columns</dt><dd>{asset.columns.length}</dd></div>}
     <div><dt>Source</dt><dd>{asset.source}</dd></div>
     {asset.snapshot_id&&<div><dt>Snapshot</dt><dd title={asset.snapshot_id} className="mono">{asset.snapshot_id.slice(-12)}</dd></div>}
   </dl>
   {asset.kind==='dataset'&&<section><h3>Data grain</h3><p>{asset.grain||'No grain definition declared for this snapshot.'}</p>{asset.key?.length>0&&<div><small>Declared key</small><p className="mono">{asset.key.join(', ')}</p><small>{asset.key_check?.replaceAll('_',' ')}</small></div>}</section>}
   {m&&<section><h3>Metric definition</h3><p>Base table: <strong>{m.base_table}</strong></p><pre className="sql">{m.sql_expression}</pre><dl className="meta-grid"><div><dt>Fixed filters</dt><dd>{Object.entries(m.default_filters||{}).map(([k,v])=>k+' = '+v).join(', ')||'None'}</dd></div><div><dt>Date field</dt><dd>{m.time_column}</dd></div><div><dt>Group by</dt><dd>{m.allowed_dimensions?.join(', ')||'Total'}</dd></div></dl></section>}
   {asset.kind==='document'&&asset.classification&&<section><h3>Document classification</h3><p><strong>{asset.classification.label.replaceAll('_',' ')}</strong> · {asset.classification.taxonomy_name}</p><small>Model prediction · {asset.classification.model}</small><p className="break">{asset.classification.source.quote}</p>{inspect&&<button onClick={()=>inspect(asset.classification.source.evidence_id)}>Inspect source · Page {asset.classification.source.page} <ArrowRight size={14}/></button>}</section>}
   {asset.kind==='document'&&<section><h3>Source document</h3><dl className="meta-grid"><div><dt>Pages</dt><dd>{asset.pages}</dd></div><div><dt>Evidence</dt><dd>{asset.evidence_count??'—'}</dd></div><div><dt>Processing</dt><dd>{asset.processing_strategy} · v{asset.generation||1}{asset.active_version?' · active':' · historical'}</dd></div></dl>{inspect&&<div className="actions"><button onClick={openSource}>Inspect evidence <ArrowRight size={15}/></button><a className="subtle-link" href={'/api/documents/'+asset.document_id+'/source'}>Download original</a></div>}<details><summary>Source hash</summary><p className="mono break">{asset.sha256}</p></details><ErrorMessage message={error}/></section>}
   {['knowledge','page','snippet'].includes(asset.kind)&&<section><h3>Source evidence</h3>{asset.state&&<p>{asset.state} · {asset.concept_key}</p>}{asset.quote&&<blockquote>{asset.quote}</blockquote>}{asset.evidence_links?.length?asset.evidence_links.map((e:Row)=><div className="knowledge-link" key={e.id}><FileText size={16}/><span>{e.filename} · p. {e.page_num} · {e.element_type.replaceAll('_',' ')}</span>{inspect&&<button onClick={()=>inspect(e.id)}>Inspect <ArrowRight size={14}/></button>}</div>):<p className="muted">{asset.source_kind==='sql'?'Observed SQL receipt · '+asset.source_id:asset.source_kind==='catalog'?'Catalog source · '+asset.source_id:'User-authored context without document evidence.'}</p>}{!!asset.aliases?.length&&<small>Aliases: {asset.aliases.join(', ')}</small>}</section>}
   {!!asset.related_assets?.length&&<section><h3>Related assets</h3><div className="actions wrap">{asset.related_assets.map((r:Row)=>choose?<button key={r.id} onClick={()=>choose(r.id)}><AssetIcon kind={r.kind} size={14}/>{r.title}</button>:<span className="badge" key={r.id}>{r.title}</span>)}</div></section>}
 </div>
 return <div className="asset-detail">
   <div><small style={{textTransform:'capitalize'}}>{asset.kind}</small><h2><AssetIcon kind={asset.kind} size={22}/>{asset.title}</h2><small className="mono" style={{marginTop:4}}>{asset.id}</small></div>
   {full?<><Tabs tabs={tabs} value={tab} onChange={setTab} label="Asset details"/>{tab==='overview'?overview:tab==='columns'?<Columns key={asset.id} asset={asset}/>:<Relations asset={asset} choose={choose}/>}</>:<>{overview}{asset.columns&&<details><summary>Columns ({asset.columns.length})</summary><Columns asset={asset}/></details>}{!!asset.relationships?.length&&<details><summary>Relationships ({asset.relationships.length})</summary><Relations asset={asset} choose={choose}/></details>}</>}
 </div>
}
export function Ontology({docs,inspect,snapshotId}:{docs:Row[];inspect:(id:string)=>void;snapshotId?:string}){
 const [manager,setManager]=useState(false)
 const [kind,setKind]=useState(''),[query,setQuery]=useState(''),[offset,setOffset]=useState(0),[report,setReport]=useState<Row|null>(null),[asset,setAsset]=useState<Row|null>(null)
 const [loading,setLoading]=useState(true),[detailLoading,setDetailLoading]=useState(false),[error,setError]=useState(''),[revision,setRevision]=useState(0)
 const [editor,setEditor]=useState<{entry?:Row;initialAsset?:Row|null}|null>(null),[records,setRecords]=useState<Row[]>([]),[confirmDelete,setConfirmDelete]=useState<Row|null>(null),[deleting,setDeleting]=useState(false)
 const request=useRef(0),selected=useRef(''),readyIds=docs.filter(d=>d.status==='ready').map(d=>d.id+':'+d.active+':'+(d.classification?.run_id||'')).join(',')
 async function choose(id:string){
   const seq=++request.current;selected.current=id;setEditor(null);setConfirmDelete(null);setError('');setDetailLoading(true);setAsset(null)
   try{const item=await api('/ontology/assets/'+encodeURIComponent(id));if(seq===request.current)setAsset(item)}
   catch(e:any){if(seq===request.current){setError(e.message);selected.current=''}}finally{if(seq===request.current)setDetailLoading(false)}
 }
 useEffect(()=>{
   let active=true;setLoading(true)
   const timer=setTimeout(()=>{
     const params=new URLSearchParams({query:query.trim(),limit:'30',offset:String(offset)})
     if(kind)params.set('kind',kind)
     api('/ontology?'+params).then(d=>{if(active){setReport(d);setError('');if(!d.results.some((r:Row)=>r.id===selected.current)){if(d.results.length)void choose(d.results[0].id);else{selected.current='';setAsset(null)}}}}).catch(e=>{if(active)setError(e.message)}).finally(()=>{if(active)setLoading(false)})
   },180)
   return()=>{active=false;clearTimeout(timer)}
 },[query,kind,offset,readyIds,revision,snapshotId])
 useEffect(()=>{let active=true;api('/ontology/knowledge').then(rows=>{if(active)setRecords(rows)}).catch(e=>{if(active)setError(e.message)});return()=>{active=false}},[readyIds,revision,snapshotId])
 useEffect(()=>{if(selected.current&&!editor)void choose(selected.current)},[readyIds,revision,snapshotId])
 async function remove(entry:Row){
   setDeleting(true);setError('')
   try{await api('/ontology/knowledge/'+entry.id+'?revision='+entry.revision,undefined,'DELETE');setConfirmDelete(null);if(asset?.id==='knowledge:'+entry.id){selected.current='';setAsset(null)}setRevision(v=>v+1)}
   catch(e:any){setError(e.message)}finally{setDeleting(false)}
 }
 const record=asset?.kind==='knowledge'?records.find(r=>'knowledge:'+r.id===asset.id):null
 const inactive=records.filter(r=>!r.active)
 if(manager)return <OntologyManager docs={docs} inspect={inspect} onClose={()=>{setManager(false);setRevision(v=>v+1)}}/>
 return <>
   <Heading title="Ontology" description="Explore datasets, business definitions and linked source evidence." action={<><button onClick={()=>setManager(true)}>Manage ontology</button><button onClick={()=>{setRevision(v=>v+1);if(selected.current)void choose(selected.current)}}><RefreshCw size={15}/> Refresh</button><button className="primary" onClick={()=>{setConfirmDelete(null);setEditor({initialAsset:asset})}}><Plus size={15}/> Add knowledge</button></>}/>
   <ErrorMessage message={error}/>
   {report?.warnings?.map((w:string)=><p className="notice" key={w}>{w}</p>)}
   <section className="panel catalog-grid">
     <aside className="catalog-sidebar" aria-label="Asset browser">
       <div className="toolbar"><h2>Assets</h2><span className="muted">{report?.total??0}</span></div>
       <FilterInput label="Find assets" placeholder="Filter assets" value={query} onChange={v=>{setQuery(v);setOffset(0)}}/>
       <div style={{padding:'0 12px 8px'}}><Select aria-label="Asset type" options={[{value:'',label:'All asset types'},...kinds]} value={kind} onChange={e=>{setKind(e.target.value);setOffset(0)}}/></div>
       {loading?<Spinner/>:!report?.results?.length?<Empty title="No matches"/>:kinds.map(k=>{
         const list=report.results.filter((a:Row)=>a.kind===k.value)
         return list.length>0&&<div className="catalog-group" key={k.value}><div className="catalog-group-title"><AssetIcon kind={k.value} size={15}/>{k.label}<small>{report.counts[k.value]}</small></div><div className="catalog-list">{list.map((a:Row)=><button key={a.id} className={'asset-row '+(asset?.id===a.id?'selected':'')} title={a.title} onClick={()=>choose(a.id)}><AssetIcon kind={a.kind} size={16}/><span><strong>{a.title}</strong></span></button>)}</div></div>
       })}
       {(!kind||kind==='knowledge')&&inactive.length>0&&<div className="catalog-group"><div className="catalog-group-title">Inactive knowledge <small>{inactive.length}</small></div>{inactive.map(r=><button key={r.id} className="asset-row" onClick={()=>{setEditor({entry:r});setConfirmDelete(null)}}><NotebookPen size={16}/><span><strong>{r.title}</strong><small>Source or snapshot unavailable</small></span></button>)}</div>}
       {report&&report.total>30&&<div className="toolbar"><button className="iconbtn" aria-label="Previous assets" disabled={!offset||loading} onClick={()=>setOffset(Math.max(0,offset-30))}><ChevronLeft size={17}/></button><small>{offset+1}–{Math.min(offset+30,report.total)} of {report.total}</small><button className="iconbtn" aria-label="Next assets" disabled={offset+30>=report.total||loading} onClick={()=>setOffset(offset+30)}><ChevronRight size={17}/></button></div>}
     </aside>
     <div className="catalog-detail">{editor?<><KnowledgeEditor key={editor.entry?.id||'new'} {...editor} docs={docs} onClose={()=>setEditor(null)} onSaved={r=>{setEditor(null);setRevision(v=>v+1);setKind('knowledge');setQuery('');setOffset(0);void choose('knowledge:'+r.id)}}/>{editor.entry&&!editor.entry.active&&<button onClick={()=>setConfirmDelete(editor.entry!)}><Trash2 size={15}/> Remove inactive knowledge</button>}</>:detailLoading?<Spinner label="Loading asset…"/>:asset?<>{record&&<div className="knowledge-actions"><button onClick={()=>setEditor({entry:record})}><Pencil size={14}/> Edit</button><button onClick={()=>setConfirmDelete(record)} aria-label="Delete knowledge"><Trash2 size={15}/></button></div>}<AssetDetail asset={asset} full choose={choose} inspect={inspect}/></>:<Empty icon={<Network size={24}/>} title="Explore an asset">Select an asset or add workspace knowledge.</Empty>}
     {confirmDelete&&<div className="notice knowledge-confirm" role="alert"><span>Remove “{confirmDelete.title}” from workspace knowledge? Original documents are not affected.</span><div className="actions"><button disabled={deleting} onClick={()=>{setEditor(null);void remove(confirmDelete)}}>{deleting?'Removing…':'Remove'}</button><button disabled={deleting} onClick={()=>setConfirmDelete(null)}>Cancel</button></div></div>}</div>
   </section>
 </>
}

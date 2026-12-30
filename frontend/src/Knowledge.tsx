import {useEffect,useState} from 'react'
import {Plus,X,FileText} from 'lucide-react'
import {api} from './api'
import {Select} from './Select'
import {ErrorMessage,Spinner,type Row} from './ui'

async function loadAssets(includePages=false){
 const rows:Row[]=[]
 for(let offset=0;;offset+=100){
   const page=await api('/ontology?limit=100&offset='+offset)
   rows.push(...page.results.filter((r:Row)=>!['knowledge','snippet'].includes(r.kind)&&(includePages||r.kind!=='page')))
   if(offset+100>=page.total)break
 }
 return rows
}

export function KnowledgeEditor({entry,initialAsset,docs,onClose,onSaved,mode='knowledge'}:{
 entry?:Row;initialAsset?:Row|null;docs:Row[];mode?:'knowledge'|'page';onClose:()=>void;onSaved:(r:Row)=>void
}){
 const [domain,setDomain]=useState(entry?.domain_id||''),[key,setKey]=useState(entry?.concept_key||'')
 const [title,setTitle]=useState(entry?.title||''),[description,setDescription]=useState(entry?.description||'')
 const [aliases,setAliases]=useState<string>((entry?.aliases||[]).join(', '))
 const [body,setBody]=useState(entry?.body||''),[sourceAssets,setSourceAssets]=useState<string[]>(entry?.source_asset_ids||[]),[relatedPages,setRelatedPages]=useState<string[]>(entry?.related_page_ids||[])
 const [assets,setAssets]=useState<string[]>(entry?.asset_ids||(initialAsset&&!['knowledge','page','snippet'].includes(initialAsset.kind)?[initialAsset.id]:[]))
 const [links,setLinks]=useState<Row[]>(entry?.evidence_links||[])
 const [all,setAll]=useState<Row[]>([]),[doc,setDoc]=useState(''),[elements,setElements]=useState<Row[]>([])
 const [loading,setLoading]=useState(true),[loadingEvidence,setLoadingEvidence]=useState(false),[error,setError]=useState(''),[busy,setBusy]=useState(false)
 useEffect(()=>{let active=true;loadAssets(mode==='page').then(a=>{if(active)setAll(a)}).catch(e=>{if(active)setError(e.message)}).finally(()=>{if(active)setLoading(false)});return()=>{active=false}},[])
 useEffect(()=>{
   let active=true;setElements([])
   if(!doc){setLoadingEvidence(false);return}
   setLoadingEvidence(true)
   api('/documents/'+encodeURIComponent(doc)+'/evidence').then(rows=>{if(active)setElements(rows)}).catch(e=>{if(active)setError(e.message)}).finally(()=>{if(active)setLoadingEvidence(false)})
   return()=>{active=false}
 },[doc])
 async function save(){
   setBusy(true);setError('')
   const data={title,description,...(mode==='page'?{domain_id:domain,concept_key:key,body,source_asset_ids:sourceAssets,related_page_ids:relatedPages}:{}),aliases:aliases.split(',').map(s=>s.trim()).filter(Boolean),asset_ids:assets,evidence_ids:links.map(e=>e.id)}
   try{
     const path=mode==='page'?'/ontology/pages':'/ontology/knowledge'
     const result=entry?await api(path+'/'+entry.id,{...data,revision:entry.revision},'PUT'):await api(path,data)
     onSaved(result)
   }catch(e:any){setError(e.message)}finally{setBusy(false)}
 }
 return <form className="knowledge-editor" onSubmit={e=>{e.preventDefault();void save()}}>
   <div className="toolbar"><h2>{mode==='page'?(entry?'Edit Page draft':'Create Page draft'):(entry?'Edit knowledge':'Add knowledge')}</h2><button type="button" className="iconbtn" aria-label="Close editor" onClick={onClose} disabled={busy}><X size={18}/></button></div>
   <p className="muted">Add a business definition or context the agent can inspect. Link a source to make it verifiable.</p>
   {mode==='page'&&<><label>Domain<Select aria-label="Page domain" value={domain} options={all.filter(a=>a.kind==='domain').map(a=>({value:a.id,label:a.title}))} placeholder="Choose a domain" onChange={e=>setDomain(e.target.value)}/></label><label>Concept key<input required pattern="[a-z0-9][a-z0-9_-]{0,119}" placeholder="e.g. recognized-revenue" value={key} onChange={e=>setKey(e.target.value)}/></label></>}
   <label>Title<input required maxLength={200} placeholder="e.g. Returns policy" value={title} onChange={e=>setTitle(e.target.value)}/></label>
   <label>{mode==='page'?'Short description':'Context'}<textarea required rows={mode==='page'?2:5} maxLength={3000} placeholder="Write the definition, rule or clarification…" value={description} onChange={e=>setDescription(e.target.value)}/></label>
   {mode==='page'&&<label>Page body (Markdown)<textarea rows={9} maxLength={12000} placeholder="Definition, business use, examples and caveats…" value={body} onChange={e=>setBody(e.target.value)}/></label>}
   <label>Aliases <small>Optional, separated by commas</small><input value={aliases} onChange={e=>setAliases(e.target.value)} placeholder="e.g. returns, refunds"/></label>
   <div className="knowledge-field"><h3>Related assets</h3>
   {loading?<Spinner/>:<Select aria-label="Link an asset" value="" searchable placeholder="Choose an asset" disabled={assets.length>=10} options={all.filter(a=>a.kind!=='page'&&!assets.includes(a.id)).map(a=>({value:a.id,label:a.title,description:a.kind}))} onChange={e=>setAssets(v=>[...v,e.target.value])}/>}
   {assets.map(id=><div className="knowledge-link" key={id}><span>{all.find(a=>a.id===id)?.title||id}</span><button type="button" className="iconbtn" aria-label={'Remove '+id} disabled={busy} onClick={()=>setAssets(v=>v.filter(a=>a!==id))}><X size={15}/></button></div>)}
   </div>
   {mode==='page'&&<><div className="knowledge-field"><h3>Source assets</h3><small>These assets are version-bound origins, distinct from related assets.</small>
     <Select aria-label="Source asset" value="" searchable placeholder="Link an origin" disabled={sourceAssets.length>=10} options={all.filter(a=>['dataset','metric','concept','document'].includes(a.kind)&&!sourceAssets.includes(a.id)).map(a=>({value:a.id,label:a.title,description:a.kind}))} onChange={e=>setSourceAssets(v=>[...v,e.target.value])}/>
     {sourceAssets.map(id=><div className="knowledge-link" key={id}><span>{all.find(a=>a.id===id)?.title||id}</span><button type="button" className="iconbtn" onClick={()=>setSourceAssets(v=>v.filter(a=>a!==id))} aria-label={'Remove source '+id}><X size={15}/></button></div>)}
   </div><div className="knowledge-field"><h3>Related Pages</h3>
     <Select aria-label="Related Page" value="" searchable placeholder="Link a published Page" disabled={relatedPages.length>=10} options={all.filter(a=>a.kind==='page'&&a.id!=='page:'+entry?.id&&!relatedPages.includes(a.id)).map(a=>({value:a.id,label:a.title}))} onChange={e=>setRelatedPages(v=>[...v,e.target.value])}/>
     {relatedPages.map(id=><div className="knowledge-link" key={id}><span>{all.find(a=>a.id===id)?.title||id}</span><button type="button" className="iconbtn" onClick={()=>setRelatedPages(v=>v.filter(a=>a!==id))} aria-label={'Remove Page '+id}><X size={15}/></button></div>)}
   </div></>}
   <div className="knowledge-field"><h3>Source evidence <small>Optional</small></h3>
     <Select aria-label="Source document" value={doc} searchable placeholder="Choose a document" disabled={links.length>=5} options={docs.filter(d=>d.status==='ready').map(d=>({value:d.id,label:d.filename}))} onChange={e=>setDoc(e.target.value)}/>
     {doc&&<Select aria-label="Source evidence" value="" searchable placeholder={loadingEvidence?'Loading evidence…':'Choose an evidence region'} disabled={loadingEvidence||links.length>=5} options={elements.filter(e=>!links.some(l=>l.id===e.id)).map(e=>({value:e.id,label:'Page '+e.page_num+' · '+e.element_type.replaceAll('_',' '),description:(e.raw_text||e.table_markdown||e.summary||'Original page').slice(0,100)}))} onChange={e=>{const item=elements.find(r=>r.id===e.target.value);if(item)setLinks(v=>[...v,item])}}/>}
     {links.map(e=><div className="knowledge-link" key={e.id}><FileText size={15}/><span>{e.filename} · p. {e.page_num} · {e.element_type.replaceAll('_',' ')}</span><button type="button" className="iconbtn" aria-label={'Remove evidence '+e.id} onClick={()=>setLinks(v=>v.filter(l=>l.id!==e.id))} disabled={busy}><X size={15}/></button></div>)}
     <small>{mode==='page'?'Add content or a reference. Source assets are checked against their current versions.':'At least one asset or evidence region is required. Notes linked to structured assets belong to the current snapshot.'}</small>
   </div>
   <ErrorMessage message={error}/>
   <div className="actions"><button type="submit" className="primary" disabled={busy||loading||!title.trim()||!description.trim()||(!assets.length&&!links.length&&(mode!=='page'||(!body.trim()&&!sourceAssets.length)))||(mode==='page'&&(!domain||!key))}><Plus size={15}/>{busy?'Saving…':entry?'Save changes':mode==='page'?'Create draft':'Add knowledge'}</button><button type="button" disabled={busy} onClick={onClose}>Cancel</button></div>
 </form>
}

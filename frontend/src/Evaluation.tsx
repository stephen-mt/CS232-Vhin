import {useEffect,useRef,useState} from 'react'
import {Upload,ChartNoAxesCombined} from 'lucide-react'
import {Select} from './Select'
import {validateReport} from './evaluationReport'
import {ErrorMessage,Heading,fmt,type Row,Empty,Tabs,Badge,Spinner} from './ui'

const archives:Record<string,()=>Promise<{default:any}>>={
 'MMLongBench-Doc · PDF text layer (2026-12-29)':()=>import('../../evaluation/multimedia_pdf_text_summary.json'),
 'TAT-QA · recorded v3 BM25':()=>import('../../evaluation/tatqa_v3_lexical_summary.json'),
 'MMLongBench-Doc · historical baseline':()=>import('../../evaluation/multimedia_baseline.json'),
 'TAT-QA · lexical (historical)':()=>import('../../evaluation/tatqa_lexical_result.json'),
 'TAT-QA · dense (historical)':()=>import('../../evaluation/tatqa_dense_result.json'),
 'TAT-QA · answer pilot (historical)':()=>import('../../evaluation/tatqa_agent_pilot.json')
}
const measures:Record<string,string>={recall_at_5:'Recall@5',page_recall_at_5:'Page recall@5',mrr_at_5:'MRR@5',page_mrr_at_5:'Page MRR@5',ndcg_at_5:'nDCG@5',hit_at_1:'Hit@1',page_hit_at_1:'Page hit@1',all_pages_at_5:'All pages@5',count:'Questions',p50_ms:'P50 (ms)',p95_ms:'P95 (ms)'}
const label=(s:string)=>s.replaceAll('_',' ')
function values(v:unknown):string {
 if(v===null||v===undefined)return '—'
 if(typeof v==='number')return fmt(v)
 if(typeof v==='boolean')return v?'Yes':'No'
 if(Array.isArray(v))return v.join(', ')
 if(typeof v==='object')return JSON.stringify(v)
 return String(v)
}
function DetailsTable({data}:{data:Row}){
 const rows=Object.entries(data).filter(([k,v])=>k!=='records'&&v!==undefined)
 return <div className="table-wrap"><table><tbody>{rows.map(([k,v])=><tr key={k}><td>{label(k)}</td><td className="break">{values(v)}</td></tr>)}</tbody></table></div>
}
export function Evaluation(){
 const [name,setName]=useState(Object.keys(archives)[0]),[imported,setImported]=useState<Row|null>(null),[archive,setArchive]=useState<Row|null>(null),[error,setError]=useState(''),[loading,setLoading]=useState(false),[tab,setTab]=useState('quality')
 const input=useRef<HTMLInputElement>(null)
 useEffect(()=>{let active=true;setArchive(null);setLoading(!!name);setError('');setTab('quality');if(name)archives[name]().then(v=>{if(active)setArchive(v.default)}).catch(e=>{if(active)setError(e.message)}).finally(()=>{if(active)setLoading(false)});return()=>{active=false}},[name])
 const current=name?archive:imported
 const historical=name.includes('historical')
 const answers=!!current&&(current.attempted!=null||current.experiment==='answer_accuracy')
 const native=current?.native_visual?.summary
 const summary:Row={...(current?.summary||{}),...Object.fromEntries(Object.entries(native||{}).map(([key,value])=>['Native / '+key,value]))}
 const entries=Object.entries(summary).filter(([,v])=>v&&typeof v==='object'&&!Array.isArray(v))
 const cols=Object.keys(measures).filter(f=>entries.some(([,v]:any)=>typeof v[f]==='number'))
 const answerFields=['attempted','strict_answer_match_rate','mean_citation_recall','all_evidence_cited_rate','answer_metric','status_counts']
 const rawStatuses={...(current?.status&&typeof current.status==='object'?current.status:{}),...(current?.native_visual?.status?{'Native visual':{status:current.native_visual.status,reason:current.native_visual.reason}}:{})}
 async function load(f?:File){if(!f)return;setError('');try{if(f.size>50*1024*1024)throw Error('Benchmark report exceeds 50 MiB. Use the summary export.');const parsed=validateReport(JSON.parse(await f.text()));setImported(parsed);setName('');setTab('quality')}catch(e:any){setError(e.message)}finally{if(input.current)input.current.value=''}}
 return <>
   <Heading title="Evaluation" description="Review recorded experiments and import new benchmark runs." action={<><input ref={input} hidden type="file" accept=".json,application/json" onChange={e=>load(e.target.files?.[0])}/><button className="primary" onClick={()=>input.current?.click()}><Upload size={16}/> Import report</button></>}/>
   <ErrorMessage message={error}/>
   <section className="panel controls"><label style={{maxWidth:520}}>Benchmark report<Select aria-label="Benchmark report" searchable value={name} options={[...Object.keys(archives).map(n=>({value:n,label:n})),...(imported?[{value:'',label:'Imported · '+imported.benchmark}]:[])]} onChange={e=>setName(e.target.value)}/></label></section>
   {loading?<section className="panel"><Spinner label="Loading report…"/></section>:!current?<section className="panel"><Empty icon={<ChartNoAxesCombined size={24}/>} title="Select a benchmark report">Import the JSON from a completed evaluation run.</Empty></section>:<section className="panel controls">
     <div className="actions wrap"><h2 style={{marginRight:'auto'}}>{name||current.benchmark}</h2><span className="badge">{historical?'Historical pipeline':name?'Recorded run':'Imported report'}</span></div>
     <p className="muted">{historical?'Archived measurements from an earlier pipeline.':name?'Recorded measurements; not a new run of the installed version.':'Results from the selected file; no benchmark was run by importing it.'}</p>
     <Tabs tabs={[{id:'quality',label:'Quality'},{id:'cost',label:'Processing & cost'},{id:'run',label:'Run details'}]} label="Benchmark views" value={tab} onChange={setTab}/>
     {tab==='quality'?<>
       {answers&&<section className="asset-detail"><h3>End-to-end answer evaluation</h3><DetailsTable data={Object.fromEntries(answerFields.filter(k=>current[k]!=null).map(k=>[k,current[k]]))}/></section>}
       {entries.length&&cols.length?<><h3>Retrieval quality</h3><div className="table-wrap"><table><thead><tr><th>Method</th>{cols.map(c=><th key={c}>{measures[c]}</th>)}</tr></thead><tbody>{entries.map(([k,v]:any)=><tr key={k}><td>{k}</td>{cols.map(c=><td key={c}>{fmt(v[c])}</td>)}</tr>)}</tbody></table></div></>:!answers&&<Empty title="No retrieval measurements">Review the run details to see the method status.</Empty>}
       {!!Object.keys(rawStatuses).length&&<><h3>Method status</h3><div className="table-wrap"><table><thead><tr><th>Method</th><th>Status</th><th>Details</th></tr></thead><tbody>{Object.entries(rawStatuses).map(([k,v]:any)=><tr key={k}><td>{k}</td><td><Badge value={typeof v==='string'?v:v?.status||'Unknown'}/></td><td>{v?.reason||''}</td></tr>)}</tbody></table></div></>}
     </>:tab==='cost'?<>{['extraction','indexing','native_visual'].filter(k=>current[k]!=null).map(k=><section key={k} className="asset-detail"><h3>{label(k)}</h3><DetailsTable data={current[k]}/></section>)}{!['extraction','indexing','native_visual'].some(k=>current[k]!=null)&&<Empty title="No recorded cost metrics"/>}</>:<>
       <DetailsTable data={Object.fromEntries(['benchmark','question_count','run_date','embedding_model','vision_model','report_provenance','source_commit','source_git_blob','retrieval_only','vision_ocr_tested','live_agent_tested','dense_tested'].filter(k=>current[k]!=null).map(k=>[k,current[k]]))}/>
       {current.limitations&&<section><h3>Limitations</h3><ul>{(Array.isArray(current.limitations)?current.limitations:[current.limitations]).map((v:any,i:number)=><li key={i}>{values(v)}</li>)}</ul></section>}
       {current.manifest&&<details><summary>Benchmark manifest</summary><pre className="json">{JSON.stringify(current.manifest,null,2)}</pre></details>}
     </>}
   </section>}
 </>
}

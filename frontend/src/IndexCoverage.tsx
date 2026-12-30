import {useEffect,useState} from 'react'
import {api} from './api'
import {type Row,ErrorMessage} from './ui'

export function IndexCoverage({config,docs,revision,enabled=true}:{config:Row;docs:Row[];revision?:unknown;enabled?:boolean}){
 const [report,setReport]=useState<Row|null>(null),[error,setError]=useState('')
 const key=JSON.stringify(config),versions=docs.map(d=>[d.id,d.active,d.status,d.evidence_count].join(':')).join('|')
 useEffect(()=>{
   let current=true;setReport(null);setError('')
   if(enabled)api<Row>('/index/coverage',JSON.parse(key)).then(r=>{if(current)setReport(r)}).catch(e=>{if(current)setError(e.message)})
   return()=>{current=false}
 },[key,versions,revision,enabled])
 if(!enabled)return null
 if(error)return <ErrorMessage message={error}/>
 if(!report)return <small className="muted">Checking index coverage…</small>
 const unknown=report.missing===null
 return <div className="version-actions"><strong>{report.eligible===0?'No eligible evidence for this method':unknown?'Checkpoint identity not yet available':report.indexed+' / '+report.eligible+' evidence items indexed'}</strong>
 {!unknown&&report.missing>0&&<small>{report.missing} missing. {config.ranker==='bm25'?'Lexical index is updated during document processing.':'Update missing index before querying.'}</small>}
 {unknown&&<small>Build the index to resolve the actual model checkpoint.</small>}
 {!!report.documents.length&&<details><summary>Coverage by document</summary>{report.documents.map((d:Row)=><div className="coverage-row" key={d.document_id}><span>{d.filename}</span><span>{unknown?'Unknown':d.indexed+' / '+d.eligible}</span></div>)}</details>}
 </div>
}

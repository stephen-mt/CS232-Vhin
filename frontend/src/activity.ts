// Build the timeline only from emitted execution receipts. Old conversations
// without call IDs remain readable; no inferred steps or simulated reasoning.
export type ActivityEvent = {type:string; [key:string]:any}
export type ActivityStep = {
 id:string; name:string; args:Record<string,any>; state:'running'|'done'|'failed'|'interrupted';
 elapsed?:number; outcome?:Record<string,any>; sql?:ActivityEvent; result?:ActivityEvent
}
export const toolNames:Record<string,string>={
 list_volume_files:'List inbox files',inspect_volume_source:'Inspect source',inspect_volume_page:'Inspect source pixels',
 queue_document_processing:'Queue extraction',document_processing_status:'Check processing',export_document_markdown:'Export Markdown',
 ontology_search:'Find semantic assets',ontology_get_asset:'Inspect asset',ontology_read_evidence:'Read linked source',
 search_documents:'Search documents',inspect_document_evidence:'Read evidence',inspect_visual_evidence:'Inspect image',
 execute_sql:'Run SQL query',execute_metric:'Run metric',inspect_result:'Read query result',read_extracted_field_evidence:'Read extracted field source',finish_analysis:'Check answer references'
}
export function buildActivity(events:ActivityEvent[],running:boolean,complete=false) {
 const steps:ActivityStep[]=[]
 let current:ActivityStep|undefined, awaitingModel=false, modelMs=0, modelCalls=0
 for(const e of events){
   if(e.type==='model_request'){awaitingModel=true;modelCalls++}
   else if(e.type==='model_response'){awaitingModel=false;modelMs+=Number(e.elapsed_ms)||0}
   else if(e.type==='tool'){
     awaitingModel=false
     current={id:e.call_id||'legacy-'+steps.length,name:e.name,args:e.arguments||{},state:'running'}
     steps.push(current)
   }else if(e.type==='tool_result'){
     const step=e.call_id?steps.find(t=>t.id===e.call_id):[...steps].reverse().find(t=>t.name===e.name&&t.state==='running')
     if(step){step.state=e.ok?'done':'failed';step.outcome=e.outcome;step.elapsed=e.elapsed_ms}
     if(current===step)current=undefined
   }else if(e.type==='sql'&&current){current.sql=e}
   else if(e.type==='result'&&current){current.result=e}
 }
 if(!running)for(const step of steps)if(step.state==='running')step.state=complete&&step.name==='finish_analysis'&&step.id.startsWith('legacy-')?'done':'interrupted'
 return {steps,awaitingModel:running&&awaitingModel,modelMs,modelCalls,failed:steps.filter(s=>s.state==='failed').length}
}
export function stepLabel(s:ActivityStep){
 const a=s.args,o=s.outcome||{}
 if(s.name==='ontology_search'||s.name==='search_documents')return a.query||'List assets'
 if(s.name==='ontology_get_asset')return o.title||a.asset_id
 if(s.name==='inspect_volume_source'||s.name==='inspect_volume_page'||s.name==='queue_document_processing')return a.name
 if(s.name==='execute_metric')return s.result?.metric||s.sql?.metric||a.metric_id
 if(s.name==='inspect_document_evidence'||s.name==='inspect_visual_evidence'||s.name==='ontology_read_evidence')return o.filename?(o.filename+(o.page_num?' · page '+o.page_num:'')):a.evidence_id
 if(s.name==='document_processing_status'||s.name==='export_document_markdown')return o.filename||a.document_id
 return ''
}

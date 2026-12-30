import {test} from 'node:test'
import assert from 'node:assert/strict'
import {activitySummary,buildActivity,stepLabel} from '../src/activity.ts'
import {stream} from '../src/api.ts'
test('a running query appears before the model finalizes; saved result and error stay attached to the correct call',()=>{
 const trace=[{type:'model_request',step:1},{type:'model_response',step:1,elapsed_ms:500},
  {type:'tool',call_id:'1:1',name:'execute_metric',arguments:{metric_id:'orders'}},
  {type:'sql',sql:'SELECT COUNT(*) FROM sales',sql_params:[]}]
 let view=buildActivity(trace,true)
 assert.equal(view.steps[0].state,'running')
 assert.equal(view.steps[0].sql.sql,'SELECT COUNT(*) FROM sales')
 trace.push({type:'result',result_id:'r1',row_count:1,sql:'SELECT COUNT(*) FROM sales'},
  {type:'tool_result',call_id:'1:1',name:'execute_metric',ok:true,elapsed_ms:140},
  {type:'tool',call_id:'1:2',name:'execute_sql',arguments:{sql:'SELECT broken'}},
  {type:'tool_result',call_id:'1:2',name:'execute_sql',ok:false,outcome:{error:'invalid field'}},
  {type:'model_request',step:2})
 view=buildActivity(trace,true)
 assert.equal(view.steps[0].result.result_id,'r1')
 assert.equal(view.steps[1].state,'failed')
 assert.equal(view.failed,1)
 assert.equal(view.awaitingModel,true)
 assert.equal(stepLabel(view.steps[0]),'orders')
})
test('legacy traces and interrupted tools remain honest',()=>{
 const events=[{type:'tool',name:'search_documents',arguments:{query:'returns'}},
 {type:'tool_result',name:'search_documents',ok:true},{type:'tool',name:'finish_analysis'}]
 assert.equal(buildActivity(events,false,true).steps[1].state,'done')
 assert.equal(buildActivity(events,false,false).steps[1].state,'interrupted')
 assert.equal(buildActivity(events,true).steps[1].state,'running')
})
test('activity summaries use observed titles and pages across live and saved traces',()=>{
 const events=[
   {type:'tool',name:'ontology_get_asset',call_id:'1',arguments:{asset_id:'dataset:internal_orders'}},
   {type:'tool_result',name:'ontology_get_asset',call_id:'1',ok:true,outcome:{title:'Sales orders'}},
   {type:'tool',name:'search_documents',call_id:'2',arguments:{query:'internal search terms'}},
   {type:'tool_result',name:'search_documents',call_id:'2',ok:true,outcome:{items:[{id:'e1',filename:'Shipping guide.pdf',page_num:4}]}},
   {type:'tool',name:'inspect_document_evidence',call_id:'3',arguments:{evidence_id:'e1',offset:0}},
 ]
 const live=buildActivity(events,true).steps
 assert.equal(live[2].state,'running')
 assert.deepEqual(live.map(activitySummary),['Sales orders','Shipping guide.pdf · page 4','Shipping guide.pdf · page 4'])
 events.push(
   {type:'tool_result',name:'inspect_document_evidence',call_id:'3',ok:true},
   {type:'tool',name:'inspect_document_evidence',call_id:'4',arguments:{evidence_id:'e2'}},
   {type:'tool_result',name:'inspect_document_evidence',call_id:'4',ok:true,outcome:{filename:'Warehouse guide.pdf',page_num:2}},
   {type:'tool',name:'execute_sql',call_id:'5',arguments:{sql:'SELECT bad_column'}},
   {type:'tool_result',name:'execute_sql',call_id:'5',ok:false,outcome:{error:'bad_column was not found'}},
 )
 const saved=buildActivity(events,false,true).steps
 assert.deepEqual(saved.map(activitySummary),['Sales orders','Shipping guide.pdf · page 4','Shipping guide.pdf · page 4','Warehouse guide.pdf · page 2',''])
 assert.equal(saved[4].state,'failed')
 assert.equal(saved[4].outcome.error,'bad_column was not found')
})
test('SSE parser preserves real event order across arbitrary UTF-8/CRLF chunks',async()=>{
 const previous=globalThis.fetch
 const src='event: tool\r\ndata: {"name":"search_documents","query":"doanh thu tiếng Việt"}\r\n\r\n: heartbeat\r\n\r\nevent: final\ndata: {"answer":"Kết quả"}\n\n'
 const bytes=new TextEncoder().encode(src)
 globalThis.fetch=async()=>new Response(new ReadableStream({start(c){for(let i=0;i<bytes.length;i+=7)c.enqueue(bytes.slice(i,i+7));c.close()}}),{status:200})
 try{
   const events=[]
   await stream('/messages','test',(kind,data)=>events.push([kind,data]))
   assert.deepEqual(events,[['tool',{name:'search_documents',query:'doanh thu tiếng Việt'}],['final',{answer:'Kết quả'}]])
 }finally{globalThis.fetch=previous}
})

test('ontology SQL provenance tool is shown using the actual tool event',()=>{
 const events=[{type:'tool',call_id:'sqlsrc',name:'ontology_read_sql_source',arguments:{asset_id:'snippet:s'}},{type:'tool_result',call_id:'sqlsrc',name:'ontology_read_sql_source',ok:true,outcome:{}}]
 const report=buildActivity(events,false,true)
 assert.equal(report.steps[0].name,'ontology_read_sql_source')
 assert.equal(report.steps[0].state,'done')
})

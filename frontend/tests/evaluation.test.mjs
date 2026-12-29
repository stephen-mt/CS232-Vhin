import {test} from 'node:test'
import assert from 'node:assert/strict'
import {validateReport} from '../src/evaluationReport.ts'
const base={schema_version:2,benchmark:'MMLongBench-Doc'}
test('benchmark import rejects invalid metrics without fabricating missing scores',()=>{
 assert.throws(()=>validateReport({...base,summary:{A:{page_recall_at_5:1.2}}}),/Invalid benchmark rate/)
 assert.throws(()=>validateReport({...base,summary:{A:{count:-1}}}),/Invalid benchmark measurement/)
 assert.throws(()=>validateReport({...base,summary:{A:[]}}),/Invalid method/)
 assert.deepEqual(validateReport({...base,summary:{A:{page_recall_at_5:null}},status:{A:{status:'unavailable'}}}).summary.A,{page_recall_at_5:null})
})

test('current archived v2 reports can be imported unchanged',async()=>{
 const {readFile}=await import('node:fs/promises')
 for(const name of ['multimedia_pdf_text_summary.json','tatqa_v3_lexical_summary.json']){
  const value=JSON.parse(await readFile(new URL('../../evaluation/'+name,import.meta.url),'utf8'))
  assert.equal(validateReport(value),value)
 }
})

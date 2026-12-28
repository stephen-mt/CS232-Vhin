import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {parseManifest, parseRetrieval, parseAgent, comparable, finalMode} from '../src/benchmark.ts'
const input=(name)=>JSON.parse(readFileSync(new URL('../../evaluation/'+name,import.meta.url),'utf8'))
const manifest=parseManifest(input('tatqa_manifest.json'))
const denseRaw=input('tatqa_dense_result.json')
const lexicalRaw=input('tatqa_lexical_result.json')
const agentRaw=input('tatqa_agent_pilot.json')
test('bundled independent runs use actual frozen artifact data',()=>{
 const dense=parseRetrieval(denseRaw,manifest),lexical=parseRetrieval(lexicalRaw,manifest)
 assert.equal(dense.question_count,481)
 assert.equal(dense.items,488)
 assert.equal(dense.summary[finalMode].recall_at_5,.8326)
 assert.equal(lexical.summary[finalMode].recall_at_5,.7931)
 assert.equal(dense.full,400)
 assert.equal(dense.zero,80)
 assert.equal(dense.partial,1)
 assert.equal(dense.failures.length,81)
 assert.ok(comparable(dense,lexical))
 assert.equal(dense.summary.multimodal_hybrid.recall_at_5,dense.summary[finalMode].recall_at_5)
})
test('reject altered subset, false failures or fallback disguised as dense',()=>{
 const wrong=structuredClone(denseRaw);wrong.source_git_blob='0'.repeat(40)
 assert.throws(()=>parseRetrieval(wrong,manifest),/frozen TAT-QA/)
 const wrongCounts=structuredClone(denseRaw);wrongCounts.failed_queries.pop()
 assert.throws(()=>parseRetrieval(wrongCounts,manifest),/disagree/)
 const wrongMode=structuredClone(denseRaw);wrongMode.summary.hybrid_text.effective_modes=['lexical_text']
 assert.throws(()=>parseRetrieval(wrongMode,manifest),/fallback/)
 const wrongSummary=structuredClone(denseRaw);wrongSummary.summary[finalMode].recall_at_5=2
 assert.throws(()=>parseRetrieval(wrongSummary,manifest),/Invalid recall/)
})
test('full runner schema with nested manifest and real ranks normalizes to the same results',()=>{
 const x=structuredClone(denseRaw)
 // Construct final-mode rows from retained evidence records and complete examples.
 // This tests parsing mechanics, not a rerun or an additional benchmark.
 x.manifest=manifest;delete x.source_git_blob;delete x.question_count
 x.records=x.failed_queries.map(r=>({...r,mode:finalMode,question:'Fixture question'}))
 while(x.records.length<manifest.question_count){
  const id='test-complete-'+x.records.length
  x.records.push({question_id:id,answer_from:'text',question:'Fixture question',mode:finalMode,expected:[id],ranked_ids:[id],missing:[]})
 }
 delete x.failed_queries
 const report=parseRetrieval(x,manifest)
 assert.equal(report.full,400);assert.equal(report.zero,80);assert.equal(report.partial,1)
 assert.equal(report.failures[0].question,'Fixture question')
 x.manifest={...manifest,table_uids:[...manifest.table_uids].reverse()}
 assert.throws(()=>parseRetrieval(x,manifest),/different TAT-QA subset/)
})
test('live pilot retains all error attempts and separates content review from strict diagnostic',()=>{
 const p=parseAgent(agentRaw,manifest)
 assert.equal(p.attempted,20)
 assert.equal(p.answered,8)
 assert.equal(p.errors,12)
 assert.equal(p.provider_http_429_count,12)
 assert.equal(p.post_run_content_matches,6)
 assert.equal(p.post_run_content_and_citation_matches,5)
 assert.equal(p.strict_answer_match_rate,0)
 assert.equal(p.embedding_configured,false)
 const wrong=structuredClone(agentRaw);wrong.records.pop()
 assert.throws(()=>parseAgent(wrong,manifest),/metadata/)
})
test('fresh agent runner reports do not invent review or provider error metadata',()=>{
 const x=structuredClone(agentRaw)
 x.manifest=manifest
 delete x.source_git_blob;delete x.model;delete x.run_date;delete x.provider_http_429_count
 delete x.post_run_content_matches;delete x.post_run_content_and_citation_matches;delete x.review_method
 const p=parseAgent(x,manifest)
 assert.equal(p.answered,8)
 assert.equal(p.provider_http_429_count,undefined)
 assert.equal(p.post_run_content_matches,undefined)
 assert.equal(p.model,undefined)
})

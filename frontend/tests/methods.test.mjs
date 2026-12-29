import {test} from 'node:test'
import assert from 'node:assert/strict'
import {selection, methods, processing} from '../src/methods.ts'
test('native method has an explicit MaxSim-only contract',()=>{
  assert.deepEqual(selection('native','rrf',true,'document-a'),{
    strategy:'native',ranker:'maxsim',page_aware:false,document_ids:['document-a']
  })
})
test('text strategies preserve independent ranking and page selection',()=>{
  assert.deepEqual(selection('vision','rrf',true,''),{
    strategy:'vision',ranker:'rrf',page_aware:true,document_ids:null
  })
  assert.equal(selection('text','bm25',false,'doc').ranker,'bm25')
})
test('processing choices are not automatic routing methods',()=>{
  assert.deepEqual(processing.map(x=>x.value),['pdf_text','layout','ocr','vision','raster'])
  assert.deepEqual(methods.map(x=>x.value),['text','structure','vision','native'])
})
test('switching from native to text never submits MaxSim for text',()=>{
  assert.equal(selection('structure','maxsim',true,'').ranker,'bm25')
})

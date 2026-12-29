import { test } from 'node:test'
import assert from 'node:assert/strict'
import { selection, methods, processingOptions, addDocumentVersion } from '../src/methods.ts'
test('native method has an explicit MaxSim-only contract', () => {
  assert.deepEqual(selection('native', 'rrf', true, 'document-a'), {
    strategy: 'native',
    ranker: 'maxsim',
    page_aware: false,
    document_ids: ['document-a'],
  })
})
test('text strategies preserve independent ranking and page selection', () => {
  assert.deepEqual(selection('vision', 'rrf', true, ''), {
    strategy: 'vision',
    ranker: 'rrf',
    page_aware: true,
    document_ids: null,
  })
  assert.equal(selection('text', 'bm25', false, 'doc').ranker, 'bm25')
})
test('processing choices are not automatic routing methods', () => {
  const methodsFromApi = [
    {
      value: 'pdf_text',
      label: 'PDF text layer',
      description: 'Embedded text',
      compute: 'local',
      available: true,
      unavailable_reason: null,
    },
    {
      value: 'layout',
      label: 'Docling layout',
      description: 'Layout',
      compute: 'local',
      available: true,
      unavailable_reason: null,
    },
    {
      value: 'vision',
      label: 'Vision',
      description: 'Visual description',
      compute: 'gemini',
      available: false,
      unavailable_reason: 'Configure Gemini vision',
    },
  ]
  const pngOptions = processingOptions(methodsFromApi, 'image.png')
  assert.deepEqual(
    pngOptions.map((x) => [x.value, x.disabled]),
    [
      ['pdf_text', true],
      ['layout', false],
      ['vision', true],
    ],
  )
  assert.equal(processingOptions(methodsFromApi, 'REPORT.PDF')[0].disabled, false)
  assert.equal(pngOptions[2].description, 'Configure Gemini vision')
  assert.deepEqual(
    methods.map((x) => x.value),
    ['text', 'structure', 'vision', 'native'],
  )
})
test('switching from native to text never submits MaxSim for text', () => {
  assert.equal(selection('structure', 'maxsim', true, '').ranker, 'bm25')
})

test('document selection preserves independent sources and replaces duplicate versions', () => {
 const docs=[{id:'a',sha256:'same'},{id:'a-ocr',sha256:'same'},{id:'b',sha256:'other'}]
 assert.deepEqual(addDocumentVersion(['a','b'],'a-ocr',docs),['b','a-ocr'])
 assert.deepEqual(addDocumentVersion(['b'],'unknown',docs),['b'])
 assert.deepEqual(selection('structure','bm25',false,['b','a-ocr']).document_ids,['b','a-ocr'])
})

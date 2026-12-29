export type ProcessingMethod = {
  value: string
  label: string
  description: string
  compute: string
  available: boolean
  unavailable_reason: string | null
}

export function processingOptions(methods: ProcessingMethod[], filename?: string) {
  return methods.map((method) => {
    const pdfOnly =
      method.value === 'pdf_text' && !!filename && !filename.toLowerCase().endsWith('.pdf')
    return {
      value: method.value,
      label: method.label,
      disabled: !method.available || pdfOnly,
      description: pdfOnly ? 'PDF only' : method.unavailable_reason || method.description,
    }
  })
}

export const methods = [
  {
    value: 'text',
    label: 'Text only',
    description: 'Extracted text without table structure or visual descriptions.',
  },
  {
    value: 'structure',
    label: 'Structure aware',
    description: 'Text and structured table Markdown.',
  },
  {
    value: 'vision',
    label: 'Vision enriched',
    description: 'Text, table structure and visual descriptions.',
  },
  {
    value: 'native',
    label: 'Native visual',
    description: 'Page pixels ranked by multi-vector MaxSim.',
  },
]
export const rankers = [
  { value: 'bm25', label: 'BM25' },
  { value: 'dense', label: 'Dense cosine' },
  { value: 'rrf', label: 'Hybrid (RRF)' },
]
export function selection(strategy: string, ranker: string, page: boolean, doc: string | string[]) {
  return {
    strategy,
    ranker: strategy === 'native' ? 'maxsim' : ranker === 'maxsim' ? 'bm25' : ranker,
    page_aware: strategy === 'native' ? false : page,
    document_ids: Array.isArray(doc) ? (doc.length ? doc : null) : doc ? [doc] : null,
  }
}

// Explicit source scope: choosing a new processing version replaces the old one.
export function addDocumentVersion(ids: string[], id: string, docs: {id:string;sha256:string}[]) {
  const chosen=docs.find(d=>d.id===id)
  if(!chosen)return ids
  return [...ids.filter(i=>i!==id&&docs.find(d=>d.id===i)?.sha256!==chosen.sha256),id]
}

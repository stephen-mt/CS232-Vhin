export const processing=[
 {value:'layout',label:'Layout and OCR',description:'Extract text, reading order, tables and image regions.'},
 {value:'vision',label:'Layout + visual descriptions',description:'Also interpret figures with the configured Gemini model.'},
 {value:'raster',label:'Raster only',description:'Render source pages for native visual retrieval; no OCR.'}
]
export const methods=[
 {value:'text',label:'Text only',description:'Extracted text without table structure or visual descriptions.'},
 {value:'structure',label:'Structure aware',description:'Text and structured table Markdown.'},
 {value:'vision',label:'Vision enriched',description:'Text, table structure and visual descriptions.'},
 {value:'native',label:'Native visual',description:'Page pixels ranked by multi-vector MaxSim.'}
]
export const rankers=[{value:'bm25',label:'BM25'},{value:'dense',label:'Dense cosine'},{value:'rrf',label:'Hybrid (RRF)'}]
export function selection(strategy:string,ranker:string,page:boolean,doc:string){return {strategy,ranker:strategy==='native'?'maxsim':ranker,page_aware:strategy==='native'?false:page,document_ids:doc?[doc]:null}}

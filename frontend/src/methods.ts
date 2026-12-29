export const processing=[
 {value:'pdf_text',label:'PDF text layer',description:'PyMuPDF embedded text and page coordinates; no OCR or table reconstruction.'},
 {value:'layout',label:'Docling layout',description:'Layout, reading order, configured OCR, Markdown/HTML tables and figure crops.'},
 {value:'ocr',label:'Docling full-page OCR',description:'RapidOCR on whole pages, then layout, table structure and crops. For scans and photos.'},
 {value:'vision',label:'Docling + vision',description:'Layout and tables plus Gemini descriptions of visual regions; uses the configured provider.'},
 {value:'raster',label:'Original page pixels',description:'Rasterize pages without OCR for optional native visual indexing.'}
]
export const methods=[
 {value:'text',label:'Text only',description:'Extracted text without table structure or visual descriptions.'},
 {value:'structure',label:'Structure aware',description:'Text and structured table Markdown.'},
 {value:'vision',label:'Vision enriched',description:'Text, table structure and visual descriptions.'},
 {value:'native',label:'Native visual',description:'Page pixels ranked by multi-vector MaxSim.'}
]
export const rankers=[{value:'bm25',label:'BM25'},{value:'dense',label:'Dense cosine'},{value:'rrf',label:'Hybrid (RRF)'}]
export function selection(strategy:string,ranker:string,page:boolean,doc:string|string[]){return {strategy,ranker:strategy==='native'?'maxsim':ranker==='maxsim'?'bm25':ranker,page_aware:strategy==='native'?false:page,document_ids:Array.isArray(doc)?(doc.length?doc:null):doc?[doc]:null}}

"""CPU-only offline Docling PDF extraction with native page provenance."""
from __future__ import annotations
import json,sys
from pathlib import Path

def main():
    pdf,artifacts,output=map(Path,sys.argv[1:4])
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions,AcceleratorOptions,AcceleratorDevice
    from docling.document_converter import DocumentConverter,PdfFormatOption
    from docling_core.types.doc import TableItem,TextItem
    opts=PdfPipelineOptions(do_ocr=False,do_table_structure=True,artifacts_path=artifacts,
        accelerator_options=AcceleratorOptions(num_threads=4,device=AcceleratorDevice.CPU),
        enable_remote_services=False)
    converter=DocumentConverter(format_options={InputFormat.PDF:PdfFormatOption(pipeline_options=opts)})
    result=converter.convert(pdf,max_num_pages=30,max_file_size=20*1024*1024,raises_on_error=False)
    doc=result.document
    by_page={}
    for item,_ in doc.iterate_items():
        if not isinstance(item,(TextItem,TableItem)):continue
        if not item.prov:continue
        text=item.export_to_markdown(doc=doc) if isinstance(item,TableItem) else item.text
        if not text or not text.strip():continue
        if len(text)>20000:raise ValueError("Extracted block exceeds 20,000 characters")
        for p in sorted({prov.page_no for prov in item.prov}):
            by_page.setdefault(p,[]).append({"kind":"table" if isinstance(item,TableItem) else "text","text":text})
    pages=[{"page":int(n),"blocks":blocks} for n,blocks in sorted(by_page.items())]
    if not pages: raise ValueError("No text with page provenance. Scanned-only files require OCR and are unsupported.")
    data={"status":str(result.status.value),"page_count":len(doc.pages),"pages":pages}
    serialized=json.dumps(data,ensure_ascii=False)
    if len(serialized.encode())>2*1024*1024:raise ValueError("Extracted document exceeds 2 MiB")
    output.write_text(serialized,encoding="utf-8")
if __name__=="__main__":
    main()

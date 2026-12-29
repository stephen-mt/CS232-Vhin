"""Explicit processing choices, independent of retrieval representations."""
from .documents import PROCESSING
from .provider import model_config

METHODS = {
    "pdf_text": ("PDF text layer", "PyMuPDF text blocks and page coordinates; no OCR, table reconstruction or visual labels. Best for searchable digital PDF.", "local"),
    "layout": ("Docling layout", "Docling layout and reading order, configured OCR, structured tables (Markdown/HTML), figure crops and original pages.", "local"),
    "ocr": ("Docling full-page OCR", "RapidOCR on entire pages, followed by Docling layout, table structure and figure crops. For scans, photos or broken text layers.", "local"),
    "vision": ("Docling + vision", "Docling layout, OCR and table extraction plus Gemini descriptions of extracted visual regions. Sends those crops to the configured provider.", "gemini"),
    "raster": ("Original page pixels", "PyMuPDF/Pillow page rasterization only; no text extraction. Use native visual indexing and MaxSim separately.", "local"),
}
assert set(METHODS) == set(PROCESSING)


def methods(mime=None):
    vision = model_config()["vision"]
    return [
        {"value":key, "label":label, "description":description, "compute":compute,
         "available":(key!="vision" or vision) and (key!="pdf_text" or mime in (None,"application/pdf")),
         "unavailable_reason":("Configure Gemini vision" if key=="vision" and not vision else
             "PDF only" if key=="pdf_text" and mime not in (None,"application/pdf") else None)}
        for key,(label,description,compute) in METHODS.items()
    ]


def validate_method(strategy,mime):
    if strategy not in METHODS:
        raise ValueError("Unknown processing method")
    method=next(m for m in methods(mime) if m["value"]==strategy)
    if not method["available"]:
        raise ValueError(method["unavailable_reason"])

"""Explicit processing choices, independent of retrieval representations."""

from .documents import PROCESSING
from .provider import model_config

METHODS = {
    "pdf_text": (
        "PDF text layer",
        "PyMuPDF embedded text and page coordinates; no OCR or table reconstruction.",
        "local",
    ),
    "layout": (
        "Docling layout",
        "Layout, reading order, configured OCR, Markdown/HTML tables and crops.",
        "local",
    ),
    "ocr": (
        "Docling full-page OCR",
        "RapidOCR on whole pages, then layout, tables and crops. For scans and photos.",
        "local",
    ),
    "vision": (
        "Docling + vision",
        "Layout and tables plus Gemini descriptions and chart data. Sends crops to the provider.",
        "gemini",
    ),
    "raster": (
        "Original page pixels",
        "PyMuPDF/Pillow rasterization without OCR. Use native visual indexing separately.",
        "local",
    ),
}
assert set(METHODS) == set(PROCESSING)


def methods(mime=None):
    vision = model_config()["vision"]
    result = []
    for key, (label, description, compute) in METHODS.items():
        reason = None
        if key == "vision" and not vision:
            reason = "Configure Gemini vision"
        elif key == "pdf_text" and mime not in (None, "application/pdf"):
            reason = "PDF only"
        result.append({
            "value": key,
            "label": label,
            "description": description,
            "compute": compute,
            "available": reason is None,
            "unavailable_reason": reason,
        })
    return result


def validate_method(strategy, mime):
    if strategy not in METHODS:
        raise ValueError("Unknown processing method")
    method = next(m for m in methods(mime) if m["value"] == strategy)
    if not method["available"]:
        raise ValueError(method["unavailable_reason"])

"""Generate the single, self-contained architecture diagram."""
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent
ET.register_namespace("", "http://www.w3.org/2000/svg")
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")

INK = "#183840"
MUTED = "#566B70"
LINE = "#A8BBBF"
PANEL = "#EDF3F3"
WHITE = "#FFFFFF"
parts = [
    '<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="400" viewBox="0 0 1120 400" role="img" aria-labelledby="title description">',
    '<title id="title">Vhin architecture</title>',
    '<desc id="description">PDF and image sources enter document processing. SQLite evidence feeds retrieval, classification and typed extraction. Reviewed records publish to DuckDB alongside the base dataset. A workspace exposes documents, search, ontology, Data Agent, and evaluation.</desc>',
    '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L10 5L0 10Z" fill="#57747A"/></marker></defs>',
    '<rect width="1120" height="400" rx="8" fill="#fff"/>',
    '<g font-family="Arial, Helvetica, sans-serif">',
]


def rect(x, y, w, h, fill=WHITE, stroke=LINE, radius=5):
    parts.append(
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" '
        f'fill="{fill}" stroke="{stroke}"/>'
    )


def text(x, y, content, size=15, weight=400, color=INK, anchor="start"):
    parts.append(
        f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
        f'fill="{color}" text-anchor="{anchor}">{escape(content)}</text>'
    )


def icon(name, x, y, size=24):
    path = ROOT.parent / "frontend/public/vhin.svg" if name == "vhin" else ROOT / "icons" / f"{name}.svg"
    element = ET.parse(path).getroot()
    element.attrib.update(x=str(x), y=str(y), width=str(size), height=str(size))
    parts.append(ET.tostring(element, encoding="unicode"))


def connector(path):
    parts.append(
        f'<path d="{path}" fill="none" stroke="#57747A" stroke-width="1.7" '
        'stroke-linejoin="round" marker-end="url(#arrow)"/>'
    )


def capability(x, y, w, h, title, lines, icons=()):
    rect(x, y, w, h)
    text(x + 14, y + 27, title, 16, 700)
    for i, line in enumerate(lines):
        text(x + 14, y + 49 + 19 * i, line, 13, color=MUTED)
    for i, name in enumerate(icons):
        icon(name, x + 14 + 33 * i, y + h - 38, 24)


# Stage headers; the platform boundary avoids drawing infrastructure as a serial pipeline.
for x, w, title in [
    (16, 130, "Sources"),
    (174, 218, "Ingest & transform"),
    (408, 424, "Represent & query"),
    (848, 256, "Explore"),
]:
    rect(x, 12, w, 28, "#F1F4F4", "#F1F4F4", 3)
    text(x + w / 2, 31, title, 13, 700, anchor="middle")

rect(160, 48, 944, 336, PANEL, "#79959A", 7)
rect(160, 48, 944, 42, INK, INK, 6)
icon("vhin", 176, 56, 26)
text(212, 75, "Vhin", 20, 700, WHITE)
icon("docker", 1006, 60, 20)
text(1033, 75, "Compose", 13, color=WHITE)

# Left-to-right document path.
rect(16, 116, 130, 108, WHITE, LINE)
parts.append('<g fill="none" stroke="#57747A" stroke-width="1.8" stroke-linejoin="round"><path d="M44 131h19l8 8v25H44zM63 131v9h8M49 147h17M49 153h17"/><rect x="86" y="133" width="32" height="29" rx="3"/><circle cx="95" cy="142" r="3"/><path d="m88 159 10-10 6 6 5-5 8 9"/></g>')
text(81, 186, "PDF · Images", 14, 700, anchor="middle")
text(81, 206, "Volume inbox", 13, color=MUTED, anchor="middle")

capability(174, 116, 218, 108, "Document processing", ["Text · OCR · Vision"], ("docling", "googlegemini"))
capability(408, 116, 200, 108, "Evidence store", ["Active version · Evidence"], ("sqlite",))
capability(632, 116, 200, 108, "Retrieval", ["BM25 · Dense · RRF", "Native visual · MaxSim"])

# A separate explicit path from evidence into queryable tables.
capability(408, 250, 200, 108, "Document intelligence", ["Classify · Extract · Review"], ("googlegemini",))
capability(632, 250, 200, 108, "SQL warehouse", ["Base + extracted tables"], ("duckdb",))

# The workspace consumes both retrieval and SQL. Ontology is a context catalog,
# not a ranking stage.
rect(856, 116, 232, 242, WHITE)
icon("react", 872, 133, 24)
icon("fastapi", 905, 133, 24)
text(940, 151, "Workspace", 16, 700)
for title, y in [
    ("Documents", 191),
    ("Search", 222),
    ("Ontology · context", 253),
    ("Data Agent", 284),
    ("Evaluation", 315),
]:
    text(872, y, title, 15, 600)

connector("M146 170H174")
connector("M392 170H408")
connector("M608 170H632")
connector("M832 214H856")
connector("M508 224V250")
connector("M608 304H632")
connector("M832 278H856")
text(174, 378, "Persistent volumes · Source provenance", 13, color=MUTED)
parts.append("</g></svg>")

(ROOT / "architecture.svg").write_text("\n".join(parts) + "\n", encoding="utf-8")

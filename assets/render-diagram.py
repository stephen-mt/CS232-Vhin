"""Render a self-contained architecture SVG using the project's existing tool icons."""
from pathlib import Path
from xml.sax.saxutils import escape
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent
NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
parts = ['''<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="566" viewBox="0 0 1120 566" role="img" aria-labelledby="title desc">
<title id="title">Vhin architecture</title><desc id="desc">Documents flow through Docling and PyMuPDF to SQLite evidence and independent retrieval methods. The React workspace calls FastAPI and a Gemini Data Agent; ontology and DuckDB supply semantic context and SQL results. Explicit schema extraction publishes typed records and field evidence into DuckDB.</desc>
<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10Z" fill="#81939D"/></marker></defs>
<rect width="1120" height="566" rx="15" fill="#F8FAFB"/>
<rect x="20" y="82" width="1080" height="174" rx="11" fill="#EDF3F5" stroke="#DBE5E9"/>
<rect x="20" y="278" width="1080" height="178" rx="11" fill="#F4F1EB" stroke="#E5E0D7"/>
<rect x="20" y="474" width="1080" height="74" rx="11" fill="#EDF3F5" stroke="#DBE5E9"/>
<g font-family="Arial, Helvetica, sans-serif">''']


def text(x, y, content, size=13, weight=400, color="#203743", anchor="start"):
    parts.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color}" text-anchor="{anchor}">{escape(content)}</text>')


def icon(path, x, y, size=29):
    element = ET.parse(path).getroot()
    for k, v in {"x":x,"y":y,"width":size,"height":size}.items():
        element.set(k, str(v))
    parts.append(ET.tostring(element, encoding="unicode"))


def card(x, y, w, h, title, subtitle, badge=None, extra=None, subtitle_icon=None):
    parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="#FFFFFF" stroke="#D6E0E5"/>')
    if badge:
        icon(ROOT/"icons"/(badge+".svg"), x+13, y+13)
        tx=x+51
    else:
        tx=x+15
    text(tx,y+26,title,16,700)
    if subtitle_icon:
        icon(ROOT/"icons"/(subtitle_icon+".svg"),x+15,y+42,14)
    text(x+(35 if subtitle_icon else 15),y+54,subtitle,12,400,"#637781")
    if extra:
        text(x+15,y+73,extra,12,400,"#637781")


def arrow(d, label=None, x=0, y=0, dash=False):
    attr=' stroke-dasharray="5 4"' if dash else ""
    parts.append(f'<path d="{d}" fill="none" stroke="#81939D" stroke-width="1.6" marker-end="url(#arrow)"{attr}/>')
    if label:
        parts.append(f'<rect x="{x-5}" y="{y-12}" width="{len(label)*6.1+10}" height="17" rx="3" fill="#F8FAFB"/>')
        text(x,y,label,11,400,"#637781")


icon(ROOT.parent/"frontend/public/vhin.svg",32,22,39)
text(82,48,"Vhin",28,700)
text(161,48,"Multimodal evidence workspace",17,400,"#5B707D")
icon(ROOT/"icons/docker.svg",1001,27,29)
text(1038,47,"Compose",13,500,"#637781")
text(36,106,"DOCUMENT PROCESSING & RETRIEVAL",11,700,"#536E7A")
text(36,302,"SEMANTIC CONTEXT & APPLICATION",11,700,"#806B54")

card(36,123,145,98,"Volume inbox","PDF · Images",extra="Stage · Inspect")
card(216,123,236,98,"Extraction","Text · Layout · OCR", "docling","Vision · Raster")
card(487,123,222,98,"Evidence","SQLite · Evidence","sqlite",extra="Markdown · Images")
card(744,123,340,98,"Retrieval","BM25 · Dense · RRF",extra="Native visual · MaxSim")
arrow("M181 172 H216")
arrow("M452 172 H487")
arrow("M709 172 H744")

card(36,319,235,100,"Workspace","Search · Evidence inspector","react","Charts · Evaluation")
icon(ROOT/"icons/apacheecharts.svg",225,332,25)
card(306,319,219,100,"Data Agent / API","Gemini tool calling","fastapi","Read-only execution","googlegemini")
card(560,319,219,100,"Ontology","Domains · Metrics · Knowledge",extra="Linked semantic context")
card(814,319,270,100,"Warehouse","DuckDB snapshot","duckdb","SQL · Metric results")
arrow("M271 367 H306")
arrow("M525 367 H560")
arrow("M779 367 H814","schema",781,358)
arrow("M415 319 V269 H914 V221","search",834,263)
arrow("M598 221 V244 H665 V319","source refs",674,244,True)
arrow("M415 419 V439 H949 V419","SQL",665,444)
text(36,495,"DOCUMENT TO DATASET",11,700,"#536E7A")
icon(ROOT/"icons/googlegemini.svg",36,506,24)
text(71,523,"Evidence + schema",14,700)
arrow("M221 518 H278")
text(296,523,"Source & type checks",14,700)
arrow("M451 518 H508")
text(526,523,"Typed records + field citations",14,700)
arrow("M750 518 H797")
icon(ROOT/"icons/duckdb.svg",815,503,28)
text(854,523,"Published DuckDB tables",14,700)
arrow("M949 474 V456")
parts.append("</g></svg>")
(ROOT/"deployment.svg").write_text("\n".join(parts)+"\n", encoding="utf-8")

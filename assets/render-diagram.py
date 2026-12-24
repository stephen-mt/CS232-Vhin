"""Render Graphviz labels with embedded vector marks (requires dot and Python)."""
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zlib

root = Path(__file__).resolve().parent.parent
svg_ns = "http://www.w3.org/2000/svg"
xlink_ns = "http://www.w3.org/1999/xlink"
ET.register_namespace("", svg_ns)
ET.register_namespace("xlink", xlink_ns)

# Graphviz versions differ in SVG input support. Use a square transparent
# placeholder for layout only, then insert actual vector marks into the output.
def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

size = 24
png = (
    b"\x89PNG\r\n\x1a\n"
    + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
    + chunk(b"IDAT", zlib.compress(bytes(size * (size * 4 + 1))))
    + chunk(b"IEND", b"")
)
def render(name):
    dot = (root / "assets" / f"{name}.dot").read_text()
    with tempfile.TemporaryDirectory() as temp:
        paths = {}
        for icon in re.findall(r'SRC="(assets/icons/[^"]+\.svg)"', dot):
            placeholder = Path(temp) / (Path(icon).stem + ".png")
            placeholder.write_bytes(png)
            paths[str(placeholder)] = root / icon
            dot = dot.replace(icon, str(placeholder))
        diagram = ET.fromstring(subprocess.check_output(["dot", "-Tsvg"], input=dot.encode(), cwd=root))
        tag = f"{{{svg_ns}}}image"
        for parent in diagram.iter():
            for image in list(parent):
                if image.tag != tag:
                    continue
                href = image.get(f"{{{xlink_ns}}}href") or image.get("href")
                if href not in paths:
                    continue
                mark = ET.parse(paths[href]).getroot()
                for attr in ("x", "y", "width", "height"):
                    if image.get(attr):
                        mark.set(attr, image.get(attr))
                mark.set("preserveAspectRatio", "xMidYMid meet")
                at = list(parent).index(image)
                parent.remove(image)
                parent.insert(at, mark)
    ET.ElementTree(diagram).write(
        root / "assets" / f"{name}.svg", encoding="utf-8", xml_declaration=True
    )


if __name__ == "__main__":
    for name in ("deployment", "context-flow"):
        render(name)

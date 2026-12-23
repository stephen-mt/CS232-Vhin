"""Check repository Markdown file links using only the Python standard library."""

from pathlib import Path
import re
import sys
from urllib.parse import unquote


ROOT = Path(__file__).resolve().parents[1]
files = [ROOT / "README.md", ROOT / "AGENTS.md", *sorted((ROOT / "docs").rglob("*.md"))]
failures = []
checked = 0
for source in files:
    for target in re.findall(r"\]\(([^)]+)\)", source.read_text()):
        if "://" in target or target.startswith(("#", "mailto:")):
            continue
        path = unquote(target.split("#", 1)[0])
        checked += 1
        if not (source.parent / path).exists():
            failures.append(f"{source.relative_to(ROOT)}: missing {target}")
if failures:
    print("\n".join(failures), file=sys.stderr)
    sys.exit(1)
print(f"PASS: {checked} local file links in {len(files)} Markdown files")
print("External URLs and section anchors are not checked.")

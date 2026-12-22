"""Writes docs.js from the support agent's help pages. Usage: python build-demo-data.py ../../grounded-support-agent"""
import json, re, sys
from pathlib import Path

root = Path(sys.argv[1]) / "data"
chunks = []
for path in sorted((root / "docs").glob("*.md")):
    for block in re.split(r"(?m)^## ", path.read_text(encoding="utf-8"))[1:]:
        heading, _, body = block.partition("\n")
        chunks.append({"heading": heading.strip(), "text": body.strip()})
orders = json.loads((root / "orders.json").read_text())
Path(__file__).with_name("docs.js").write_text(
    f"export const CHUNKS={json.dumps(chunks)};\nexport const ORDERS={json.dumps(orders)};\n")

"""Made-up corpus folders for tests. No real document is ever used."""

import json
from pathlib import Path

from tests.pdfmaker import text, write_pdf


def entry(doc_id: str, **changes) -> dict:
    return {
        "doc_id": doc_id,
        "filename": f"{doc_id}.pdf",
        "document_type": "Service Manual",
        "title": f"Made-up {doc_id}",
        "product_id": "x100",
        "access_level": "public",
        "revision": "Rev. A",
    } | changes


def make_corpus(folder: Path, *entries: dict) -> Path:
    for item in entries:
        write_pdf(folder / item["filename"], [[text(f"1.1 {item['doc_id']}", 100, 13, True),
                                               text("Switch it off.", 130)]])
    (folder / "knowledge_base_metadata.json").write_text(
        json.dumps({"documents": list(entries)}), encoding="utf-8"
    )
    return folder

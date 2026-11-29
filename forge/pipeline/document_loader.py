"""
Document Ingestion: Reads PDF, TXT, MD, and CSV files into normalized Document Chunks.
"""

from __future__ import annotations
import os
import csv
from typing import List, Dict, Any
from pydantic import BaseModel


class LoadedDocument(BaseModel):
    filename: str
    filepath: str
    doc_type: str
    content: str
    metadata: Dict[str, Any] = {}


class DocumentLoader:
    """Loads documents from a target folder, handling TXT, MD, CSV, and PDF."""

    @classmethod
    def load_folder(cls, folder_path: str) -> List[LoadedDocument]:
        if not os.path.exists(folder_path):
            raise FileNotFoundError(f"Document directory '{folder_path}' does not exist.")

        loaded: List[LoadedDocument] = []
        for root, _, files in os.walk(folder_path):
            for file in sorted(files):
                full_path = os.path.join(root, file)
                ext = os.path.splitext(file)[1].lower()

                if ext in [".txt", ".md"]:
                    with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                        text = f.read()
                    loaded.append(LoadedDocument(
                        filename=file,
                        filepath=full_path,
                        doc_type="text",
                        content=text,
                        metadata={"size_chars": len(text)}
                    ))

                elif ext == ".csv":
                    rows = []
                    headers = []
                    with open(full_path, "r", encoding="utf-8-sig", errors="ignore") as f:
                        reader = csv.reader(f)
                        for i, r in enumerate(reader):
                            if i == 0:
                                headers = r
                            rows.append(", ".join(r))
                    content = "\n".join(rows)
                    loaded.append(LoadedDocument(
                        filename=file,
                        filepath=full_path,
                        doc_type="csv",
                        content=content,
                        metadata={"num_rows": len(rows), "columns": headers}
                    ))

                elif ext == ".pdf":
                    try:
                        import PyPDF2
                        text_pages = []
                        with open(full_path, "rb") as f:
                            reader = PyPDF2.PdfReader(f)
                            for page_idx, page in enumerate(reader.pages):
                                page_text = page.extract_text() or ""
                                text_pages.append(f"--- Page {page_idx + 1} ---\n{page_text}")
                        content = "\n".join(text_pages)
                        loaded.append(LoadedDocument(
                            filename=file,
                            filepath=full_path,
                            doc_type="pdf",
                            content=content,
                            metadata={"num_pages": len(text_pages)}
                        ))
                    except Exception as e:
                        # Fallback if pdf cannot be read
                        loaded.append(LoadedDocument(
                            filename=file,
                            filepath=full_path,
                            doc_type="pdf",
                            content=f"[Error reading PDF: {e}]",
                            metadata={"error": str(e)}
                        ))

        return loaded

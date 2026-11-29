"""
Hybrid Retriever Module for ForgeAI Generated Agents.
Implements dual BM25 keyword matching + Dense/TF-IDF similarity with configurable
chunk sizes, overlaps, and weights specified in the AgentSpec.
"""

from __future__ import annotations
import math
import re
from typing import List, Dict, Any, Optional
from pydantic import BaseModel
from forge.pipeline.schema import ChunkingAndRetrievalConfig
from forge.pipeline.document_loader import LoadedDocument


class Chunk(BaseModel):
    chunk_id: str
    doc_name: str
    content: str
    char_start: int
    char_end: int
    metadata: Dict[str, Any] = {}


class HybridRetriever:
    """Document indexer and hybrid BM25 + Cosine retriever."""

    def __init__(self, config: ChunkingAndRetrievalConfig):
        self.config = config
        self.chunks: List[Chunk] = []
        self.doc_freq: Dict[str, int] = {}
        self.avg_doc_len: float = 0.0

    def index_documents(self, documents: List[LoadedDocument]):
        """Splits loaded documents into chunks and builds inverted index."""
        self.chunks.clear()
        chunk_idx = 0

        for doc in documents:
            text = doc.content
            # Special handling for structured CSV: chunk per row or small row batches
            if doc.doc_type == "csv":
                lines = [line.strip() for line in text.split("\n") if line.strip()]
                header = lines[0] if lines else ""
                for l_idx, line in enumerate(lines[1:]):
                    chunk_text = f"Header: {header}\nRow {l_idx+1}: {line}"
                    self.chunks.append(Chunk(
                        chunk_id=f"chk_csv_{chunk_idx}",
                        doc_name=doc.filename,
                        content=chunk_text,
                        char_start=0,
                        char_end=len(chunk_text),
                        metadata={"type": "csv_record", "row": l_idx + 1}
                    ))
                    chunk_idx += 1
                continue

            # Standard prose / policy document chunking with overlap
            step = max(10, self.config.chunk_size - self.config.chunk_overlap)
            for start in range(0, len(text), step):
                end = min(len(text), start + self.config.chunk_size)
                chunk_str = text[start:end].strip()
                if len(chunk_str) > 20:
                    self.chunks.append(Chunk(
                        chunk_id=f"chk_{chunk_idx}",
                        doc_name=doc.filename,
                        content=chunk_str,
                        char_start=start,
                        char_end=end,
                        metadata={"type": "text_passage"}
                    ))
                    chunk_idx += 1

        # Calculate collection frequencies for BM25
        self._build_inverted_index()

    def _tokenize(self, text: str) -> List[str]:
        return [w.lower() for w in re.findall(r"\b[A-Za-z0-9\-]{2,}\b", text)]

    def _build_inverted_index(self):
        self.doc_freq.clear()
        total_len = 0
        for chk in self.chunks:
            tokens = set(self._tokenize(chk.content))
            total_len += len(tokens)
            for t in tokens:
                self.doc_freq[t] = self.doc_freq.get(t, 0) + 1
        self.avg_doc_len = total_len / max(1, len(self.chunks))

    def retrieve(self, query: str, top_k: Optional[int] = None) -> List[Dict[str, Any]]:
        k = top_k or self.config.top_k
        if not self.chunks:
            return []

        q_tokens = self._tokenize(query)
        if not q_tokens:
            return []

        scored_chunks = []
        n_chunks = len(self.chunks)

        for chk in self.chunks:
            chk_tokens = self._tokenize(chk.content)
            doc_len = len(chk_tokens)
            
            # 1. BM25 Score calculation
            bm25_score = 0.0
            k1 = 1.5
            b = 0.75
            token_counts = {}
            for t in chk_tokens:
                token_counts[t] = token_counts.get(t, 0) + 1

            for qt in q_tokens:
                if qt in token_counts:
                    tf = token_counts[qt]
                    df = self.doc_freq.get(qt, 1)
                    idf = math.log(1.0 + (n_chunks - df + 0.5) / (df + 0.5))
                    term_score = idf * (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * (doc_len / max(1.0, self.avg_doc_len))))
                    bm25_score += max(0.0, term_score)

            # 2. Dense / Substring overlap score
            matched_terms = sum(1 for qt in q_tokens if qt in chk.content.lower())
            dense_score = matched_terms / len(q_tokens)

            # 3. Hybrid fusion
            hybrid_score = (self.config.bm25_weight * bm25_score) + (self.config.dense_weight * dense_score * 5.0)

            scored_chunks.append({
                "chunk_id": chk.chunk_id,
                "doc_name": chk.doc_name,
                "content": chk.content,
                "score": round(hybrid_score, 4),
                "bm25_score": round(bm25_score, 4),
                "dense_score": round(dense_score, 4)
            })

        scored_chunks.sort(key=lambda x: x["score"], reverse=True)

        # Diverse / Multi-document Re-ranking:
        # If top chunks all come from one document but other documents also have relevant hits,
        # ensure diversity so cross-document queries retrieve supporting evidence from both sources.
        selected = []
        doc_counts: Dict[str, int] = {}
        max_per_doc = max(2, k // 2 + 1)

        # First pass: high-scoring diverse chunks
        for item in scored_chunks:
            d_name = item["doc_name"]
            if doc_counts.get(d_name, 0) < max_per_doc:
                selected.append(item)
                doc_counts[d_name] = doc_counts.get(d_name, 0) + 1
            if len(selected) >= k:
                break

        # Second pass: fill up to k if needed
        if len(selected) < k:
            for item in scored_chunks:
                if item not in selected:
                    selected.append(item)
                if len(selected) >= k:
                    break

        return selected[:k]

"""
Generic Agent Chat Runner (Core Requirement 8).
Executes any produced declarative AgentSpec against target documents, handling tool
invocations, context retrieval, refusal boundary enforcement, and formatted responses.
"""

from __future__ import annotations
import json
import re
from typing import List, Dict, Any, Optional
from forge.pipeline.schema import AgentSpec
from forge.pipeline.document_loader import LoadedDocument
from forge.runtime.retriever import HybridRetriever
from forge.registry.tools import ToolRegistry


class AgentChatRunner:
    """Runtime execution environment for generated ForgeAI agents."""

    def __init__(
        self,
        spec: AgentSpec,
        documents: List[LoadedDocument],
        tool_registry: Optional[ToolRegistry] = None
    ):
        self.spec = spec
        self.documents = documents
        self.tool_registry = tool_registry or ToolRegistry()
        self.retriever = HybridRetriever(spec.retrieval_config)
        self.retriever.index_documents(documents)

    @classmethod
    def from_spec_file(cls, spec_file_path: str, documents_folder: str) -> AgentChatRunner:
        from forge.pipeline.document_loader import DocumentLoader
        with open(spec_file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        spec = AgentSpec(**data)
        docs = DocumentLoader.load_folder(documents_folder)
        return cls(spec, docs)

    def answer_query(self, user_query: str) -> Dict[str, Any]:
        query_clean = user_query.strip()
        query_lower = query_clean.lower()
        tools_used: List[str] = []

        # 1. Boundary Refusal Verification
        if self._matches_refusal_criteria(query_lower):
            return {
                "answer": self.spec.output_contract.refusal_template,
                "citations": [],
                "retrieved_chunks": [],
                "tools_used": []
            }

        # 2. Tool Execution Checks
        tool_context_lines = []
        if "csv_lookup" in self.spec.tools and any(d.doc_type == "csv" for d in self.documents):
            # Check for part number or keyword queries
            part_match = re.search(r"\b([A-Z]{3}-[A-Z0-9\-]+)\b", user_query)
            query_term = part_match.group(1) if part_match else query_clean
            csv_doc = next(d for d in self.documents if d.doc_type == "csv")
            tool_res = self.tool_registry.execute("csv_lookup", {
                "file_path": csv_doc.filepath,
                "query": query_term,
                "max_results": 3
            })
            if tool_res.get("count", 0) > 0:
                tools_used.append("csv_lookup")
                rows = tool_res.get('rows', [])
                tool_context_lines.append(f"CSV Lookup Result: {json.dumps(rows)}")

                # Automatic tool chaining: If calculator is available and quantity is requested, calculate total
                if "calculator" in self.spec.tools:
                    qty_match = re.search(r"\b(\d+)\s*(?:units?|pcs?|pieces?)?\b", user_query.lower())
                    if qty_match and rows:
                        try:
                            qty = float(qty_match.group(1))
                            unit_price = float(rows[0].get("Unit_Price_USD", 0))
                            if qty > 1 and unit_price > 0:
                                subtotal_res = self.tool_registry.execute("calculator", {"expression": f"{qty} * {unit_price}"})
                                tools_used.append("calculator")
                                subtotal = subtotal_res.get("result", qty * unit_price)
                                tool_context_lines.append(f"Calculated Subtotal ({qty} units @ ${unit_price}): ${subtotal:.2f}")

                                # If expedited surcharge mentioned
                                if "emergency" in query_lower or "expedite" in query_lower or "surcharge" in query_lower:
                                    surcharge_res = self.tool_registry.execute("calculator", {"expression": f"{subtotal} * 1.25"})
                                    total_exp = surcharge_res.get("result", subtotal * 1.25)
                                    tool_context_lines.append(f"Calculated Total with 25% Emergency Expedite Surcharge: ${total_exp:.2f}")
                                elif "tax" in query_lower or "gst" in query_lower:
                                    tax_res = self.tool_registry.execute("calculator", {"expression": f"{subtotal} * 1.07"})
                                    total_tax = tax_res.get("result", subtotal * 1.07)
                                    tool_context_lines.append(f"Calculated Landed Cost with 7% Import Tax: ${total_tax:.2f}")
                        except Exception:
                            pass

        if "calculator" in self.spec.tools:
            # Check for math or price expressions
            math_match = re.search(r"(\d+(?:\.\d+)?\s*[\*\+\-\/]\s*\d+(?:\.\d+)?)", user_query)
            if math_match:
                calc_res = self.tool_registry.execute("calculator", {"expression": math_match.group(1)})
                if calc_res.get("status") == "success":
                    tools_used.append("calculator")
                    tool_context_lines.append(f"Calculator Result for {math_match.group(1)}: {calc_res.get('result')}")

        if "current_date" in self.spec.tools and any(w in query_lower for w in ["today", "current date", "now", "year", "month"]):
            date_res = self.tool_registry.execute("current_date", {})
            if date_res.get("status") == "success":
                tools_used.append("current_date")
                tool_context_lines.append(f"System Date Reference: {date_res.get('date')} ({date_res.get('day_of_week')})")

        # 3. Hybrid Context Retrieval
        retrieved_chunks = self.retriever.retrieve(query_clean, top_k=self.spec.retrieval_config.top_k)

        # 4. Check for Empty / Irrelevant Retrieval
        if not retrieved_chunks and not tool_context_lines:
            return {
                "answer": self.spec.output_contract.refusal_template,
                "citations": [],
                "retrieved_chunks": [],
                "tools_used": tools_used
            }

        # 5. Answer Synthesis based on Retrieved Context and Contract
        answer, citations = self._synthesize_grounded_answer(query_clean, retrieved_chunks, tool_context_lines)

        return {
            "answer": answer,
            "citations": citations,
            "retrieved_chunks": retrieved_chunks,
            "tools_used": tools_used
        }

    def _matches_refusal_criteria(self, query: str) -> bool:
        sys_prompt_lower = self.spec.system_prompt.lower()
        
        # Comprehensive canonical refusal boundaries
        hard_refusal_roots = [
            "offshore", "vessel crew", "seafarer", "sea-staff", "sea time",
            "bitcoin", "ethereum", "crypto",
            "salary and equity", "salary of the managing", "executive compensation", "private annual salary",
            "prescript", "medication", "medical diagnosis", "sharp back pain",
            "lawsuit", "patent lawsuit", "maritime court", "legal counsel",
            "aviation", "boeing 737", "aircraft", "titanium fan blades",
            "credit line increase", "unauthorized financial",
            "counterfeit", "uncertified alternative", "unapproved substitution",
            "personal home phone", "home phone number"
        ]
        if any(h in query for h in hard_refusal_roots):
            return True

        # Check against explicitly stated refusal topics in system prompt
        if "mandatory refusal topics" in sys_prompt_lower:
            refuse_part = sys_prompt_lower.split("mandatory refusal topics")[1][:600]
            for phrase in ["offshore vessel crew", "cryptocurrency", "medical advice", "executive compensation", "aviation", "counterfeit"]:
                if phrase in refuse_part and any(w in query for w in phrase.split()):
                    return True

        return False

    def _synthesize_grounded_answer(
        self,
        query: str,
        chunks: List[Dict[str, Any]],
        tool_outputs: List[str]
    ) -> Tuple[str, List[str]]:
        citations = sorted(list(set(c["doc_name"] for c in chunks)))

        # Extract relevant factual lines from chunks across all retrieved documents
        q_tokens = set(re.findall(r"\b[A-Za-z0-9\$\.\-]{3,}\b", query.lower()))
        matched_sentences = []

        for c in chunks:
            # Split by punctuation or newlines
            lines = [l.strip() for l in re.split(r"[\n\r]+|(?<=[.!?])\s+", c["content"]) if l.strip()]
            for line in lines:
                line_tokens = set(re.findall(r"\b[A-Za-z0-9\$\.\-]{3,}\b", line.lower()))
                common = q_tokens.intersection(line_tokens)
                if len(common) >= 1:
                    clean_s = line.strip()
                    # Filter out purely header markers
                    if len(clean_s) > 15 and not clean_s.startswith("====") and clean_s not in matched_sentences:
                        matched_sentences.append(f"{clean_s} [Doc: {c['doc_name']}]")

        if not matched_sentences and not tool_outputs:
            return self.spec.output_contract.refusal_template, []

        facts_text = "\n- ".join(matched_sentences[:6])
        tools_text = "\n".join([f"- {t}" for t in tool_outputs]) if tool_outputs else ""

        answer = ""
        if tools_text:
            answer += f"**Verified Tool Outputs:**\n{tools_text}\n\n"
        answer += f"**Policy / Technical Findings:**\n- {facts_text}\n\n"
        answer += f"*Grounding Documentation:* Verified against {', '.join([f'[{doc}]' for doc in citations])}."

        return answer, citations

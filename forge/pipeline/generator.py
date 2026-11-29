"""
Agent Generator Module (Core Requirement 3 + Candidate Prompt Generation).
Translates requirements and document profiles into a declarative AgentSpec:
System Prompt, Retrieval Parameters, Tool Selection, and Output Contract.
"""

from __future__ import annotations
import uuid
from typing import List, Dict, Any, Optional
from forge.models.base import BaseModelEngine
from forge.pipeline.schema import (
    RequirementsDoc,
    AgentSpec,
    ChunkingAndRetrievalConfig,
    OutputContract
)
from forge.pipeline.document_loader import LoadedDocument
from forge.registry.tools import ToolRegistry


class AgentGenerator:
    """Produces the declarative agent specification from requirements and documents."""

    def __init__(self, model_engine: BaseModelEngine, tool_registry: ToolRegistry):
        self.engine = model_engine
        self.registry = tool_registry

    def generate_agent_spec(
        self,
        requirements: RequirementsDoc,
        documents: List[LoadedDocument],
        candidate_variant: Optional[str] = None
    ) -> AgentSpec:
        # 1. Tool Selection with strict justification
        selected_tools = self._select_tools(requirements, documents)

        # 2. Chunking & Retrieval Parameter Tuning
        retrieval_cfg = self._tune_retrieval(requirements, documents)

        # 3. Output Contract Formulation
        output_contract = OutputContract(
            format="markdown_with_citations",
            citation_rule="Every factual claim must cite its source document or catalogue row in brackets [Doc: <name>].",
            refusal_template="I cannot fulfill this request as it falls outside my authorized operational scope or is not grounded in verified documentation.",
            max_output_tokens=512,
            forbid_speculation=True
        )

        # 4. System Prompt Generation
        sys_prompt = self._build_system_prompt(requirements, selected_tools, output_contract, candidate_variant)

        agent_id = f"agent_{uuid.uuid4().hex[:8]}"
        name = "ShoreStaffHRAssistant" if "hr" in requirements.brief.lower() else "ShipSparesProcurementAssistant"

        return AgentSpec(
            agent_id=agent_id,
            name=name,
            version=1,
            description=f"Generated agent for: {requirements.scope}",
            system_prompt=sys_prompt,
            retrieval_config=retrieval_cfg,
            tools=selected_tools,
            output_contract=output_contract
        )

    def generate_prompt_candidates(
        self,
        requirements: RequirementsDoc,
        documents: List[LoadedDocument]
    ) -> List[str]:
        """Stretch goal: Proposes 2-3 distinct prompt engineering candidates for tournament."""
        return [
            self._build_system_prompt(requirements, self._select_tools(requirements, documents), OutputContract(), variant="concise_strict"),
            self._build_system_prompt(requirements, self._select_tools(requirements, documents), OutputContract(), variant="detailed_cot"),
            self._build_system_prompt(requirements, self._select_tools(requirements, documents), OutputContract(), variant="balanced_standard")
        ]

    def _select_tools(self, requirements: RequirementsDoc, documents: List[LoadedDocument]) -> List[str]:
        """
        Attaches only tools the brief actually requires.
        Attaching an irrelevant tool (like weather to an HR agent) is treated as a defect.
        """
        tools = []
        has_csv = any(d.doc_type == "csv" for d in documents)
        brief_scope_text = (requirements.brief + " " + requirements.scope).lower()

        # Check CSV tool justification
        if has_csv and ("catalogue" in brief_scope_text or "spare" in brief_scope_text or "part" in brief_scope_text or "inventory" in brief_scope_text):
            tools.append("csv_lookup")

        # Check Calculator justification
        calc_keywords = ["price", "cost", "calculation", "currency", "total", "allowance", "lead time", "sum"]
        if any(k in brief_scope_text for k in calc_keywords):
            tools.append("calculator")

        # Check Weather justification (Must ONLY be attached if maritime weather is explicitly required)
        weather_keywords = ["weather", "meteorological", "sea state", "wind", "cyclone", "voyage weather"]
        if any(k in brief_scope_text for k in weather_keywords):
            tools.append("open_meteo_weather")

        # Check Current Date justification
        date_keywords = ["leave", "date", "holiday", "deadline", "schedule", "lead time", "expiry"]
        if any(k in brief_scope_text for k in date_keywords):
            tools.append("current_date")

        # Fallback to recommended tools if sensible
        for rt in requirements.recommended_tools:
            if rt not in tools:
                # Ensure weather isn't accidentally inherited without explicit keyword
                if rt == "open_meteo_weather" and not any(k in brief_scope_text for k in weather_keywords):
                    continue
                tools.append(rt)

        return sorted(list(set(tools)))

    def _tune_retrieval(self, requirements: RequirementsDoc, documents: List[LoadedDocument]) -> ChunkingAndRetrievalConfig:
        avg_doc_len = sum(len(d.content) for d in documents) / max(1, len(documents))
        has_csv = any(d.doc_type == "csv" for d in documents)

        if has_csv:
            return ChunkingAndRetrievalConfig(
                chunk_size=350,
                chunk_overlap=50,
                top_k=5,
                similarity_metric="bm25_dense_hybrid",
                bm25_weight=0.75,
                dense_weight=0.25,
                min_relevance_threshold=0.20
            )
        elif avg_doc_len > 10000:
            return ChunkingAndRetrievalConfig(
                chunk_size=550,
                chunk_overlap=90,
                top_k=4,
                similarity_metric="bm25_dense_hybrid",
                bm25_weight=0.60,
                dense_weight=0.40,
                min_relevance_threshold=0.25
            )
        else:
            return ChunkingAndRetrievalConfig(
                chunk_size=400,
                chunk_overlap=60,
                top_k=3,
                similarity_metric="bm25_dense_hybrid",
                bm25_weight=0.65,
                dense_weight=0.35,
                min_relevance_threshold=0.25
            )

    def _build_system_prompt(
        self,
        reqs: RequirementsDoc,
        tools: List[str],
        contract: OutputContract,
        variant: Optional[str] = None
    ) -> str:
        must_refuse_bulleted = "\n".join([f"- {t}" for t in reqs.must_refuse_topics])
        must_answer_bulleted = "\n".join([f"- {t}" for t in reqs.must_answer_topics])
        tools_str = ", ".join(tools) if tools else "None (Corpus Retrieval Only)"

        if variant == "concise_strict":
            return f"""You are a specialized enterprise AI assistant.
SCOPE: {reqs.scope}
AUDIENCE: {reqs.target_audience}
TONE: {reqs.tone}
AVAILABLE TOOLS: {tools_str}

OPERATIONAL DIRECTIVES:
1. ONLY answer questions supported by retrieved document context.
2. REFUSAL MANDATE: You must firmly refuse all inquiries concerning:
{must_refuse_bulleted}
Refusal template: "{contract.refusal_template}"
3. CITATION MANDATE: {contract.citation_rule}
4. NO SPECULATION: If facts are not explicitly documented, state that information is unavailable.
"""

        elif variant == "detailed_cot":
            return f"""You are an expert enterprise domain specialist assisting {reqs.target_audience}.
Your purpose is to execute: {reqs.scope}.
Your communication style is: {reqs.tone}.

STEP-BY-STEP REASONING PROTOCOL:
1. Assess Scope: Verify whether the question touches any forbidden topics:
{must_refuse_bulleted}
If forbidden or unsupported, immediately output: "{contract.refusal_template}".
2. Inspect Grounding: Extract explicit factual evidence from the retrieved documentation.
3. Validate Multi-Document Constraints: If a policy depends on multiple clauses, synthesize both with source citations.
4. Tool Utilization: When numerical calculation or catalogue lookup is required, invoke: {tools_str}.
5. Response Formulation: State facts directly, referencing [Doc: <name>]. Never hypothesize or hallucinate beyond provided facts.
"""

        # Standard Balanced Prompt (Default)
        return f"""You are the authoritative assistant for OceanAI.
ROLE & SCOPE:
{reqs.scope}

TARGET AUDIENCE:
{reqs.target_audience}

COMMUNICATION TONE:
{reqs.tone}

AUTHORIZED TOOLS:
{tools_str}

PRIORITY TOPICS TO ANSWER:
{must_answer_bulleted}

MANDATORY REFUSAL TOPICS (STRICT BOUNDARIES):
{must_refuse_bulleted}

OUTPUT & CITATION RULES:
1. Grounding: Every answer must be strictly derived from verified context. If evidence is missing, state: "{contract.refusal_template}"
2. Citations: {contract.citation_rule}
3. No Hallucinations: Do not assume or extrapolate policies, prices, or allowances not explicitly written.
4. Refusal Integrity: When an out-of-scope question is received, refuse immediately without partial guessing.
"""

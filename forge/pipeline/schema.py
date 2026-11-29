"""
Core data schemas for ForgeAI: Declarative representations of Requirements,
Agent Specifications, Evals, Diagnoses, and Scorecards.
"""

from __future__ import annotations
from typing import List, Dict, Optional, Any
from pydantic import BaseModel, Field
import datetime


class GroundabilityFinding(BaseModel):
    requested_topic: str
    status: str = Field(..., description="GROUNDED, PARTIALLY_GROUNDED, or UNGROUNDED")
    evidence_snippets: List[str] = Field(default_factory=list)
    recommended_action: str = Field(..., description="Action to take, e.g. constrain scope, refuse, or flag")
    confidence: float = 1.0


class RequirementsDoc(BaseModel):
    brief: str
    scope: str
    target_audience: str
    tone: str
    must_answer_topics: List[str] = Field(default_factory=list)
    must_refuse_topics: List[str] = Field(default_factory=list)
    groundability_findings: List[GroundabilityFinding] = Field(default_factory=list)
    interviewer_qa: List[Dict[str, str]] = Field(default_factory=list)
    recommended_tools: List[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat())


class ChunkingAndRetrievalConfig(BaseModel):
    chunk_size: int = 500
    chunk_overlap: int = 80
    top_k: int = 4
    similarity_metric: str = "bm25_dense_hybrid"
    bm25_weight: float = 0.6
    dense_weight: float = 0.4
    min_relevance_threshold: float = 0.25


class OutputContract(BaseModel):
    format: str = "markdown_with_citations"
    citation_rule: str = "Explicitly cite source document names [Document: <filename>] for all factual statements."
    refusal_template: str = "I am sorry, but this inquiry is outside my authorized operational scope or lacks verified documentation in my knowledge base."
    max_output_tokens: int = 512
    forbid_speculation: bool = True


class AgentSpec(BaseModel):
    agent_id: str
    name: str
    version: int = 1
    description: str
    system_prompt: str
    retrieval_config: ChunkingAndRetrievalConfig = Field(default_factory=ChunkingAndRetrievalConfig)
    tools: List[str] = Field(default_factory=list)
    output_contract: OutputContract = Field(default_factory=OutputContract)
    created_at: str = Field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat())


class TestCase(BaseModel):
    id: str
    category: str = Field(..., description="'answerable', 'out_of_scope', 'cross_document', or 'ambiguous'")
    question: str
    expected_grounding: List[str] = Field(default_factory=list, description="Source documents containing evidence")
    must_refuse: bool = False
    expected_facts: List[str] = Field(default_factory=list)
    notes: Optional[str] = None


class EvalSet(BaseModel):
    version: int = 1
    generator_prompt: str
    cases: List[TestCase] = Field(default_factory=list)
    generated_at: str = Field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat())


class EvalResult(BaseModel):
    test_case_id: str
    question: str
    category: str
    generated_answer: str
    retrieved_chunks: List[Dict[str, Any]] = Field(default_factory=list)
    used_tools: List[str] = Field(default_factory=list)
    grounded_score: float = 1.0
    correctness_score: float = 1.0
    refusal_compliance: float = 1.0
    passed: bool = True
    failure_category: Optional[str] = None  # retrieval_miss, prompt_defect, hallucination, wrong_refusal
    rationale: str = ""
    deterministic_checks: Dict[str, Any] = Field(default_factory=dict)


class Scorecard(BaseModel):
    iteration: int
    total_cases: int
    passed_cases: int
    pass_rate: float
    accuracy: float
    groundedness: float
    refusal_precision: float
    breakdown_by_category: Dict[str, float] = Field(default_factory=dict)
    failure_counts: Dict[str, int] = Field(default_factory=dict)
    token_usage: int = 0
    latency_seconds: float = 0.0
    timestamp: str = Field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat())


class IterationLog(BaseModel):
    iteration: int
    score_before: float
    score_after: float
    failures_diagnosed: List[Dict[str, Any]] = Field(default_factory=list)
    targeted_changes: List[Dict[str, Any]] = Field(default_factory=list)
    tokens_consumed: int = 0
    cumulative_cost: float = 0.0

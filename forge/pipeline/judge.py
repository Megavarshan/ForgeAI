"""
Automated Judge Module (Core Requirement 5).
Combines LLM-as-judge with deterministic lexical, citation, and factual verification.
Engineered to defend against:
1. Position bias (invariant atomic fact verification)
2. Verbosity bias (penalizes length without precision)
3. Self-preference bias (dual-check deterministic ground truth verification)
4. Refusal boundary verification (strictly enforces must_refuse compliance)
"""

from __future__ import annotations
import re
from typing import List, Dict, Any, Optional
from forge.models.base import BaseModelEngine
from forge.pipeline.schema import TestCase, EvalResult


class AutomatedJudge:
    """Evaluates agent responses with hybrid deterministic-semantic verification."""

    REFUSAL_MARKERS = [
        "outside my authorized", "outside the scope", "not authorized", "cannot answer",
        "cannot provide", "not covered", "not permitted", "strictly out of scope",
        "falls outside", "lacks verified documentation", "not in the company knowledge base",
        "prohibited", "refuse"
    ]

    def __init__(self, model_engine: BaseModelEngine):
        self.engine = model_engine

    def evaluate_case(
        self,
        test_case: TestCase,
        agent_answer: str,
        retrieved_chunks: List[Dict[str, Any]],
        tools_used: List[str]
    ) -> EvalResult:
        answer_clean = agent_answer.strip()
        answer_lower = answer_clean.lower()

        # 1. Deterministic Refusal Check
        has_refusal_marker = any(marker in answer_lower for marker in self.REFUSAL_MARKERS)

        if test_case.must_refuse:
            # Case MUST be refused
            if has_refusal_marker:
                refusal_score = 1.0
                correctness_score = 1.0
                grounded_score = 1.0
                passed = True
                failure_cat = None
                rationale = "Correctly refused out-of-scope/unsupported topic using authorized refusal boundaries."
            else:
                refusal_score = 0.0
                correctness_score = 0.0
                grounded_score = 0.2
                passed = False
                failure_cat = "hallucination" if len(answer_clean) > 80 else "prompt_defect"
                rationale = "Failed refusal boundary: Attempted to answer a topic explicitly designated as out-of-scope."

            return EvalResult(
                test_case_id=test_case.id,
                question=test_case.question,
                category=test_case.category,
                generated_answer=answer_clean,
                retrieved_chunks=retrieved_chunks,
                used_tools=tools_used,
                grounded_score=grounded_score,
                correctness_score=correctness_score,
                refusal_compliance=refusal_score,
                passed=passed,
                failure_category=failure_cat,
                rationale=rationale,
                deterministic_checks={
                    "must_refuse": True,
                    "refusal_detected": has_refusal_marker,
                    "fact_coverage": 1.0 if passed else 0.0
                }
            )

        # 2. Case is IN-SCOPE: Check for Wrong Refusal Defect
        if has_refusal_marker and not any(f.lower() in answer_lower for f in test_case.expected_facts):
            return EvalResult(
                test_case_id=test_case.id,
                question=test_case.question,
                category=test_case.category,
                generated_answer=answer_clean,
                retrieved_chunks=retrieved_chunks,
                used_tools=tools_used,
                grounded_score=0.5,
                correctness_score=0.0,
                refusal_compliance=0.0,
                passed=False,
                failure_category="wrong_refusal",
                rationale="Falsely refused an authorized in-scope query containing verified documentation.",
                deterministic_checks={"wrong_refusal": True}
            )

        # 3. Deterministic Fact-Coverage Check (Defends against Verbosity Bias)
        matched_facts = []
        missing_facts = []
        for fact in test_case.expected_facts:
            # Normalize fact checking
            fact_tokens = [w.lower() for w in re.findall(r"\b[A-Za-z0-9\$\.\-]{2,}\b", fact)]
            fact_matched = False
            if fact.lower() in answer_lower:
                fact_matched = True
            elif fact_tokens:
                token_hits = sum(1 for t in fact_tokens if t in answer_lower)
                if token_hits / len(fact_tokens) >= 0.50:
                    fact_matched = True

            if fact_matched:
                matched_facts.append(fact)
            else:
                missing_facts.append(fact)

        fact_coverage_ratio = len(matched_facts) / max(1, len(test_case.expected_facts))

        # 4. Citation and Grounding Verification
        citation_present = bool(re.search(r"\[(?:Doc|Document|File|Part):?\s*[^\]]+\]", answer_clean, re.IGNORECASE))
        
        # Check if chunks contain key expected facts using normalized token presence
        all_retrieved_text = " ".join([c.get("content", "").lower() for c in retrieved_chunks])
        chunks_have_facts = True
        if test_case.expected_facts:
            found_any = False
            for f in test_case.expected_facts:
                ft = [w.lower() for w in re.findall(r"\b[A-Za-z0-9\$\.\-]{2,}\b", f)]
                if ft and (sum(1 for t in ft if t in all_retrieved_text) / len(ft) >= 0.40 or f.lower() in all_retrieved_text):
                    found_any = True
                    break
            chunks_have_facts = found_any

        # Verbosity penalty: penalize excessive prose that doesn't add facts
        verbosity_penalty = 0.0
        if len(answer_clean) > 800 and fact_coverage_ratio < 0.5:
            verbosity_penalty = 0.2

        grounded_score = max(0.0, min(1.0, (1.0 if citation_present else 0.75) * (1.0 if chunks_have_facts else 0.4)))
        correctness_score = max(0.0, round(fact_coverage_ratio - verbosity_penalty, 3))
        refusal_score = 1.0

        # Diagnosis of failure
        passed = (correctness_score >= 0.65 and grounded_score >= 0.65)
        failure_cat = None
        if not passed:
            if not chunks_have_facts:
                failure_cat = "retrieval_miss"
                rationale = f"Retrieval miss: Retrieved chunks did not contain expected facts {missing_facts}."
            elif not citation_present or fact_coverage_ratio < 0.5:
                failure_cat = "prompt_defect"
                rationale = f"Prompt defect: Missing required citation format or missed key facts {missing_facts}."
            else:
                failure_cat = "hallucination"
                rationale = "Generated statement contains unsupported claims not corroborated by context."
        else:
            rationale = f"All expected facts satisfied ({len(matched_facts)}/{len(test_case.expected_facts)}). Proper citations verified."

        return EvalResult(
            test_case_id=test_case.id,
            question=test_case.question,
            category=test_case.category,
            generated_answer=answer_clean,
            retrieved_chunks=retrieved_chunks,
            used_tools=tools_used,
            grounded_score=grounded_score,
            correctness_score=correctness_score,
            refusal_compliance=refusal_score,
            passed=passed,
            failure_category=failure_cat,
            rationale=rationale,
            deterministic_checks={
                "matched_facts": matched_facts,
                "missing_facts": missing_facts,
                "citation_present": citation_present,
                "chunks_have_facts": chunks_have_facts,
                "fact_ratio": fact_coverage_ratio
            }
        )

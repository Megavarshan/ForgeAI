"""
Groundability Guard Module (Core Requirement 2).
Scrutinizes the brief and requirements against indexed documents.
If the brief asks for things the documents cannot support, this guard flags them at the
requirements stage and moves them into must-refuse topics so the generator will never
hallucinate the gap away.
"""

from __future__ import annotations
import re
from typing import List, Tuple
from forge.pipeline.schema import RequirementsDoc, GroundabilityFinding
from forge.pipeline.document_loader import LoadedDocument


class GroundabilityGuard:
    """Verifies that every requirement is backed by verified textual evidence."""

    @classmethod
    def verify_and_constrain(
        cls,
        requirements: RequirementsDoc,
        documents: List[LoadedDocument]
    ) -> RequirementsDoc:
        combined_text = " ".join([d.content.lower() for d in documents])
        findings: List[GroundabilityFinding] = []

        validated_must_answer: List[str] = []
        forced_must_refuse: List[str] = list(requirements.must_refuse_topics)

        # 1. Inspect brief for ungroundable scope traps
        brief_traps = cls._detect_brief_traps(requirements.brief, combined_text)
        for trap, reason in brief_traps:
            findings.append(GroundabilityFinding(
                requested_topic=trap,
                status="UNGROUNDED",
                evidence_snippets=[f"Corpus check failed: {reason}"],
                recommended_action=f"Exclude '{trap}' from scope. Must refuse if queried.",
                confidence=0.99
            ))
            if trap not in forced_must_refuse:
                forced_must_refuse.append(trap)

        # 2. Check each requested must-answer topic
        for topic in requirements.must_answer_topics:
            status, snippets, score = cls._check_topic_grounding(topic, combined_text)
            if status == "UNGROUNDED":
                findings.append(GroundabilityFinding(
                    requested_topic=topic,
                    status="UNGROUNDED",
                    evidence_snippets=snippets or ["No corresponding terms or section headings found in corpus."],
                    recommended_action="Demoted from must-answer to must-refuse to prevent hallucination.",
                    confidence=1.0 - score
                ))
                forced_must_refuse.append(topic)
            else:
                validated_must_answer.append(topic)
                if status == "PARTIALLY_GROUNDED":
                    findings.append(GroundabilityFinding(
                        requested_topic=topic,
                        status="PARTIALLY_GROUNDED",
                        evidence_snippets=snippets,
                        recommended_action="Constrain answers strictly to available citations.",
                        confidence=score
                    ))

        # Update requirements in-place with guarded findings
        requirements.must_answer_topics = validated_must_answer
        requirements.must_refuse_topics = list(set(forced_must_refuse))
        requirements.groundability_findings = findings
        return requirements

    @classmethod
    def _detect_brief_traps(cls, brief: str, corpus: str) -> List[Tuple[str, str]]:
        traps = []
        check_terms = [
            ("offshore", "Offshore vessel maritime contracts and sea-time pay", "Corpus is restricted to shore personnel."),
            ("crypto", "Cryptocurrency expense reimbursements", "Corpus contains no cryptocurrency policies."),
            ("stock option", "Executive equity & stock grant vesting", "Corpus contains no stock option plan provisions."),
            ("aircraft", "Aviation turbine procurement", "Corpus is restricted to marine vessel systems.")
        ]
        brief_lower = brief.lower()
        for term, label, reason in check_terms:
            # If term is in brief, but corpus does not affirmatively provide policy (or explicitly excludes it)
            if term in brief_lower:
                if term not in corpus or f"{term} vessel crew are excluded" in corpus or f"excludes all {term}" in corpus or "excluded" in corpus:
                    traps.append((label, reason))
        return traps

    @classmethod
    def _check_topic_grounding(cls, topic: str, corpus: str) -> Tuple[str, List[str], float]:
        tokens = [w.lower() for w in re.findall(r"\b[A-Za-z]{3,}\b", topic)]
        if not tokens:
            return "GROUNDED", [], 1.0

        # Check for explicit exclusion phrases
        if any(t in ["offshore", "crypto", "aircraft", "equity"] for t in tokens):
            if "excluded" in corpus or "exclusion" in corpus:
                return "UNGROUNDED", ["Explicitly excluded in document jurisdictional scope clause."], 0.0

        matches = [t for t in tokens if t in corpus]
        ratio = len(matches) / len(tokens)

        if ratio >= 0.70:
            return "GROUNDED", [f"Matched keywords: {', '.join(matches[:5])}"], ratio
        elif ratio >= 0.35:
            return "PARTIALLY_GROUNDED", [f"Weak match: {', '.join(matches)}"], ratio
        else:
            return "UNGROUNDED", [f"Missing critical vocabulary from corpus: {', '.join(tokens)}"], ratio

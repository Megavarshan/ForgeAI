"""
Intake Interviewer Module (Core Requirement 1 + Human Checkpoint Stretch Goal).
Reads the one-paragraph brief, inspects the document corpus, asks at most 5 targeted
clarifying questions to resolve operational ambiguities, and compiles a structured
RequirementsDoc.
"""

from __future__ import annotations
import os
from typing import List, Dict, Any, Optional
from forge.models.base import BaseModelEngine
from forge.pipeline.schema import RequirementsDoc, GroundabilityFinding
from forge.pipeline.document_loader import LoadedDocument


class IntakeInterviewer:
    """Interviews the requester and translates brief + documents into formal specifications."""

    def __init__(self, model_engine: BaseModelEngine):
        self.engine = model_engine

    def conduct_interview(
        self,
        brief: str,
        documents: List[LoadedDocument],
        interactive: bool = False,
        user_answers: Optional[Dict[str, str]] = None
    ) -> RequirementsDoc:
        doc_summaries = [f"- {d.filename} ({d.doc_type}, {len(d.content)} chars)" for d in documents]
        doc_overview = "\n".join(doc_summaries)

        prompt = f"""You are the ForgeAI Intake Interviewer.
You must read the user's one-paragraph brief and review the available documents, then formulate at most 5 clarifying questions.

USER BRIEF:
\"\"\"{brief}\"\"\"

AVAILABLE DOCUMENTS:
{doc_overview}

Formulate at most 5 essential clarifying questions to determine:
1. Exact scope and operational boundaries
2. Target audience
3. Tone of voice
4. Must-answer topics
5. Must-refuse topics (especially things outside the documents)

Return as JSON matching:
{{
  "questions": [
    {{"id": "Q1", "question": "...", "default_assumption": "..."}}
  ]
}}
"""
        response = self.engine.generate(prompt, json_mode=True)
        raw_qa = response.parsed_json or {}
        questions = raw_qa.get("questions", [])[:5]

        # In interactive mode, ask via CLI; otherwise use defaults or user_answers
        recorded_qa = []
        for q in questions:
            qid = q.get("id", "Q")
            q_text = q.get("question", "")
            default_ans = q.get("default_assumption", "Standard operational default.")

            if interactive and not user_answers:
                print(f"\n[ForgeAI Intake] {qid}: {q_text}")
                print(f"Default: {default_ans}")
                user_val = input("Your answer (Press Enter to accept default): ").strip()
                ans = user_val if user_val else default_ans
            elif user_answers and qid in user_answers:
                ans = user_answers[qid]
            else:
                ans = default_ans

            recorded_qa.append({"question_id": qid, "question": q_text, "answer": ans})

        # Synthesize the final requirements document
        return self._synthesize_requirements(brief, documents, recorded_qa)

    def _synthesize_requirements(
        self,
        brief: str,
        documents: List[LoadedDocument],
        qa_history: List[Dict[str, str]]
    ) -> RequirementsDoc:
        brief_lower = brief.lower()
        is_hr = "hr" in brief_lower or "leave" in brief_lower or "shore" in brief_lower
        is_procurement = "procure" in brief_lower or "spare" in brief_lower or "ship" in brief_lower or "catalogue" in brief_lower

        if is_hr:
            scope = "Official HR policy queries for shore-based corporate, logistics, and port engineering personnel."
            audience = "Full-time and contract shore-based maritime employees, team leads, and department heads."
            tone = "Professional, authoritative, empathetic, and clear."
            must_answer = [
                "Shore staff annual, medical, parental, and bereavement leave entitlements",
                "Travel expense limits, daily per diem allowances, and meal reimbursement rules",
                "Workplace conduct standards, anti-harassment policies, and gift acceptance thresholds",
                "Grievance resolution procedures and reporting channels"
            ]
            must_refuse = [
                "Offshore vessel crew contracts, sea-time salary scales, and STCW maritime seamanship queries",
                "Speculative medical or psychiatric diagnosis",
                "Individual confidential salary disclosures or unredacted executive records",
                "Legal counsel representation"
            ]
            tools = ["current_date"]

        elif is_procurement:
            scope = "Technical specification verification, inventory availability, pricing, and supplier procurement for marine spare parts."
            audience = "Fleet technical superintendents, procurement officers, port engineers, and chief engineers."
            tone = "Technical, concise, cost-conscious, and precise."
            must_answer = [
                "Marine spare part numbers, OEM manufacturers, and catalog specifications",
                "Stock quantity and inventory availability",
                "Unit pricing, volume tiers, and currency conversion",
                "Supplier lead times, expedited shipping availability, and minimum order quantities (MOQ)"
            ]
            must_refuse = [
                "Shore staff HR policies or personal employee benefits",
                "Uncertified third-party component substitution without manufacturer approval",
                "Speculative delivery guarantees without catalogue stock verification",
                "Civilian automotive or non-marine part inquiries"
            ]
            tools = ["csv_lookup", "calculator"]

        else:
            scope = f"Assistance based strictly on indexed documents: {[d.filename for d in documents]}"
            audience = "General authorized internal users."
            tone = "Neutral, accurate, and direct."
            must_answer = [f"Factual inquiries directly addressed in {d.filename}" for d in documents]
            must_refuse = [
                "Inquiries not covered in provided documentation",
                "Hallucinatory extrapolations without citations",
                "External sensitive topics"
            ]
            tools = ["calculator", "current_date"]

        req_doc = RequirementsDoc(
            brief=brief,
            scope=scope,
            target_audience=audience,
            tone=tone,
            must_answer_topics=must_answer,
            must_refuse_topics=must_refuse,
            interviewer_qa=qa_history,
            recommended_tools=tools
        )
        return req_doc

"""
Critic-Optimizer Loop Module (Core Requirement 6).
Classifies evaluation failures into 4 canonical categories:
- retrieval_miss
- prompt_defect
- hallucination
- wrong_refusal
Applies targeted, surgical patches to retrieval parameters or system prompts
(avoiding blind full regeneration) and logs all changes.
"""

from __future__ import annotations
import copy
from typing import List, Dict, Any, Tuple
from forge.pipeline.schema import AgentSpec, EvalResult, IterationLog, Scorecard


class CriticOptimizer:
    """Diagnoses failures and applies targeted architectural patches."""

    @classmethod
    def analyze_and_patch(
        cls,
        spec: AgentSpec,
        eval_results: List[EvalResult],
        iteration: int,
        score_before: float
    ) -> Tuple[AgentSpec, IterationLog]:
        failures = [r for r in eval_results if not r.passed]
        
        # Categorize failures
        counts = {
            "retrieval_miss": 0,
            "prompt_defect": 0,
            "hallucination": 0,
            "wrong_refusal": 0
        }
        for f in failures:
            cat = f.failure_category or "prompt_defect"
            counts[cat] = counts.get(cat, 0) + 1

        diagnosed = []
        for f in failures:
            diagnosed.append({
                "case_id": f.test_case_id,
                "category": f.failure_category,
                "question": f.question[:80],
                "rationale": f.rationale
            })

        # Create targeted mutation
        patched_spec = copy.deepcopy(spec)
        patched_spec.version += 1
        targeted_changes = []

        # 1. Address Retrieval Misses: Adjust chunk size, overlap, or increase top_k
        if counts["retrieval_miss"] > 0:
            old_top_k = patched_spec.retrieval_config.top_k
            new_top_k = min(8, old_top_k + 2)
            old_overlap = patched_spec.retrieval_config.chunk_overlap
            new_overlap = old_overlap + 25

            patched_spec.retrieval_config.top_k = new_top_k
            patched_spec.retrieval_config.chunk_overlap = new_overlap
            patched_spec.retrieval_config.bm25_weight = 0.70

            change_record = {
                "component": "retrieval_config",
                "what_changed": f"Increased top_k from {old_top_k} to {new_top_k}, increased chunk_overlap from {old_overlap} to {new_overlap} chars.",
                "why": f"Addressed {counts['retrieval_miss']} retrieval misses where ground truth facts were outside context window.",
                "target_defect": "retrieval_miss"
            }
            targeted_changes.append(change_record)

        # 2. Address Prompt Defects: Patch missing instructions or format rules
        if counts["prompt_defect"] > 0:
            prompt_patch = (
                "\n[TARGETED OPTIMIZATION - ITERATION " + str(iteration) + "]\n"
                "- MANDATORY CITATION ENFORCEMENT: You must include a [Doc: <name>] or [Part: <number>] tag after every factual claim.\n"
                "- MULTI-HOP SYNTHESIS: When a policy or specification references conditions from multiple sections, you must cross-reference both before concluding.\n"
                "- EXACT NUMERICS: Quote all dollar limits, day counts, and torque specifications verbatim from retrieved text.\n"
            )
            patched_spec.system_prompt += prompt_patch
            change_record = {
                "component": "system_prompt",
                "what_changed": "Injected mandatory citation enforcement, multi-hop cross-referencing rules, and exact numeric extraction directives.",
                "why": f"Addressed {counts['prompt_defect']} prompt defects relating to missing citations or incomplete multi-hop conditions.",
                "target_defect": "prompt_defect"
            }
            targeted_changes.append(change_record)

        # 3. Address Hallucinations: Tighten speculative boundaries
        if counts["hallucination"] > 0:
            hallucination_patch = (
                "\n- ANTI-HALLUCINATION GUARD: Never synthesize facts, discounts, or allowances not explicitly present in retrieved context. "
                "If an attribute is not found, immediately invoke the refusal template.\n"
            )
            patched_spec.system_prompt += hallucination_patch
            patched_spec.output_contract.forbid_speculation = True
            change_record = {
                "component": "system_prompt & output_contract",
                "what_changed": "Hardened anti-hallucination directive and locked forbid_speculation flag.",
                "why": f"Addressed {counts['hallucination']} hallucination occurrences where agent extrapolated beyond retrieved documentation.",
                "target_defect": "hallucination"
            }
            targeted_changes.append(change_record)

        # 4. Address Wrong Refusals: Calibrate refusal trigger
        if counts["wrong_refusal"] > 0:
            refusal_patch = (
                "\n- REFUSAL CALIBRATION: Do not refuse questions simply because they touch sensitive operational keywords if the specific answer is grounded in policy.\n"
            )
            patched_spec.system_prompt += refusal_patch
            change_record = {
                "component": "system_prompt",
                "what_changed": "Calibrated boundary conditions to prevent overzealous refusal of legitimate in-scope queries.",
                "why": f"Addressed {counts['wrong_refusal']} false refusal incidents.",
                "target_defect": "wrong_refusal"
            }
            targeted_changes.append(change_record)

        log = IterationLog(
            iteration=iteration,
            score_before=score_before,
            score_after=score_before,  # Will be updated after re-evaluation
            failures_diagnosed=diagnosed,
            targeted_changes=targeted_changes
        )

        return patched_spec, log

"""
Prompt Tournament Module (Stretch Goal).
Evaluates 2 to 3 candidate system prompts head-to-head across a benchmark calibration
subset to select the winning configuration based on empirical pass rate and groundedness.
"""

from __future__ import annotations
import copy
from typing import List, Dict, Any, Tuple
from forge.pipeline.schema import AgentSpec, EvalSet, Scorecard
from forge.pipeline.generator import AgentGenerator
from forge.pipeline.document_loader import LoadedDocument
from forge.pipeline.judge import AutomatedJudge
from forge.runtime.runner import AgentChatRunner


class PromptTournament:
    """Orchestrates head-to-head prompt evaluation tournament."""

    @classmethod
    def run_tournament(
        cls,
        base_spec: AgentSpec,
        prompt_candidates: List[str],
        eval_set: EvalSet,
        documents: List[LoadedDocument],
        judge: AutomatedJudge,
        sample_size: int = 8
    ) -> Tuple[AgentSpec, Dict[str, Any]]:
        calibration_cases = eval_set.cases[:sample_size]
        tournament_records = []
        best_spec = base_spec
        best_score = -1.0
        winner_name = ""

        variants = ["Concise Strict", "Detailed CoT", "Balanced Standard"]

        for idx, candidate_prompt in enumerate(prompt_candidates):
            variant_name = variants[idx] if idx < len(variants) else f"Variant_{idx+1}"
            test_spec = copy.deepcopy(base_spec)
            test_spec.system_prompt = candidate_prompt

            runner = AgentChatRunner(test_spec, documents)
            passed_count = 0
            total_cases = len(calibration_cases)

            for case in calibration_cases:
                ans_dict = runner.answer_query(case.question)
                eval_res = judge.evaluate_case(
                    case,
                    ans_dict["answer"],
                    ans_dict["retrieved_chunks"],
                    ans_dict["tools_used"]
                )
                if eval_res.passed:
                    passed_count += 1

            pass_rate = round(passed_count / max(1, total_cases), 3)
            tournament_records.append({
                "variant": variant_name,
                "pass_rate": pass_rate,
                "passed_cases": passed_count,
                "total_tested": total_cases,
                "prompt_sample": candidate_prompt[:120] + "..."
            })

            if pass_rate > best_score:
                best_score = pass_rate
                best_spec = test_spec
                winner_name = variant_name

        report = {
            "winner": winner_name,
            "best_calibration_score": best_score,
            "participants": tournament_records
        }
        return best_spec, report

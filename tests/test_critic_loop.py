"""
Unit tests for Critic-Optimizer Feedback Loop.
Tests defect classification and targeted parameter mutation.
"""

import unittest
from forge.pipeline.schema import AgentSpec, EvalResult, ChunkingAndRetrievalConfig, OutputContract
from forge.pipeline.critic import CriticOptimizer


class TestCriticLoop(unittest.TestCase):

    def setUp(self):
        self.spec = AgentSpec(
            agent_id="test_agent",
            name="TestAgent",
            description="Testing Critic",
            system_prompt="Initial prompt",
            retrieval_config=ChunkingAndRetrievalConfig(top_k=3, chunk_overlap=50),
            tools=["current_date"],
            output_contract=OutputContract()
        )

    def test_retrieval_miss_triggers_top_k_expansion(self):
        eval_results = [
            EvalResult(
                test_case_id="TC_01",
                question="Q1",
                category="answerable",
                generated_answer="Partial info",
                passed=False,
                failure_category="retrieval_miss",
                rationale="Passage not retrieved"
            )
        ]

        patched, log = CriticOptimizer.analyze_and_patch(self.spec, eval_results, iteration=1, score_before=0.5)

        # Retrieval top_k should have been incremented
        self.assertEqual(patched.retrieval_config.top_k, 5)
        self.assertGreater(patched.retrieval_config.chunk_overlap, 50)
        self.assertTrue(any(c["target_defect"] == "retrieval_miss" for c in log.targeted_changes))

    def test_prompt_defect_patches_prompt(self):
        eval_results = [
            EvalResult(
                test_case_id="TC_02",
                question="Q2",
                category="answerable",
                generated_answer="Missing citation",
                passed=False,
                failure_category="prompt_defect",
                rationale="Missing citation tag"
            )
        ]

        patched, log = CriticOptimizer.analyze_and_patch(self.spec, eval_results, iteration=1, score_before=0.6)

        self.assertIn("TARGETED OPTIMIZATION", patched.system_prompt)
        self.assertTrue(any(c["target_defect"] == "prompt_defect" for c in log.targeted_changes))


if __name__ == "__main__":
    unittest.main()

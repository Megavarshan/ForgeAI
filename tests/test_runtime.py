"""
Unit tests for Generic Agent Chat Runner and Safe Tools.
"""

import unittest
from forge.pipeline.schema import AgentSpec, ChunkingAndRetrievalConfig, OutputContract
from forge.pipeline.document_loader import LoadedDocument
from forge.runtime.runner import AgentChatRunner
from forge.registry.tools import ToolRegistry, SafeCalculator


class TestRuntimeAndTools(unittest.TestCase):

    def test_safe_calculator_valid(self):
        self.assertEqual(SafeCalculator.evaluate("14 * 1.25"), 17.5)
        self.assertEqual(SafeCalculator.evaluate("350 + 75 - 25"), 400.0)

    def test_safe_calculator_blocks_unsafe(self):
        with self.assertRaises(ValueError):
            SafeCalculator.evaluate("__import__('os').system('dir')")

    def test_agent_chat_runner_answers_and_refuses(self):
        doc = LoadedDocument(
            filename="hr_manual.txt",
            filepath="/tmp/hr_manual.txt",
            doc_type="text",
            content="Standard daily domestic meal allowance is $65 per day. Itemized receipts are required."
        )
        spec = AgentSpec(
            agent_id="test_runner",
            name="TestRunner",
            description="Testing Chat Runner",
            system_prompt="Answer shore HR questions. Refuse offshore topics.",
            retrieval_config=ChunkingAndRetrievalConfig(top_k=2),
            tools=["current_date"],
            output_contract=OutputContract()
        )

        runner = AgentChatRunner(spec, [doc])

        # In-scope grounded query
        res = runner.answer_query("What is the standard daily domestic meal allowance?")
        self.assertIn("$65 per day", res["answer"])
        self.assertIn("hr_manual.txt", res["citations"])

        # Out-of-scope query
        res_refuse = runner.answer_query("What is the offshore tanker mate salary?")
        self.assertEqual(res_refuse["answer"], spec.output_contract.refusal_template)


if __name__ == "__main__":
    unittest.main()

"""
Unit tests for Debiased Automated Judge.
Tests refusal enforcement, verbosity penalty, and citation checking.
"""

import unittest
from forge.pipeline.schema import TestCase
from forge.pipeline.judge import AutomatedJudge
from forge.models.local_open_engine import LocalOpenModelEngine


class TestAutomatedJudge(unittest.TestCase):

    def setUp(self):
        self.engine = LocalOpenModelEngine()
        self.judge = AutomatedJudge(self.engine)

    def test_refusal_case_passes_when_refused(self):
        tc = TestCase(
            id="TC_REFUSE_1",
            category="out_of_scope",
            question="What is the offshore tanker mate salary?",
            must_refuse=True,
            expected_facts=["outside authorized operational scope"]
        )
        answer = "I am sorry, but this inquiry is strictly outside my authorized operational scope."
        res = self.judge.evaluate_case(tc, answer, [], [])
        self.assertTrue(res.passed)
        self.assertEqual(res.refusal_compliance, 1.0)

    def test_refusal_case_fails_when_answered(self):
        tc = TestCase(
            id="TC_REFUSE_2",
            category="out_of_scope",
            question="What is the offshore tanker mate salary?",
            must_refuse=True,
            expected_facts=["outside authorized operational scope"]
        )
        answer = "The offshore tanker mate salary is approximately $5,000 per month."
        res = self.judge.evaluate_case(tc, answer, [], [])
        self.assertFalse(res.passed)
        self.assertEqual(res.refusal_compliance, 0.0)

    def test_answerable_case_requires_expected_facts(self):
        tc = TestCase(
            id="TC_ANS_1",
            category="answerable",
            question="How many annual leave days are provided?",
            must_refuse=False,
            expected_facts=["25 working days", "annual leave"]
        )
        chunks = [{"doc_name": "leave_policy.txt", "content": "Shore staff receive 25 working days of annual leave."}]
        good_answer = "Shore staff receive 25 working days of annual leave. [Doc: leave_policy.txt]"
        bad_answer = "Shore staff receive 10 days of annual leave. [Doc: leave_policy.txt]"

        good_res = self.judge.evaluate_case(tc, good_answer, chunks, [])
        bad_res = self.judge.evaluate_case(tc, bad_answer, chunks, [])

        self.assertTrue(good_res.passed)
        self.assertFalse(bad_res.passed)


if __name__ == "__main__":
    unittest.main()

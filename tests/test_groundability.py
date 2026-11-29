"""
Unit tests for Groundability Guard.
Verifies that ungroundable user asks are flagged and demoted to must-refuse topics.
"""

import unittest
from forge.pipeline.schema import RequirementsDoc
from forge.pipeline.document_loader import LoadedDocument
from forge.pipeline.groundability import GroundabilityGuard


class TestGroundabilityGuard(unittest.TestCase):

    def setUp(self):
        self.doc = LoadedDocument(
            filename="shore_leave.txt",
            filepath="/tmp/shore_leave.txt",
            doc_type="text",
            content="Shore staff are entitled to 25 days annual leave. Offshore vessel crew are excluded."
        )

    def test_flags_unsupported_brief_topics(self):
        reqs = RequirementsDoc(
            brief="I need an assistant for offshore vessel seafarer rotations and cryptocurrency bonuses.",
            scope="General HR",
            target_audience="Employees",
            tone="Helpful",
            must_answer_topics=["Offshore crew salaries", "Annual leave for shore staff"],
            must_refuse_topics=[]
        )

        guarded = GroundabilityGuard.verify_and_constrain(reqs, [self.doc])

        # Must flag ungrounded items
        findings = guarded.groundability_findings
        self.assertTrue(any(f.status == "UNGROUNDED" for f in findings))

        # Offshore topics must be demoted to must_refuse
        self.assertTrue(any("offshore" in t.lower() for t in guarded.must_refuse_topics))
        self.assertNotIn("Offshore crew salaries", guarded.must_answer_topics)

    def test_retains_grounded_topics(self):
        reqs = RequirementsDoc(
            brief="Assistant for shore staff annual leave.",
            scope="Shore staff leave",
            target_audience="Shore staff",
            tone="Helpful",
            must_answer_topics=["Annual leave for shore staff"],
            must_refuse_topics=[]
        )
        guarded = GroundabilityGuard.verify_and_constrain(reqs, [self.doc])
        self.assertIn("Annual leave for shore staff", guarded.must_answer_topics)


if __name__ == "__main__":
    unittest.main()

import unittest
from datetime import datetime, timezone

from anka_ai import Evidence, FindingStatus, assess_evidence


class EvidenceAssessmentTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 17, 10, tzinfo=timezone.utc)

    def evidence(self, evidence_id, quality="verified"):
        return Evidence(evidence_id, "source-a", "Observed event", self.now, quality)

    def test_verified_evidence_supports_finding(self):
        finding = assess_evidence("A supported statement", [self.evidence("e-1")])
        self.assertEqual(finding.status, FindingStatus.SUPPORTED)
        self.assertEqual(finding.evidence_ids, ("e-1",))
        self.assertIsNone(finding.confidence)

    def test_unverified_only_is_insufficient(self):
        finding = assess_evidence("Needs verification", [self.evidence("e-2", "unverified")])
        self.assertEqual(finding.status, FindingStatus.INSUFFICIENT_EVIDENCE)
        self.assertEqual(finding.evidence_ids, ())
        self.assertTrue(finding.limitations)

    def test_stale_evidence_is_not_usable(self):
        finding = assess_evidence("Old report", [self.evidence("e-3", "stale")])
        self.assertEqual(finding.status, FindingStatus.INSUFFICIENT_EVIDENCE)

    def test_conflict_is_explicit(self):
        finding = assess_evidence(
            "Conflicting reports",
            [self.evidence("e-1"), self.evidence("e-2", "partial")],
            conflicting=True,
        )
        self.assertEqual(finding.status, FindingStatus.CONFLICTING_EVIDENCE)
        self.assertEqual(len(finding.evidence_ids), 2)
        self.assertTrue(any("human review" in item for item in finding.limitations))

    def test_rejects_naive_timestamp(self):
        with self.assertRaises(ValueError):
            Evidence("e", "source", "Summary", datetime(2026, 12, 17, 10))

    def test_rejects_invalid_quality(self):
        with self.assertRaises(ValueError):
            self.evidence("e", "excellent")

    def test_rejects_empty_statement(self):
        with self.assertRaises(ValueError):
            assess_evidence(" ", [])

if __name__ == "__main__":
    unittest.main()

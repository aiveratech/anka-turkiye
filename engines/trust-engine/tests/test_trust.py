import unittest
from datetime import datetime, timezone

from anka_trust import (
    AccessDecision,
    AuditEvent,
    AuditLog,
    Principal,
    Provenance,
    Resource,
    decide_access,
    validate_provenance,
)


class ProvenanceTests(unittest.TestCase):
    def test_requires_source_license_attribution_and_record(self):
        item = Provenance(
            "afad", "license:example", "AFAD attribution",
            datetime(2026, 12, 17, 10, tzinfo=timezone.utc), "record-1"
        )
        self.assertIs(validate_provenance(item), item)

    def test_rejects_missing_attribution(self):
        with self.assertRaises(ValueError):
            Provenance(
                "afad", "license:example", " ",
                datetime(2026, 12, 17, 10, tzinfo=timezone.utc), "record-1"
            )

    def test_rejects_naive_collection_time(self):
        with self.assertRaises(ValueError):
            Provenance("afad", "license:example", "AFAD",
                       datetime(2026, 12, 17, 10), "record-1")


class AuthorizationTests(unittest.TestCase):
    def test_matching_role_is_allowed(self):
        self.assertEqual(
            decide_access(Principal("user-1", frozenset({"analyst"})),
                          Resource("map-layer", frozenset({"analyst", "admin"}))),
            AccessDecision.ALLOW,
        )

    def test_missing_role_or_empty_policy_is_denied(self):
        self.assertEqual(
            decide_access(Principal("user-1", frozenset({"viewer"})),
                          Resource("restricted-layer", frozenset({"admin"}))),
            AccessDecision.DENY,
        )
        self.assertEqual(
            decide_access(Principal("user-1", frozenset({"admin"})),
                          Resource("unconfigured", frozenset())),
            AccessDecision.DENY,
        )


class AuditTests(unittest.TestCase):
    def test_append_only_snapshot_and_utc_normalization(self):
        log = AuditLog()
        event = AuditEvent("user-1", "view", "map", 
                           datetime.fromisoformat("2026-12-17T13:00:00+03:00"), "success")
        log.append(event)
        snapshot = log.snapshot()
        self.assertEqual(len(snapshot), 1)
        self.assertEqual(snapshot[0].occurred_at.hour, 10)
        self.assertIsInstance(snapshot, tuple)
        with self.assertRaises(AttributeError):
            snapshot.append(event)

    def test_rejects_invalid_outcome(self):
        with self.assertRaises(ValueError):
            AuditEvent("user-1", "view", "map",
                       datetime(2026, 12, 17, 10, tzinfo=timezone.utc), "maybe")


if __name__ == "__main__":
    unittest.main()

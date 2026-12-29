import unittest
from datetime import date

from app.publication_safety import safe_text
from rag_client import build_snapshot_payload


class SnapshotPayloadTests(unittest.TestCase):
    def test_payload_preserves_question_and_uses_inclusive_date_range(self):
        payload = build_snapshot_payload(
            "كم عدد التعليقات؟",
            ["Official page", "Students group"],
            date(2026, 10, 1),
            date(2026, 10, 31),
            "a" * 64,
            "hybrid",
            True,
        )

        self.assertEqual(payload, {
            "question": "كم عدد التعليقات؟",
            "sources": ["Official page", "Students group"],
            "after": "2026-10-01T00:00:00",
            "before": "2026-11-01T00:00:00",
            "snapshot_sha256": "a" * 64,
            "retrieval": "hybrid",
            "generate": True,
        })

    def test_payload_rejects_reversed_dates(self):
        with self.assertRaisesRegex(ValueError, "start date"):
            build_snapshot_payload(
                "How many comments?",
                ["Official page"],
                date(2026, 11, 1),
                date(2026, 10, 1),
                "a" * 64,
                "lexical",
                False,
            )


class PublicationSafetyTests(unittest.TestCase):
    def test_safe_text_redacts_contact_details_and_identifiers(self):
        text = safe_text(
            "Call +20 100 123 4567, email student@example.org, message @student, "
            "visit https://example.org/profile, or use ID 22-12345."
        )

        for sensitive_value in (
            "+20 100 123 4567",
            "student@example.org",
            "@student",
            "https://example.org/profile",
            "22-12345",
        ):
            self.assertNotIn(sensitive_value, text)


if __name__ == "__main__":
    unittest.main()

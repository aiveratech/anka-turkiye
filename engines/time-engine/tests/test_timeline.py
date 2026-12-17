import unittest
from datetime import datetime, timedelta, timezone

from anka_time import (
    TemporalEvent,
    TemporalWindow,
    events_in_window,
    sort_events,
    stale_after,
)

UTC = timezone.utc


class TimelineTests(unittest.TestCase):
    def setUp(self):
        self.early = TemporalEvent(
            "quake-1", datetime(2026, 12, 17, 9, tzinfo=UTC), "earthquake", "afad"
        )
        self.late = TemporalEvent(
            "fire-1", datetime(2026, 12, 17, 11, tzinfo=UTC), "fire", "firms"
        )

    def test_event_normalizes_offset_to_utc(self):
        event = TemporalEvent(
            "x", datetime.fromisoformat("2026-12-17T12:00:00+03:00"), "test", "source"
        )
        self.assertEqual(event.observed_at, datetime(2026, 12, 17, 9, tzinfo=UTC))

    def test_rejects_naive_datetime(self):
        with self.assertRaises(ValueError):
            TemporalEvent("x", datetime(2026, 12, 17, 9), "test", "source")

    def test_window_is_inclusive_and_normalized(self):
        window = TemporalWindow(
            datetime(2026, 12, 17, 12, tzinfo=timezone(timedelta(hours=3))),
            datetime(2026, 12, 17, 15, tzinfo=timezone(timedelta(hours=3))),
        )
        self.assertTrue(window.contains(datetime(2026, 12, 17, 9, tzinfo=UTC)))
        self.assertTrue(window.contains(datetime(2026, 12, 17, 12, tzinfo=UTC)))
        self.assertFalse(window.contains(datetime(2026, 12, 17, 8, 59, tzinfo=UTC)))

    def test_rejects_inverted_window(self):
        with self.assertRaises(ValueError):
            TemporalWindow(
                datetime(2026, 12, 17, 10, tzinfo=UTC),
                datetime(2026, 12, 17, 9, tzinfo=UTC),
            )

    def test_sort_and_window_selection(self):
        events = [self.late, self.early]
        self.assertEqual([e.event_id for e in sort_events(events)], ["quake-1", "fire-1"])
        selected = events_in_window(
            events,
            TemporalWindow(
                datetime(2026, 12, 17, 9, tzinfo=UTC),
                datetime(2026, 12, 17, 10, tzinfo=UTC),
            ),
        )
        self.assertEqual([e.event_id for e in selected], ["quake-1"])
        self.assertEqual(events, [self.late, self.early])

    def test_stale_boundary_and_future_timestamp(self):
        now = datetime(2026, 12, 17, 12, tzinfo=UTC)
        self.assertFalse(
            stale_after(now - timedelta(minutes=5), now=now, max_age=timedelta(minutes=5))
        )
        self.assertTrue(
            stale_after(now - timedelta(minutes=5, seconds=1), now=now, max_age=timedelta(minutes=5))
        )
        self.assertFalse(
            stale_after(now + timedelta(minutes=1), now=now, max_age=timedelta(minutes=5))
        )

    def test_rejects_negative_max_age(self):
        with self.assertRaises(ValueError):
            stale_after(self.early.observed_at, now=self.late.observed_at, max_age=timedelta(seconds=-1))


if __name__ == "__main__":
    unittest.main()

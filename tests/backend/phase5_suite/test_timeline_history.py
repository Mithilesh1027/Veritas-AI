import unittest
from datetime import timedelta
from phase5 import ClaimTimeline, ClaimHistory, Claim
from .helpers import at

class TimelineTests(unittest.TestCase):
    def test_ordering_and_first_seen(self):
        t = ClaimTimeline()
        t.record("c", "sighting", ts=at(5)); t.record("c", "first_seen", ts=at(1))
        self.assertEqual([e.kind for e in t.events("c")], ["first_seen", "sighting"])
        self.assertEqual(t.first_seen("c"), at(1))

    def test_filters(self):
        t = ClaimTimeline()
        for h in (0, 1, 2):
            t.record("c", "sighting", ts=at(h))
        t.record("c", "alert_raised", ts=at(2))
        self.assertEqual(len(t.events("c", kinds=["sighting"])), 3)
        self.assertEqual(len(t.events("c", since=at(1), until=at(2))), 3)

    def test_spread_buckets_and_velocity(self):
        t = ClaimTimeline()
        for h in (0, 0.2, 0.4, 2.5):
            t.record("c", "sighting", ts=at(h))
        self.assertEqual([n for _, n in t.spread("c")], [3, 0, 1])
        self.assertEqual(t.velocity("c", timedelta(hours=1), now=at(3)), 1.0)

    def test_empty(self):
        t = ClaimTimeline()
        self.assertIsNone(t.first_seen("x")); self.assertEqual(t.spread("x"), [])

class HistoryTests(unittest.TestCase):
    def test_versions_diff_flips(self):
        h, c = ClaimHistory(), Claim("c", "text")
        h.record(c)
        c.verdict, c.confidence = "true", 0.9
        h.record(c, ["e1"], actor="bot")
        c.verdict = "false"
        h.record(c, ["e1", "e2"], actor="alice", note="override")
        self.assertEqual(len(h.versions("c")), 3)
        self.assertEqual(h.diff("c", 1, 2)["verdict"], ("unverified", "true"))
        self.assertEqual(h.flip_count("c"), 2)
        self.assertEqual(h.latest("c").actor, "alice")

    def test_identical_snapshot_not_duplicated(self):
        h, c = ClaimHistory(), Claim("c", "t")
        h.record(c); h.record(c)
        self.assertEqual(len(h.versions("c")), 1)
        h.record(c, force=True)
        self.assertEqual(len(h.versions("c")), 2)

    def test_json_roundtrip(self):
        h, c = ClaimHistory(), Claim("c", "t", verdict="true")
        h.record(c, ["e1"])
        h2 = ClaimHistory.from_json(h.to_json())
        self.assertEqual(h2.latest("c"), h.latest("c"))

if __name__ == "__main__":
    unittest.main()

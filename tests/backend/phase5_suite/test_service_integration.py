import unittest
from datetime import timedelta
from phase5 import (IntelligenceService, Claim, Source, Evidence, Stance, Item, Severity, Watchlist)
from .helpers import at, ev, ARTICLE

class T(unittest.TestCase):
    def build(self):
        s = IntelligenceService()
        for src in (Source("A", "a.com", kind="primary"), Source("B", "b.com"), Source("C", "c.com")):
            s.add_source(src)
        s.add_claim(Claim("c1", "The new bridge opens next spring", created_at=at(0)))
        return s

    def test_copy_inflated_claim_flagged_and_queued(self):
        s = self.build()
        s.add_evidence(ev("e1", src="B", text=ARTICLE, hours=1))
        s.add_evidence(ev("e2", src="C", text=ARTICLE, hours=2))
        s.set_verdict("c1", "true", 0.9)
        a = s.analyze("c1")
        self.assertEqual(a.independence.effective_sources, 1)
        self.assertEqual(len(a.copies), 1)
        self.assertEqual(a.skeptic.outcome, "needs_review")
        self.assertEqual(len(s.reviews.pending()), 1)
        self.assertEqual(s.graph.origin_sources("c1"), {"B"})
        kinds = [e.kind for e in s.timeline.events("c1")]
        self.assertEqual(kinds[0], "first_seen"); self.assertIn("evidence_added", kinds)

    def test_conflict_raises_alert_and_timeline(self):
        s = self.build()
        s.add_evidence(ev("e1", src="A", text="official statement", hours=1))
        s.add_evidence(ev("e2", src="B", text="reporter dispute", stance=Stance.REFUTES, hours=2))
        a = s.analyze("c1")
        self.assertTrue(any(c.kind == "stance" for c in a.conflicts))
        self.assertEqual([x.kind for x in s.alerts.open_alerts()], ["evidence_conflict"])
        self.assertIn("conflict_detected", [e.kind for e in s.timeline.events("c1")])

    def test_review_override_updates_history_and_alerts(self):
        s = self.build()
        s.set_verdict("c1", "true", 0.8)
        t = s.reviews.enqueue("c1", "manual", 80)
        s.reviews.resolve(t.id, "alice", "override", "wrong", "false")
        self.assertEqual(s.claims["c1"].verdict, "false")
        self.assertEqual(s.history.latest("c1").actor, "alice")
        self.assertEqual(s.history.flip_count("c1"), 2)
        self.assertTrue(any(a.kind == "verdict_changed" for a in s.alerts.open_alerts()))
        kinds = [e.kind for e in s.timeline.events("c1")]
        self.assertIn("review_resolved", kinds); self.assertIn("verdict_changed", kinds)

    def test_monitoring_pipeline_end_to_end(self):
        s = self.build()
        s.watchlists.add(Watchlist("w", "bridge", keywords=["bridge"], severity=Severity.HIGH))
        feed = lambda: [Item("i1", "Bridge collapse rumor spreads", "B", "c1", at(3)),
                        Item("i2", "weather is nice", "B", "", at(3)),
                        Item("i1", "Bridge collapse rumor spreads", "B", "c1", at(3))]
        m = s.make_monitor([feed])
        self.assertEqual(m.run_once(), 2)
        (alert,) = s.alerts.open_alerts()
        self.assertEqual((alert.kind, alert.watchlist_id, alert.claim_id), ("watchlist_hit", "w", "c1"))
        self.assertEqual(len(s.timeline.events("c1", kinds=["sighting"])), 1)

    def test_clustering_via_service(self):
        s = self.build()
        c2 = s.add_claim(Claim("c2", "bridge opens next spring says mayor"))
        self.assertEqual(c2, s.clusterer.cluster_of("c1"))

if __name__ == "__main__":
    unittest.main()

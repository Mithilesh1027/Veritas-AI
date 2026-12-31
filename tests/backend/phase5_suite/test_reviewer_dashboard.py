import json, unittest
from phase5 import ReviewQueue, Dashboard, AlertManager, NarrativeClusterer, Severity

class QueueTests(unittest.TestCase):
    def test_priority_order_and_dedupe_per_claim(self):
        q = ReviewQueue()
        q.enqueue("c1", "a", 40); q.enqueue("c2", "b", 90)
        t = q.enqueue("c1", "c", 95)
        self.assertEqual(len(q.pending()), 2)
        self.assertEqual((t.priority, t.reasons), (95, ["a", "c"]))
        self.assertEqual([x.claim_id for x in q.pending()], ["c1", "c2"])

    def test_next_for_assigns_and_is_sticky(self):
        q = ReviewQueue(); q.enqueue("c1", "a", 10); q.enqueue("c2", "b", 20)
        t = q.next_for("alice")
        self.assertEqual((t.claim_id, t.status, t.assignee), ("c2", "assigned", "alice"))
        self.assertEqual(q.next_for("alice").id, t.id)
        self.assertEqual(q.next_for("bob").claim_id, "c1")
        self.assertIsNone(q.next_for("carol"))

    def test_resolve_rules_and_listener(self):
        q, seen = ReviewQueue(), []
        q.add_listener(seen.append)
        t = q.enqueue("c1", "a")
        with self.assertRaises(ValueError): q.resolve(t.id, "a", "bogus")
        with self.assertRaises(ValueError): q.resolve(t.id, "a", "override")
        q.resolve(t.id, "a", "override", "n", "false")
        with self.assertRaises(ValueError): q.resolve(t.id, "a", "confirm")
        with self.assertRaises(ValueError): q.assign(t.id, "b")
        self.assertEqual(len(seen), 1)
        self.assertEqual(q.stats()["decisions"], {"override": 1})
        self.assertEqual(len(q.pending()), 0)
        self.assertEqual(q.enqueue("c1", "again").status, "pending")  # new task after resolution

class DashTests(unittest.TestCase):
    def setUp(self):
        self.q, self.a, self.c = ReviewQueue(), AlertManager(), NarrativeClusterer()
        self.c.add("1", "vaccine infertility women")
        self.q.enqueue("c<1>", "<script>x</script>", 60)
        self.a.raise_alert("k", "bad <b>thing</b>", Severity.HIGH, "c1")
        self.d = Dashboard(self.q, self.a, self.c)

    def test_snapshot_shape(self):
        s = self.d.snapshot()
        self.assertEqual(s["queue"]["pending"], 1)
        self.assertEqual(s["alerts"]["counts"]["HIGH"], 1)
        self.assertEqual(s["top_narratives"][0]["size"], 1)
        json.dumps(s)

    def test_html_escapes(self):
        h = self.d.render_html()
        self.assertNotIn("<script>", h); self.assertNotIn("<b>thing", h)
        self.assertIn("&lt;script&gt;", h)


if __name__ == "__main__":
    unittest.main()

import time, unittest
from datetime import timedelta
from phase5 import (Watchlist, WatchlistManager, Item, AlertManager, Severity, BackgroundMonitor)
from .helpers import at

class WatchlistTests(unittest.TestCase):
    def setUp(self):
        self.m = WatchlistManager()
        self.m.add(Watchlist("w1", "health", keywords=["vaccine", "mRNA hoax"], exclude=["cat vaccine"],
                             source_ids=["bad.example"], severity=Severity.HIGH))

    def test_keyword_whole_word_and_case(self):
        self.assertEqual(len(self.m.match(Item("1", "New VACCINE study"))), 1)
        self.assertEqual(self.m.match(Item("1", "vaccinewashing is a word")), [])

    def test_phrase_exclude_source_cluster_claim(self):
        self.assertEqual(self.m.match(Item("1", "cat vaccine clinic opens")), [])
        (hit,) = self.m.match(Item("2", "nothing relevant", source_id="bad.example"))
        self.assertEqual((hit.reasons, hit.severity), (("source:bad.example",), Severity.HIGH))
        self.m.add(Watchlist("w2", "n", cluster_ids=["N1"], claim_ids=["c9"]))
        (hit,) = self.m.match(Item("3", "zzz", claim_id="c9"), cluster_id="N1")
        self.assertEqual(set(hit.reasons), {"cluster:N1", "claim:c9"})

    def test_disable_remove(self):
        self.m.get("w1").enabled = False
        self.assertEqual(self.m.match(Item("1", "vaccine")), [])
        self.assertTrue(self.m.remove("w1")); self.assertFalse(self.m.remove("w1"))

class AlertTests(unittest.TestCase):
    def setUp(self):
        self.now = at(0)
        self.sent = []
        self.a = AlertManager([self.sent.append], timedelta(hours=1), clock=lambda: self.now)

    def test_dedupe_within_window(self):
        self.assertIsNotNone(self.a.raise_alert("k", "m", Severity.MEDIUM, "c1"))
        self.assertIsNone(self.a.raise_alert("k", "m", Severity.MEDIUM, "c1"))
        self.assertEqual(len(self.sent), 1)

    def test_escalation_and_window_expiry_and_distinct_keys(self):
        self.a.raise_alert("k", "m", Severity.MEDIUM, "c1")
        self.assertIsNotNone(self.a.raise_alert("k", "m", Severity.CRITICAL, "c1"))
        self.assertIsNotNone(self.a.raise_alert("k", "m", Severity.LOW, "c2"))
        self.now = at(2)
        self.assertIsNotNone(self.a.raise_alert("k", "m", Severity.CRITICAL, "c1"))

    def test_ack_ordering_counts_and_reraise_after_ack(self):
        x = self.a.raise_alert("k", "m", Severity.LOW, "c1")
        y = self.a.raise_alert("k2", "m", Severity.HIGH, "c1")
        self.assertEqual([al.id for al in self.a.open_alerts()], [y.id, x.id])
        self.assertTrue(self.a.acknowledge(y.id, "bob")); self.assertFalse(self.a.acknowledge(y.id, "bob"))
        self.assertEqual(self.a.counts()["HIGH"], 0)
        self.assertEqual(len(self.a.open_alerts(Severity.MEDIUM)), 0)
        self.assertIsNotNone(self.a.raise_alert("k2", "m", Severity.HIGH, "c1"))

    def test_broken_sink_does_not_break(self):
        a = AlertManager([lambda al: 1 / 0, self.sent.append])
        self.assertIsNotNone(a.raise_alert("k", "m"))
        self.assertEqual(len(self.sent), 1)

class MonitorTests(unittest.TestCase):
    def test_run_once_dedupes_and_isolates_errors(self):
        got = []
        def bad(): raise RuntimeError("down")
        def handler(it):
            if it.id == "boom": raise ValueError("x")
            got.append(it.id)
        feed = lambda: [Item("1", "a"), Item("boom", "b"), Item("2", "c")]
        m = BackgroundMonitor([bad, feed], handler)
        self.assertEqual(m.run_once(), 2)
        self.assertEqual(m.run_once(), 0)          # all now seen (boom was marked seen too)
        self.assertEqual(got, ["1", "2"])
        self.assertEqual(m.stats["errors"], 3)      # bad feed x2 + handler x1
        self.assertGreaterEqual(m.stats["duplicates"], 3)

    def test_seen_cache_bounded(self):
        m = BackgroundMonitor([lambda: [Item(str(i), "t") for i in range(10)]], lambda i: None, max_seen=3)
        m.run_once()
        self.assertLessEqual(len(m._seen), 3)

    def test_thread_start_stop(self):
        got = []
        batch = iter([[Item("1", "a")], [Item("2", "b")]] + [[]] * 100)
        m = BackgroundMonitor([lambda: next(batch)], lambda i: got.append(i.id), interval=0.01)
        m.start(); self.assertTrue(m.running)
        for _ in range(100):
            if len(got) == 2: break
            time.sleep(0.02)
        m.stop()
        self.assertEqual(got, ["1", "2"]); self.assertFalse(m.running)

if __name__ == "__main__":
    unittest.main()

import unittest
from phase5 import NarrativeClusterer, CopyDetector, IndependenceAnalyzer, Source
from phase5.copy_detection import simhash, hamming
from .helpers import ev, ARTICLE

class ClusterTests(unittest.TestCase):
    def test_groups_similar_and_separates_different(self):
        c = NarrativeClusterer(0.3)
        a = c.add("1", "vaccine causes infertility in young women, doctors warn")
        b = c.add("2", "new report says vaccine infertility risk for women is hidden")
        d = c.add("3", "election ballots were shredded in county warehouse")
        self.assertEqual(a, b); self.assertNotEqual(a, d)
        self.assertEqual(c.cluster_of("3"), d)

    def test_idempotent_match_and_top(self):
        c = NarrativeClusterer(0.3)
        c.add("1", "vaccine infertility women"); c.add("1", "completely different")
        self.assertEqual(len(c.clusters()), 1)
        self.assertEqual(c.match("vaccine women infertility rumor"), c.cluster_of("1"))
        self.assertIsNone(c.match("election ballots"))
        self.assertEqual(c.top(1)[0]["size"], 1)

    def test_consolidate_merges_bridged_clusters(self):
        c = NarrativeClusterer(0.5)
        c.add("1", "alpha beta gamma delta"); c.add("2", "epsilon zeta eta theta")
        c.add("3", "alpha beta epsilon zeta")  # joins one, bridges both
        before = len(c.clusters())
        merged = c.consolidate()
        self.assertEqual(len(c.clusters()), before - merged)

class CopyTests(unittest.TestCase):
    def test_verbatim_direction_by_time(self):
        items = [ev("late", src="B", text=ARTICLE, hours=5), ev("early", src="A", text=ARTICLE, hours=1)]
        (m,) = CopyDetector().detect(items)
        self.assertEqual((m.original_id, m.copy_id, m.kind, m.direction_known), ("early", "late", "verbatim", True))

    def test_derivative_excerpt(self):
        excerpt = " ".join(ARTICLE.split()[:14])
        long_copy = ARTICLE + " and the mayor said more repairs are planned for the downtown tunnels this year"
        (m,) = CopyDetector().detect([ev("a", text=long_copy, hours=1), ev("b", src="B", text=excerpt, hours=2)])
        self.assertEqual((m.kind, m.copy_id), ("derivative", "b"))

    def test_unrelated_and_unknown_direction(self):
        d = CopyDetector()
        self.assertEqual(d.detect([ev("a", text=ARTICLE), ev("b", text="completely unrelated sentence about cooking pasta tonight")]), [])
        (m,) = d.detect([ev("b", text=ARTICLE), ev("a", src="B", text=ARTICLE)])
        self.assertFalse(m.direction_known); self.assertEqual(m.original_id, "a")

    def test_simhash_close_for_similar(self):
        self.assertLess(hamming(simhash(ARTICLE), simhash(ARTICLE + " today")),
                        hamming(simhash(ARTICLE), simhash("zebra quantum violin harvest lantern orbit")))

class IndependenceTests(unittest.TestCase):
    def srcs(self, **kw):
        return {k: Source(k, **v) for k, v in kw.items()}

    def test_fully_independent(self):
        s = self.srcs(A=dict(domain="a.com", owner="o1"), B=dict(domain="b.com", owner="o2"))
        r = IndependenceAnalyzer().analyze(s, [ev("1", src="A"), ev("2", src="B")])
        self.assertEqual((r.raw_sources, r.effective_sources, r.ratio), (2, 2, 1.0))

    def test_same_owner_and_domain_collapse(self):
        s = self.srcs(A=dict(domain="www.a.com", owner="grp"), B=dict(domain="b.com", owner="grp"),
                      C=dict(domain="a.com", owner="z"))
        r = IndependenceAnalyzer().analyze(s, [ev("1", src="A"), ev("2", src="B"), ev("3", src="C")])
        self.assertEqual(r.effective_sources, 1)
        self.assertEqual({w for *_, w in r.links}, {"same_owner", "same_domain"})

    def test_copy_and_citation_collapse(self):
        s = self.srcs(A=dict(domain="a.com"), B=dict(domain="b.com"), C=dict(domain="c.com"), D=dict(domain="d.com"))
        evs = [ev("1", src="A", text=ARTICLE, hours=1), ev("2", src="B", text=ARTICLE, hours=2),
               ev("3", src="C", text="other", cites=["1"]), ev("4", src="D", text="independent reporting")]
        copies = CopyDetector().detect(evs)
        r = IndependenceAnalyzer().analyze(s, evs, copies)
        self.assertEqual(r.effective_sources, 2)
        self.assertEqual(r.group_of["A"], r.group_of["B"]); self.assertEqual(r.group_of["A"], r.group_of["C"])

    def test_empty(self):
        r = IndependenceAnalyzer().analyze({}, [])
        self.assertEqual((r.raw_sources, r.ratio), (0, 0.0))

if __name__ == "__main__":
    unittest.main()

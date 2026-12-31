import unittest
from phase5 import EvidenceGraph, Claim, Source, Stance, Relation
from .helpers import ev

class T(unittest.TestCase):
    def setUp(self):
        self.g = EvidenceGraph()
        self.g.add_claim(Claim("c1", "claim"))
        for s in "ABC":
            self.g.add_source(Source(s))
        self.g.add_evidence(ev("e1", src="A"))
        self.g.add_evidence(ev("e2", src="B", stance=Stance.REFUTES))
        self.g.add_evidence(ev("e3", src="C", stance=Stance.NEUTRAL))

    def test_evidence_by_stance(self):
        self.assertEqual(self.g.evidence_for("c1", Stance.SUPPORTS), ["e1"])
        self.assertEqual(self.g.evidence_for("c1", Stance.REFUTES), ["e2"])
        self.assertEqual(self.g.evidence_for("c1", Stance.NEUTRAL), ["e3"])
        self.assertEqual(len(self.g.evidence_for("c1")), 3)

    def test_source_of(self):
        self.assertEqual(self.g.source_of("e2"), "B")

    def test_citation_resolves_regardless_of_order(self):
        self.g.add_evidence(ev("e4", src="A", cites=["e9"]))   # e9 not yet known
        self.assertEqual(self.g.edges(Relation.CITES), [])
        self.g.add_evidence(ev("e9", src="B"))
        self.assertEqual(len(self.g.edges(Relation.CITES)), 1)

    def test_origins_follow_copy_and_cite_chain(self):
        self.g.add_evidence(ev("e4", src="B", cites=["e1"]))
        self.g.add_evidence(ev("e5", src="C"))
        self.g.add_copy("e5", "e4")
        self.assertEqual(self.g.origins("evidence:e5"), {"evidence:e1"})

    def test_origin_sources_collapse_to_one(self):
        g = EvidenceGraph(); g.add_claim(Claim("c1", "x"))
        g.add_evidence(ev("a", src="A")); g.add_evidence(ev("b", src="B", cites=["a"]))
        g.add_evidence(ev("c", src="C", cites=["A"]))
        self.assertEqual(g.origin_sources("c1"), {"A"})

    def test_cycle_safe(self):
        g = EvidenceGraph(); g.add_claim(Claim("c1", "x"))
        g.add_evidence(ev("a", src="A", cites=["b"])); g.add_evidence(ev("b", src="B", cites=["a"]))
        self.assertIsInstance(g.origins("evidence:a"), set)

    def test_duplicate_edges_ignored_and_components(self):
        n = len(self.g.edges())
        self.g.add_evidence(ev("e1", src="A"))
        self.assertEqual(len(self.g.edges()), n)
        self.assertEqual(len(self.g.components()), 1)

    def test_to_dict(self):
        d = self.g.to_dict()
        self.assertTrue(d["nodes"] and d["edges"])

if __name__ == "__main__":
    unittest.main()

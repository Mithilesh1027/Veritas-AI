import unittest
from datetime import timedelta
from phase5 import (SkepticAgent, SkepticContext, Claim, Source, Stance, Objection, Severity,
                    IndependenceAnalyzer, ConflictDetector, CopyDetector)
from .helpers import ev, at, ARTICLE

def ctx(claim, evs, srcs=None, flips=0, **kw):
    srcs = srcs or {e.source_id: Source(e.source_id, domain=e.source_id) for e in evs}
    copies = CopyDetector().detect(evs)
    ind = IndependenceAnalyzer().analyze(srcs, evs, copies)
    conf = ConflictDetector().detect(evs, srcs, ind)
    return SkepticContext(claim, evs, srcs, ind, conf, copies, flips, now=at(24), **kw)

class T(unittest.TestCase):
    agent = SkepticAgent()

    def test_no_evidence_needs_review(self):
        r = self.agent.review(ctx(Claim("c", "x", verdict="true", confidence=0.9), []))
        self.assertEqual(r.outcome, "needs_review"); self.assertIn("no_evidence", r.codes)

    def test_single_origin_decided_verdict_needs_review(self):
        r = self.agent.review(ctx(Claim("c", "x", verdict="true", confidence=0.9), [ev("1", hours=0)]))
        self.assertIn("single_origin", r.codes); self.assertEqual(r.outcome, "needs_review")
        self.assertLess(r.adjusted_confidence, 0.9)

    def test_strong_case_upheld(self):
        srcs = {"A": Source("A", domain="a", kind="primary"), "B": Source("B", domain="b"), "C": Source("C", domain="c")}
        evs = [ev("1", src="A", text="alpha report one", hours=1), ev("2", src="B", text="beta coverage two", hours=2),
               ev("3", src="C", text="gamma analysis three", hours=3, stance=Stance.NEUTRAL)]
        r = self.agent.review(ctx(Claim("c", "bridge opens", verdict="true", confidence=0.9), evs, srcs))
        self.assertEqual((r.outcome, r.objections), ("uphold", []))
        self.assertEqual(r.adjusted_confidence, 0.9)

    def test_copied_evidence_downgrade(self):
        evs = [ev("1", src="A", text=ARTICLE, hours=1), ev("2", src="B", text=ARTICLE, hours=2),
               ev("3", src="C", text="independent view of the matter", hours=3, stance=Stance.NEUTRAL)]
        srcs = {k: Source(k, domain=k, kind="primary" if k == "C" else "secondary") for k in "ABC"}
        r = self.agent.review(ctx(Claim("c", "x", verdict="unverified", confidence=1.0), evs, srcs))
        self.assertIn("copied_evidence", r.codes)

    def test_conflict_instability_staleness_absolutist(self):
        evs = [ev("1", src="A", hours=0), ev("2", src="B", stance=Stance.REFUTES, hours=0)]
        srcs = {"A": Source("A", kind="primary"), "B": Source("B")}
        c = ctx(Claim("c", "Everyone always lies", verdict="false", confidence=0.8), evs, srcs, flips=2, max_age_days=0)
        c.now = at(24 * 10)
        r = self.agent.review(c)
        for code in ("unresolved_conflict", "verdict_instability", "stale_evidence", "absolutist_claim"):
            self.assertIn(code, r.codes)
        self.assertEqual(r.outcome, "needs_review")

    def test_llm_challenger_added_and_failure_contained(self):
        a = SkepticAgent(llm_challenger=lambda c: [Objection("llm_doubt", Severity.CRITICAL, "suspicious")])
        r = a.review(ctx(Claim("c", "x", confidence=1.0), [ev("1")]))
        self.assertIn("llm_doubt", r.codes); self.assertEqual(r.outcome, "needs_review")
        bad = SkepticAgent(llm_challenger=lambda c: 1 / 0)
        self.assertIn("llm_challenger_failed", bad.review(ctx(Claim("c", "x"), [ev("1")])).codes)

    def test_custom_checks_only(self):
        a = SkepticAgent(checks=[lambda c: [Objection("x", Severity.LOW, "m")]])
        self.assertEqual(a.review(ctx(Claim("c", "x"), [ev("1")])).codes, ["x"])

if __name__ == "__main__":
    unittest.main()

import unittest
from phase5 import ConflictDetector, Source, Stance, Severity, IndependenceAnalyzer
from .helpers import ev

class T(unittest.TestCase):
    d = ConflictDetector()

    def test_no_conflict_when_one_sided(self):
        self.assertEqual(self.d.detect([ev("1"), ev("2", src="s2")]), [])

    def test_stance_conflict_medium_then_high(self):
        evs = [ev("1", src="A"), ev("2", src="B", stance=Stance.REFUTES)]
        (c,) = self.d.detect(evs)
        self.assertEqual((c.kind, c.severity), ("stance", Severity.MEDIUM))
        (c,) = self.d.detect(evs, {"A": Source("A", kind="primary"), "B": Source("B")})
        self.assertEqual(c.severity, Severity.HIGH)

    def test_stance_high_with_multiple_independent_groups(self):
        evs = [ev("1", src="A"), ev("2", src="B"), ev("3", src="C", stance=Stance.REFUTES),
               ev("4", src="D", stance=Stance.REFUTES)]
        srcs = {k: Source(k, domain=k) for k in "ABCD"}
        rep = IndependenceAnalyzer().analyze(srcs, evs)
        (c,) = self.d.detect(evs, srcs, rep)
        self.assertEqual(c.severity, Severity.HIGH)

    def test_dependent_group_not_counted_twice(self):
        evs = [ev("1", src="A"), ev("2", src="B"), ev("3", src="C", stance=Stance.REFUTES),
               ev("4", src="D", stance=Stance.REFUTES)]
        srcs = {"A": Source("A", owner="o"), "B": Source("B", owner="o"), "C": Source("C"), "D": Source("D")}
        rep = IndependenceAnalyzer().analyze(srcs, evs)
        (c,) = self.d.detect(evs, srcs, rep)
        self.assertEqual(c.severity, Severity.MEDIUM)

    def test_numeric_conflict(self):
        a = ev("1", src="A", text="Officials reported 1,200 people attended the downtown rally", stance=Stance.NEUTRAL)
        b = ev("2", src="B", text="Police reported 5,000 people attended the downtown rally", stance=Stance.NEUTRAL)
        (c,) = self.d.detect([a, b])
        self.assertEqual(c.kind, "numeric")

    def test_numeric_within_tolerance_and_same_source_ignored(self):
        a = ev("1", src="A", text="About 1,200 people attended the downtown rally", stance=Stance.NEUTRAL)
        b = ev("2", src="B", text="About 1200 people attended the downtown rally", stance=Stance.NEUTRAL)
        c = ev("3", src="A", text="About 9,000 people attended the downtown rally", stance=Stance.NEUTRAL)
        self.assertEqual(self.d.detect([a, b]), [])
        self.assertEqual(self.d.detect([a, c]), [])

    def test_date_conflict(self):
        a = ev("1", src="A", text="The rally in the downtown park happened on 2026-03-01", stance=Stance.NEUTRAL)
        b = ev("2", src="B", text="The rally in the downtown park happened on 2026-04-09", stance=Stance.NEUTRAL)
        self.assertEqual([c.kind for c in self.d.detect([a, b])], ["date"])

    def test_unrelated_topics_not_compared(self):
        a = ev("1", src="A", text="Budget is 5 million dollars", stance=Stance.NEUTRAL)
        b = ev("2", src="B", text="Storm will deliver 30 centimeters of snow", stance=Stance.NEUTRAL)
        self.assertEqual(self.d.detect([a, b]), [])

if __name__ == "__main__":
    unittest.main()

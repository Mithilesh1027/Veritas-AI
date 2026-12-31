"""End-to-end Phase 4 pipeline: evidence -> stance -> independence -> decision -> report."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

from . import __version__
from .config import VERDICT_AFFECTING_THRESHOLDS, Config
from .decision import decide
from .factcheck import match_factcheck
from .independence import assign_clusters
from .nli import NLIBackend
from .schema import (Claim, EvidenceAnalysis, EvidenceItem, FactCheckMatch, Stance, Verdict,
                     VerificationReport, canonical_hash, validate_inputs)
from .similarity import SimilarityBackend
from .stance import analyze_text_evidence, base_analysis, build_candidates, clip01
from .temporal import resolve_half_life, temporal_weight

_ONE_HOT = {Stance.SUPPORTS: (1.0, 0.0, 0.0), Stance.REFUTES: (0.0, 1.0, 0.0), Stance.NEUTRAL: (0.0, 0.0, 1.0)}

INDEPENDENCE_LIMITS = ("Independence is inferred from shared publisher, explicit citations and near-duplicate "
                       "text. Outlets that paraphrase the same unnamed upstream source without citing it "
                       "cannot be detected and will be counted as independent.")


class EvidenceAnalyzer:
    def __init__(self, similarity: SimilarityBackend, nli: NLIBackend, config: Optional[Config] = None) -> None:
        self.sim = similarity
        self.nli = nli
        self.cfg = config or Config()

    # ------------------------------------------------------------------ main entry point
    def analyze(self, claim: Claim, evidence: Sequence[EvidenceItem], as_of: Optional[datetime] = None
                ) -> VerificationReport:
        evidence = list(evidence)
        validate_inputs(claim, evidence)
        cfg = self.cfg
        as_of_source = "argument" if as_of is not None else "system clock"
        as_of = as_of or datetime.now(timezone.utc)
        tau_rel = cfg.relevance_threshold if cfg.relevance_threshold is not None else self.sim.default_relevance_threshold
        tau_match = (cfg.factcheck_match_threshold if cfg.factcheck_match_threshold is not None
                     else self.sim.default_match_threshold)

        # 1. candidates + corpus statistics for the similarity backend
        candidates = {e.evidence_id: build_candidates(e.text, cfg.use_sentence_windows) for e in evidence}
        corpus = [claim.text] + [c[0] for cs in candidates.values() for c in cs]
        corpus += [e.claim_review.claim_reviewed for e in evidence if e.claim_review]
        self.sim.fit(corpus)

        # 2. per-evidence: fact-check match or text stance; temporal weight; used/excluded
        analyses: List[EvidenceAnalysis] = []
        fact_checks: List[FactCheckMatch] = []
        for item in evidence:
            if item.is_demo:
                a = base_analysis(item, cfg)
                a.stance = Stance.IRRELEVANT
                a.exclusion_reason = "EXCLUDED: fictional demo material is not evidence about a real claim"
                a.temporal = temporal_weight(item.published_at, claim, cfg, as_of)
                a.notes.append("demo evidence is excluded from all verdict calculations")
                analyses.append(a)
                continue
            fc = match_factcheck(claim.text, item, self.sim, tau_match, cfg) if item.claim_review else None
            if fc is not None:
                fact_checks.append(fc)
            if fc is not None and fc.matched:
                a = self._factcheck_analysis(item, fc)
            else:
                a = analyze_text_evidence(claim.text, item, candidates[item.evidence_id], self.sim, self.nli,
                                          tau_rel, cfg)
                if fc is not None:
                    a.notes.append(fc.note)
            a.temporal = temporal_weight(item.published_at, claim, cfg, as_of)
            if a.stance is Stance.IRRELEVANT:
                a.used = False
            elif a.temporal.weight is None:
                a.used = False
                a.exclusion_reason = f"EXCLUDED: {a.temporal.note}"
            else:
                a.used = True
                a.weight = a.temporal.weight          # relevance is a gate, not a multiplier (decision.py)
            analyses.append(a)

        # 3. source independence among used evidence
        used_pairs = [(item, a) for item, a in zip(evidence, analyses) if a.used]
        reasons = assign_clusters(used_pairs, cfg) if used_pairs else {}

        # 4. decision
        decision, clusters = decide(analyses, reasons, cfg)
        self._check_invariants(analyses, decision)

        # 5. report
        resolved = {"relevance_threshold": tau_rel, "factcheck_match_threshold": tau_match}
        sens, half_life, defaulted = resolve_half_life(claim, cfg)
        warnings = self._warnings(claim, analyses, fact_checks, clusters, decision, defaulted, cfg)
        run: Dict[str, Any] = {
            "package_version": __version__,
            "as_of": as_of, "as_of_source": as_of_source,
            "input_sha256": canonical_hash({"claim": claim, "evidence": evidence}),
            "config_sha256": canonical_hash({"config": cfg, "resolved": resolved,
                                             "similarity": self.sim.describe(), "nli": self.nli.describe()}),
            "similarity_backend": self.sim.describe(),
            "nli_backend": self.nli.describe(),
            "parameters": cfg.as_report_dict(resolved),
            "temporal": {"sensitivity": sens, "half_life_days": half_life, "sensitivity_defaulted": defaulted,
                         "reference": (claim.reference_date or as_of)},
            "counts": {"evidence_total": len(analyses), "used": sum(a.used for a in analyses),
                       "excluded": sum(not a.used for a in analyses),
                       "independent_clusters_used": decision.independent_clusters_used,
                       "effective_independent_sources": decision.effective_independent_sources},
            "independence_limits": INDEPENDENCE_LIMITS,
        }
        trace = self._trace(analyses, clusters, decision, tau_rel, tau_match)
        return VerificationReport(claim=claim, run=run, verdict=decision, evidence=analyses, clusters=clusters,
                                  fact_checks=fact_checks, warnings=warnings, calculation_trace=trace)

    # ------------------------------------------------------------------ helpers
    def _factcheck_analysis(self, item: EvidenceItem, fc: FactCheckMatch) -> EvidenceAnalysis:
        a = base_analysis(item, self.cfg)
        a.path = "factcheck"
        a.is_fact_check_source = True
        a.stance = fc.mapped_stance
        a.relevance = clip01(fc.match_similarity)
        a.best_similarity = fc.match_similarity
        a.p_entail, a.p_contradict, a.p_neutral = _ONE_HOT[fc.mapped_stance]
        a.excerpt = f'{fc.publisher or "fact-checker"} rated "{fc.rating_text}" for the claim: "{fc.claim_reviewed}"'
        a.notes.append(fc.note)
        a.notes.append("one-hot stance from a published human verdict (not a model probability); "
                       "match similarity gates inclusion, weight = temporal weight")
        return a

    @staticmethod
    def _check_invariants(analyses: Sequence[EvidenceAnalysis], d) -> None:
        for name, total, expected in (("support", sum(a.contrib_support for a in analyses), d.support_mass),
                                      ("refute", sum(a.contrib_refute for a in analyses), d.refute_mass),
                                      ("neutral", sum(a.contrib_neutral for a in analyses), d.neutral_mass)):
            if abs(total - expected) > 1e-9:
                raise AssertionError(f"internal error: per-item {name} contributions ({total}) "
                                     f"do not sum to cluster total ({expected})")

    def _warnings(self, claim, analyses, fact_checks, clusters, decision, sens_defaulted, cfg) -> List[str]:
        w: List[str] = []
        if not self.nli.model_based:
            w.append(f"NLI backend '{self.nli.name}' is a formula baseline, not a trained model: stance "
                     f"probabilities are overlap/polarity heuristics. Use HFNLIBackend for production verification.")
        elif not self.nli.calibrated:
            w.append("NLI probabilities are uncalibrated (temperature not fitted on labelled data); the verdict "
                     "confidence inherits this. See calibration.fit_temperature.")
        if not self.sim.model_based:
            w.append(f"Similarity backend '{self.sim.name}' is lexical (no semantic embeddings): paraphrases "
                     f"without shared vocabulary will be missed or judged IRRELEVANT.")
        for p in VERDICT_AFFECTING_THRESHOLDS:
            prov = cfg.provenance.get(p, "")
            if "uncalibrated" in prov:
                w.append(f"Threshold '{p}' is an uncalibrated default ({prov}); results near it are not validated.")
        if sens_defaulted:
            w.append(f"Claim has no temporal_sensitivity; defaulted to '{cfg.default_temporal_sensitivity}'.")
        if not analyses:
            w.append("No evidence was supplied.")
        elif not any(a.used for a in analyses):
            w.append("All evidence was excluded (irrelevant or undated); verdict rests on no evidence.")
        if analyses and any(a.used for a in analyses) and \
                decision.effective_independent_sources < cfg.min_effective_sources:
            w.append(f"Thin sourcing: effective independent sources N_eff = "
                     f"{decision.effective_independent_sources:.3f} < {cfg.min_effective_sources:g}.")
        matched = [f for f in fact_checks if f.matched]
        if decision.verdict is Verdict.SUPPORTED and any(f.mapped_stance is Stance.REFUTES for f in matched):
            w.append("A matched fact-check REFUTES the claim although the aggregate verdict is SUPPORTED.")
        if decision.verdict is Verdict.REFUTED and any(f.mapped_stance is Stance.SUPPORTS for f in matched):
            w.append("A matched fact-check SUPPORTS the claim although the aggregate verdict is REFUTED.")
        if not decision.stable_under_leave_one_cluster_out:
            w.append("Verdict is not stable: removing a single source cluster changes it (see robustness table).")
        n_excl = sum(1 for a in analyses if not a.used)
        if n_excl:
            w.append(f"{n_excl} evidence item(s) were excluded and do not affect the verdict (reasons listed).")
        return w

    @staticmethod
    def _trace(analyses, clusters, decision, tau_rel, tau_match) -> List[str]:
        t = [f"relevance gate: tau_rel = {tau_rel:g}; fact-check match gate: tau_match = {tau_match:g}",
             "item weight w_i = t_i (temporal weight); stance strength comes from p_i"]
        for a in analyses:
            if a.used:
                t.append(f"{a.evidence_id} [{a.stance.value}, {a.path}]: relevance {a.relevance:.4f} passed the gate; "
                         f"w = t = {a.weight:.6f}; p(ent,con,neu)=({a.p_entail:.4f}, {a.p_contradict:.4f}, "
                         f"{a.p_neutral:.4f}); cluster {a.cluster_id}")
            else:
                t.append(f"{a.evidence_id}: not used - {a.exclusion_reason}")
        for c in clusters:
            t.append(f"{c.cluster_id} {{{', '.join(c.members)}}}: W = max w = {c.weight:.4f}; weighted-mean p = "
                     f"({c.p_entail:.4f}, {c.p_contradict:.4f}, {c.p_neutral:.4f}); mass (S,R,N) = "
                     f"({c.mass_support:.4f}, {c.mass_refute:.4f}, {c.mass_neutral:.4f})")
        return t + decision.rule_trace

"""Evidence-based decision engine.

Notation (per *used* evidence item i, in independent-source cluster c):

    t_i  temporal       2^(-age/H)                                            (temporal.py)
    w_i  = t_i          item weight.  Relevance r_i (similarity of the selected sentence, or the
                        fact-check match similarity) is a *gate* - items below tau are excluded - and
                        is reported, but is not multiplied in: cosine magnitude depends on sentence
                        length, not on evidential strength; the NLI probabilities already carry that.
    p_i  = (p_ent, p_con, p_neu)   NLI output for the selected sentence (one-hot for a matched fact-check)

Independence: duplicates must not add up.  For cluster c

    W_c   = max_{i in c} w_i                          (a cluster counts once, at its strongest member)
    p_c   = sum_i w_i p_i / sum_i w_i                 (weighted mean stance of the cluster)
    mass  = W_c * p_c                                 (support / refute / neutral mass)
    N_eff = sum_c W_c                                 (effective number of independent, current sources)

Totals  S = sum_c W_c p_ent,c     R = sum_c W_c p_con,c     N = sum_c W_c p_neu,c.
Per-item contributions are exact:  contrib_i = (W_c * w_i / sum_{j in c} w_j) * p_i  and sum to S, R, N.

Posterior.  Treat S and R as (fractional) pseudo-counts of independent supporting and
refuting evidence and put a Jeffreys Beta(0.5, 0.5) prior on theta, the probability that an
independent, fully relevant, current source supports (rather than refutes) the claim:

    theta | evidence  ~  Beta(alpha0 + S,  beta0 + R)

    P_support = P(theta > 0.5)      P_refute = 1 - P_support

Decision rule (d = ``decision_probability``, a policy value):

    P_support >= d                                  -> SUPPORTED   (confidence = P_support)
    P_refute  >= d                                  -> REFUTED     (confidence = P_refute)
    else  S >= u and R >= u   (u = evidence_unit)   -> CONFLICTING (strong evidence on both sides)
    else                                            -> NOT_ENOUGH_INFO

``confidence`` is therefore a posterior probability under this model; it is only as
trustworthy as the stance probabilities (calibrate the NLI temperature) and the
independence heuristics feeding it.  It is ``None`` for CONFLICTING / NOT_ENOUGH_INFO.
Leave-one-cluster-out re-runs the rule without each cluster to show how fragile the verdict is.
"""
from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

from .config import Config
from .schema import ClusterInfo, DecisionResult, EvidenceAnalysis, Verdict


def aggregate(analyses: Sequence[EvidenceAnalysis], cluster_reasons: Dict[str, List[str]]
              ) -> Tuple[List[ClusterInfo], float, float, float]:
    """Compute cluster masses and per-item contributions (mutates ``analyses``)."""
    by_cluster: Dict[str, List[EvidenceAnalysis]] = {}
    for a in analyses:
        if a.used and a.cluster_id:
            by_cluster.setdefault(a.cluster_id, []).append(a)
    clusters: List[ClusterInfo] = []
    for cid in sorted(by_cluster, key=lambda c: int(c[1:])):
        members = by_cluster[cid]
        total_w = sum(m.weight for m in members)
        W = max(m.weight for m in members)
        if total_w > 0:
            pe = sum(m.weight * m.p_entail for m in members) / total_w
            pc = sum(m.weight * m.p_contradict for m in members) / total_w
            pn = sum(m.weight * m.p_neutral for m in members) / total_w
        else:
            pe = pc = pn = 0.0
        for m in members:
            m.cluster_share = (W * m.weight / total_w) if total_w > 0 else 0.0
            m.contrib_support = m.cluster_share * m.p_entail
            m.contrib_refute = m.cluster_share * m.p_contradict
            m.contrib_neutral = m.cluster_share * m.p_neutral
        clusters.append(ClusterInfo(
            cluster_id=cid, members=[m.evidence_id for m in members],
            reasons=list(cluster_reasons.get(cid, [])), weight=W,
            p_entail=pe, p_contradict=pc, p_neutral=pn,
            mass_support=W * pe, mass_refute=W * pc, mass_neutral=W * pn))
    S = sum(c.mass_support for c in clusters)
    R = sum(c.mass_refute for c in clusters)
    N = sum(c.mass_neutral for c in clusters)
    return clusters, S, R, N


def posterior_summary(S: float, R: float, cfg: Config) -> Dict[str, float]:
    # Import SciPy only when an evidence assessment is requested; this keeps API startup light.
    from scipy.stats import beta as beta_dist

    a, b = cfg.prior_alpha + S, cfg.prior_beta + R
    p_support = float(beta_dist.sf(0.5, a, b))
    tail = (1.0 - cfg.credible_level) / 2.0
    lo, hi = (float(x) for x in beta_dist.ppf([tail, 1.0 - tail], a, b))
    return {"alpha": a, "beta": b, "p_support": p_support, "p_refute": 1.0 - p_support,
            "ci_low": lo, "ci_high": hi}


def verdict_from_masses(S: float, R: float, cfg: Config) -> Tuple[Verdict, Dict[str, float], str]:
    post = posterior_summary(S, R, cfg)
    d, u = cfg.decision_probability, cfg.evidence_unit
    if post["p_support"] >= d:
        v, why = Verdict.SUPPORTED, f"P(theta>0.5) = {post['p_support']:.4f} >= {d:g}"
    elif post["p_refute"] >= d:
        v, why = Verdict.REFUTED, f"P(theta<0.5) = {post['p_refute']:.4f} >= {d:g}"
    elif S >= u and R >= u:
        v, why = Verdict.CONFLICTING, (f"neither side reaches {d:g} (P_support={post['p_support']:.4f}) "
                                       f"but S={S:.4f} >= {u:g} and R={R:.4f} >= {u:g}")
    else:
        v, why = Verdict.NOT_ENOUGH_INFO, (f"neither side reaches {d:g} (P_support={post['p_support']:.4f}) "
                                           f"and S={S:.4f}, R={R:.4f} are not both >= {u:g}")
    return v, post, why


def decide(analyses: Sequence[EvidenceAnalysis], cluster_reasons: Dict[str, List[str]], cfg: Config
           ) -> Tuple[DecisionResult, List[ClusterInfo]]:
    clusters, S, R, N = aggregate(analyses, cluster_reasons)
    verdict, post, why = verdict_from_masses(S, R, cfg)

    if verdict is Verdict.SUPPORTED:
        confidence = post["p_support"]
        definition = "P(theta > 0.5) under Beta(alpha0+S, beta0+R): posterior probability that independent evidence favours the claim"
    elif verdict is Verdict.REFUTED:
        confidence = post["p_refute"]
        definition = "P(theta < 0.5) under Beta(alpha0+S, beta0+R): posterior probability that independent evidence disfavours the claim"
    else:
        confidence = None
        definition = ("no verdict confidence: neither P(theta>0.5) nor P(theta<0.5) reached the decision "
                      "probability; see posterior_support_probability")

    loo, stable = [], True
    for c in clusters:
        v2, post2, _ = verdict_from_masses(S - c.mass_support, R - c.mass_refute, cfg)
        flipped = v2 is not verdict
        stable &= not flipped
        loo.append({"removed_cluster": c.cluster_id, "members": c.members,
                    "support_mass": S - c.mass_support, "refute_mass": R - c.mass_refute,
                    "p_support": post2["p_support"], "verdict": v2.value, "verdict_changed": flipped})

    trace = [
        f"S = sum_c W_c*p_ent,c = {S:.6f}   R = sum_c W_c*p_con,c = {R:.6f}   N = sum_c W_c*p_neu,c = {N:.6f}",
        f"theta ~ Beta({cfg.prior_alpha:g}+{S:.6f}, {cfg.prior_beta:g}+{R:.6f}) = Beta({post['alpha']:.6f}, {post['beta']:.6f})",
        f"P(theta>0.5) = {post['p_support']:.6f}; {cfg.credible_level:.0%} credible interval for theta = "
        f"[{post['ci_low']:.4f}, {post['ci_high']:.4f}]",
        f"rule: {why} -> {verdict.value}",
    ]
    return DecisionResult(
        verdict=verdict, confidence=confidence, confidence_definition=definition,
        support_mass=S, refute_mass=R, neutral_mass=N, alpha=post["alpha"], beta=post["beta"],
        posterior_support_probability=post["p_support"], posterior_refute_probability=post["p_refute"],
        credible_level=cfg.credible_level, credible_low=post["ci_low"], credible_high=post["ci_high"],
        decision_probability=cfg.decision_probability, independent_clusters_used=len(clusters),
        effective_independent_sources=sum(c.weight for c in clusters),
        rule_trace=trace, leave_one_cluster_out=loo, stable_under_leave_one_cluster_out=stable), clusters

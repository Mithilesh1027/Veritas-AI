"""Markdown rendering of a VerificationReport (the JSON form is ``report.to_json()``)."""
from __future__ import annotations

from typing import List, Optional

from .schema import EvidenceAnalysis, VerificationReport


def _f(x: Optional[float], nd: int = 3) -> str:
    return "—" if x is None else f"{x:.{nd}f}"


def _g(x: Optional[float], sig: int = 4) -> str:
    """Significant-digit format so tiny weights (e.g. 1e-5) are not shown as 0.000."""
    return "—" if x is None else f"{x:.{sig}g}"


def _cell(s: Optional[str]) -> str:
    return "—" if s is None or s == "" else str(s).replace("|", "\\|").replace("\n", " ")


def _date(a: EvidenceAnalysis) -> str:
    return a.published_at.date().isoformat() if a.published_at else "undated"


def _source(a: EvidenceAnalysis) -> str:
    return a.source_name or a.domain or a.source_url or "unknown"


def render_markdown(r: VerificationReport) -> str:
    v = r.verdict
    used = sorted([a for a in r.evidence if a.used],
                  key=lambda a: -(a.contrib_support + a.contrib_refute + a.contrib_neutral))
    excluded = [a for a in r.evidence if not a.used]
    L: List[str] = []
    A = L.append

    A("# Evidence-based verification report\n")
    A(f"**Claim `{r.claim.claim_id}`:** {r.claim.text}\n")

    A("## Verdict\n")
    A("| | |\n|---|---|")
    A(f"| Verdict | **{v.verdict.value}** |")
    conf = f"{v.confidence:.4f} — {v.confidence_definition}" if v.confidence is not None \
        else f"none — {v.confidence_definition}"
    A(f"| Confidence | {conf} |")
    A(f"| Evidence mass (support / refute / neutral) | S = {v.support_mass:.4f}, R = {v.refute_mass:.4f}, N = {v.neutral_mass:.4f} |")
    A(f"| Posterior θ ~ Beta(α, β) | α = {v.alpha:.4f}, β = {v.beta:.4f} |")
    A(f"| P(θ > 0.5) / P(θ < 0.5) | {v.posterior_support_probability:.4f} / {v.posterior_refute_probability:.4f} (decision probability {v.decision_probability:g}) |")
    A(f"| {v.credible_level:.0%} credible interval for θ | [{v.credible_low:.4f}, {v.credible_high:.4f}] |")
    A(f"| Evidence used / excluded | {r.run['counts']['used']} / {r.run['counts']['excluded']} (of {r.run['counts']['evidence_total']}) |")
    A(f"| Independent source clusters used / effective N_eff = Σ W_c | {v.independent_clusters_used} / {v.effective_independent_sources:.3f} |")
    A(f"| Stable under leave-one-cluster-out | {'yes' if v.stable_under_leave_one_cluster_out else '**no**'} |\n")

    A("## Calculation trace\n")
    A("```")
    L.extend(r.calculation_trace)
    A("```\n")

    A("## Evidence used\n")
    if used:
        A("| ID | Source | Date | Stance | Relevance (gate) | p(ent / con / neu) | Weight w = temporal t | Cluster | → S | → R | → N |")
        A("|---|---|---|---|---|---|---|---|---|---|---|")
        for a in used:
            A(f"| {a.evidence_id} | {_cell(_source(a))} | {_date(a)} | {a.stance.value} | {_f(a.relevance)} | "
              f"{_f(a.p_entail)} / {_f(a.p_contradict)} / {_f(a.p_neutral)} | {_g(a.weight)} | "
              f"{a.cluster_id} | {_g(a.contrib_support)} | {_g(a.contrib_refute)} | {_g(a.contrib_neutral)} |")
        A("\nExact text each stance is based on:\n")
        for a in used:
            loc = (f"characters {a.excerpt_start}–{a.excerpt_end} of the evidence text" if a.excerpt_start is not None
                   else "structured fact-check record")
            A(f"**{a.evidence_id}** — {_cell(_source(a))}, {_date(a)}"
              f"{'  ·  ' + a.source_url if a.source_url else ''}  ")
            A(f"> {a.excerpt}\n")
            A(f"*{a.path} path · {loc} · text sha256 `{a.text_sha256[:12]}…` · backend similarity "
              f"{_f(a.best_similarity)} · {a.temporal.note}*")
            for n in a.notes:
                A(f"*note: {n}*")
            A("")
    else:
        A("_No evidence was used._\n")

    A("## Evidence considered but excluded\n")
    if excluded:
        A("| ID | Source | Date | Best similarity | Reason |\n|---|---|---|---|---|")
        for a in excluded:
            A(f"| {a.evidence_id} | {_cell(_source(a))} | {_date(a)} | {_f(a.best_similarity)} | {_cell(a.exclusion_reason)} |")
        A("")
    else:
        A("_None._\n")

    A("## Source independence\n")
    if r.clusters:
        A("| Cluster | Members | W = max w | Why grouped |\n|---|---|---|---|")
        for c in r.clusters:
            A(f"| {c.cluster_id} | {', '.join(c.members)} | {c.weight:.4f} | {_cell('; '.join(c.reasons)) if c.reasons else 'single source'} |")
        A(f"\n_{r.run['independence_limits']}_\n")
    else:
        A("_No used evidence._\n")

    A("## Fact-check matching\n")
    if r.fact_checks:
        A("| Evidence | Publisher | Rating | Reviewed claim | Match sim | τ_match | Matched | Stance |\n|---|---|---|---|---|---|---|---|")
        for f in r.fact_checks:
            A(f"| {f.evidence_id} | {_cell(f.publisher)} | {_cell(f.rating_text)} | {_cell(f.claim_reviewed)} | "
              f"{f.match_similarity:.3f} | {f.threshold:g} | {'yes' if f.matched else 'no'} | "
              f"{f.mapped_stance.value if f.mapped_stance else '—'} |")
        A("")
    else:
        A("_No structured fact-checks supplied._\n")

    A("## Robustness (leave-one-cluster-out)\n")
    if v.leave_one_cluster_out:
        A("| Removed | Members | S | R | P(θ>0.5) | Verdict | Changed |\n|---|---|---|---|---|---|---|")
        for x in v.leave_one_cluster_out:
            A(f"| {x['removed_cluster']} | {', '.join(x['members'])} | {x['support_mass']:.4f} | {x['refute_mass']:.4f} | "
              f"{x['p_support']:.4f} | {x['verdict']} | {'**yes**' if x['verdict_changed'] else 'no'} |")
        A("")
    else:
        A("_Not applicable._\n")

    A("## Configuration and provenance\n")
    run = r.run
    A(f"as_of `{run['as_of'].isoformat()}` ({run['as_of_source']}) · input sha256 `{run['input_sha256'][:16]}…` · "
      f"config sha256 `{run['config_sha256'][:16]}…` · package {run['package_version']}\n")
    A(f"- Similarity backend: `{run['similarity_backend']['name']}` (model_based={run['similarity_backend']['model_based']})")
    A(f"- NLI backend: `{run['nli_backend']['name']}` (model_based={run['nli_backend']['model_based']}, "
      f"calibrated={run['nli_backend']['calibrated']})\n")
    A("| Parameter | Value | Provenance |\n|---|---|---|")
    for name, entry in run["parameters"].items():
        A(f"| {name} | {_cell(str(entry['value']))} | {entry['provenance']} |")
    A("")

    A("## Warnings\n")
    if r.warnings:
        L.extend(f"- {w}" for w in r.warnings)
    else:
        A("_None._")
    return "\n".join(L) + "\n"

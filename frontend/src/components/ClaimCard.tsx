import { Link } from "react-router-dom";
import type { ClaimOut } from "../types/api";

const derivationLabel: Record<ClaimOut["derivation"], string> = {
  SENTENCE: "Stated in the text",
  CLAUSE: "Split from a longer sentence",
  CORE: "Core assertion, derived",
  FACET: "Detail, derived from the sentence",
};

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[8rem_1fr] gap-3 py-1.5 text-sm">
      <dt className="text-muted">{label}</dt><dd>{children}</dd>
    </div>
  );
}

export function ClaimCard({ claim }: { claim: ClaimOut }) {
  const c = claim.canonical;
  const canon = c.parsed
    ? [["Subject", c.subject], ["Predicate", c.predicate], ["Object", c.object], ["Amount", c.amount ? `${c.amount} ${c.currency ?? ""}` : null],
       ["Quantity", c.quantity ? `${c.quantity.value} ${c.quantity.unit ?? ""}` : null], ["Percent", c.percent],
       ["Location", c.location], ["Date", c.date]].filter(([, v]) => v)
    : [];
  return (
    <article className="border border-rule bg-panel p-4" data-testid="claim-card">
      <p className="font-serif text-lg leading-snug">{claim.text}</p>
      <p className="mt-1 text-xs text-muted">
        {derivationLabel[claim.derivation]} · type {claim.claim_type} · checkability {claim.checkability.toFixed(2)} · importance {claim.importance.toFixed(2)}
      </p>
      {claim.attribution && <p className="mt-1 text-xs text-muted">Attributed statement: “{claim.attribution}”</p>}
      {claim.unresolved_reference && <p className="mt-1 text-xs text-verdict-insufficient">The subject of this claim could not be resolved from the sentence.</p>}
      <p className="mt-2 text-sm"><Link to={`/evidence/${claim.claim_id}`} className="text-signal underline">Check this claim against evidence</Link></p>
      <details className="mt-3">
        <summary className="cursor-pointer text-sm text-signal">Extracted details</summary>
        <dl className="mt-2 divide-y divide-rule border-y border-rule">
          <Row label="Source sentence">{claim.source_sentence}</Row>
          <Row label="Entities">{claim.entities.length ? claim.entities.map((e) => `${e.text} (${e.entity_type.toLowerCase()})`).join(", ") : "none detected"}</Row>
          <Row label="Numbers">{claim.numbers.length ? claim.numbers.map((n) => `${n.raw} → ${n.value}${n.currency ? " " + n.currency : ""}`).join("; ") : "none"}</Row>
          <Row label="Dates">{claim.dates.length ? claim.dates.map((d) => `${d.raw}${d.iso ? " → " + d.iso : ""}`).join("; ") : "none"}</Row>
          <Row label="Locations">{claim.locations.length ? claim.locations.map((l) => l.text).join(", ") : "none"}</Row>
          <Row label="Canonical form">
            {c.parsed ? (
              <dl>{canon.map(([k, v]) => <div key={k as string}><span className="text-muted">{k}: </span>{v}</div>)}</dl>
            ) : "Could not be parsed into subject, predicate and object."}
          </Row>
          <Row label="Why this score">
            <ul className="list-disc pl-4">
              {claim.score_breakdown.checkability_signals.map((s) => (
                <li key={s.name}>{s.weight > 0 ? "+" : ""}{s.weight.toFixed(2)} {s.detail}</li>
              ))}
            </ul>
          </Row>
        </dl>
      </details>
    </article>
  );
}

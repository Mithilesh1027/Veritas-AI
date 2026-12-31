export function DemoBanner() {
  return (
    <div role="note" className="border border-verdict-insufficient bg-verdict-insufficient/10 px-4 py-3 text-sm">
      <strong className="font-semibold text-verdict-insufficient">DEMO DATA – NOT LIVE EVIDENCE</strong>
      <p className="mt-1 text-muted">
        These documents come from a small fictional corpus built into the app so the interface can be shown without API keys.
        The outlets, quotes and dates are invented and must not be treated as evidence about any real claim.
      </p>
    </div>
  );
}

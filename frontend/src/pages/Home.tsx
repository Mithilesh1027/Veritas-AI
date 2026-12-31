import { Link } from "react-router-dom";

function Pipeline() {
  const stages = [
    { t: "Claim", d: "Enter one checkable statement or extract claims from a news article." },
    { t: "Evidence", d: "Search for reporting, official sources, and existing fact-checks." },
    { t: "Claim check", d: "See whether retrieved sources support, contradict, or leave the claim unresolved." },
  ];
  return (
    <ol className="mt-8 grid gap-0 md:grid-cols-3" aria-label="How a claim is checked">
      {stages.map((s, i) => (
        <li key={s.t} className="relative border border-rule bg-panel p-5 md:border-r-0 md:last:border-r">
          <div className="font-serif text-lg font-medium">{s.t}</div>
          <p className="mt-2 text-sm text-muted">{s.d}</p>
          {i < 2 && <span aria-hidden className="absolute -right-2 top-1/2 z-10 hidden h-4 w-4 -translate-y-1/2 rotate-45 border-r border-t border-rule bg-panel md:block" />}
        </li>
      ))}
    </ol>
  );
}

export default function Home() {
  return (
    <div className="max-w-4xl">
      <h1 className="text-5xl font-medium leading-tight tracking-tight">Check a news claim against evidence.</h1>
      <p className="mt-4 max-w-2xl text-lg text-muted">
        Find out whether sources support or contradict a specific claim, and see when the available evidence is inconclusive.
      </p>
      <div className="mt-6 flex flex-wrap gap-3">
        <Link to="/analyze" className="rounded-sm bg-signal px-4 py-2 text-sm font-medium text-paper">Check a claim</Link>
        <Link to="/analyze" className="rounded-sm border border-rule px-4 py-2 text-sm font-medium">Analyze a news article</Link>
      </div>
      <Pipeline />
      <section className="mt-10 max-w-3xl">
        <h2 className="text-2xl font-medium">How to read the result</h2>
        <ul className="mt-3 grid gap-3 sm:grid-cols-2">
          <li className="border-l-2 border-verdict-supported bg-panel p-3"><strong>Supported</strong><p className="mt-1 text-sm text-muted">Retrieved evidence points toward the claim.</p></li>
          <li className="border-l-2 border-verdict-refuted bg-panel p-3"><strong>Refuted</strong><p className="mt-1 text-sm text-muted">Retrieved evidence points against the claim.</p></li>
          <li className="border-l-2 border-verdict-conflicting bg-panel p-3"><strong>Sources disagree</strong><p className="mt-1 text-sm text-muted">Relevant evidence supports and contradicts the claim.</p></li>
          <li className="border-l-2 border-verdict-insufficient bg-panel p-3"><strong>Inconclusive</strong><p className="mt-1 text-sm text-muted">The available evidence is not enough to decide.</p></li>
        </ul>
        <p className="mt-3 text-sm text-muted">These are evidence-based assessments of individual claims, not automatic true/fake labels for an entire article. Open the linked sources before drawing a conclusion.</p>
        <Link to="/responsible-ai" className="mt-2 inline-block text-sm text-signal underline">Read the limitations</Link>
      </section>
    </div>
  );
}

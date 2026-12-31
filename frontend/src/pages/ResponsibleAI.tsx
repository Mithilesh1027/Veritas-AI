const points = [
  "AI can make mistakes, including when explaining its own reasoning.",
  "Search results can be incomplete, and sources can be wrong.",
  "Evidence can conflict; the system reports the conflict instead of picking a side.",
  "Breaking news often lacks enough evidence for any assessment.",
  "Confidence describes the available evidence, not the probability that a claim is true.",
  "Verification depends on the availability, quality, independence, and recency of external evidence.",
  "Model predictions are signals, not proof of factuality.",
  "The system does not replace professional fact-checking. Open and read the cited sources.",
];
export default function ResponsibleAI() {
  return (
    <div className="max-w-2xl">
      <h1 className="text-3xl font-medium">Responsible AI</h1>
      <ul className="mt-5 list-disc space-y-2 pl-5 text-muted">{points.map((p) => <li key={p}>{p}</li>)}</ul>
    </div>
  );
}

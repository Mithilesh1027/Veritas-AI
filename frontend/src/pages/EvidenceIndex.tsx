import { Link } from "react-router-dom";

export default function EvidenceIndex() {
  return (
    <div className="max-w-2xl">
      <h1 className="text-3xl font-medium">Evidence</h1>
      <p className="mt-3 text-muted">Evidence is gathered per claim. Open a claim from your analysis or the saved claims list and choose “Find evidence”.</p>
      <p className="mt-4 text-sm"><Link to="/claims" className="text-signal underline">Saved claims</Link></p>
    </div>
  );
}

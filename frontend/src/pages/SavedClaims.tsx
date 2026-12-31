import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api } from "../services/api";

export default function SavedClaims() {
  const { data, isLoading, error } = useQuery({ queryKey: ["claims"], queryFn: () => api.claims(100), retry: false });
  return (
    <div className="max-w-3xl">
      <h1 className="text-3xl font-medium">Saved claims</h1>
      {isLoading && <p className="mt-4 text-muted">Loading…</p>}
      {error && <p role="alert" className="mt-4 text-verdict-refuted">{error.message}</p>}
      {data && data.items.length === 0 && <p className="mt-4 text-muted">No claims saved yet. <Link to="/analyze" className="text-signal underline">Analyze some text</Link>.</p>}
      {data && data.items.length > 0 && (
        <>
          <p className="mt-2 text-sm text-muted">{data.total} claim{data.total === 1 ? "" : "s"} stored in the database.</p>
          <ul className="mt-4 divide-y divide-rule border-y border-rule">
            {data.items.map((c) => (
              <li key={c.claim_id} className="py-3">
                <Link to={`/analysis/${c.analysis_id}`} className="font-serif text-lg hover:underline">{c.text}</Link>
                <div className="text-xs text-muted">{c.claim_type} · checkability {c.checkability.toFixed(2)} · <Link to={`/evidence/${c.claim_id}`} className="text-signal underline">Evidence</Link></div>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

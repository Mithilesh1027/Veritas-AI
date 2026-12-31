import type { Verdict } from "../types/api";
import { verdictMeta } from "../utils/verdict";

export function VerdictBadge({ verdict }: { verdict: Verdict }) {
  const m = verdictMeta[verdict];
  return <span className={`inline-block rounded-sm border px-2 py-0.5 text-sm font-medium ${m.cls}`}>{m.label}</span>;
}

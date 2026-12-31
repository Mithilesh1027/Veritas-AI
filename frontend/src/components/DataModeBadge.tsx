import { useSystemStatus } from "../hooks/useSystemStatus";

export function DataModeBadge() {
  const { data, isError } = useSystemStatus();
  if (isError) return <span className="text-sm text-verdict-refuted">Backend unreachable</span>;
  if (!data) return <span className="text-sm text-muted">Checking…</span>;
  const demo = data.data_mode === "DEMO";
  return (
    <span className={`rounded-sm border px-2 py-0.5 text-xs font-medium ${demo ? "border-verdict-insufficient text-verdict-insufficient" : "border-verdict-supported text-verdict-supported"}`}
      title={data.notice}>
      {demo ? "Demo data, not live evidence" : "Live data"}
    </span>
  );
}

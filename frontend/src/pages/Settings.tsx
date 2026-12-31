import { useSystemStatus } from "../hooks/useSystemStatus";

export default function Settings() {
  const { data, isError } = useSystemStatus();
  const rows: [string, string | undefined][] = data ? [
    ["Data mode", data.data_mode], ["Database", data.database], ["Search provider", data.search_provider], ["Search backend in use", data.search_backend],
    ["Fact-check provider", data.factcheck_provider], ["Fact-check backend in use", data.factcheck_backend], ["LLM provider", data.llm_provider], ["ML classifier", data.ml_classifier],
  ] : [];
  return (
    <div className="max-w-xl">
      <h1 className="text-3xl font-medium">Settings</h1>
      <h2 className="mt-6 text-xl font-medium">API configuration status</h2>
      <p className="mt-1 text-sm text-muted">Keys are read by the backend only and are never shown here.</p>
      <p className="mt-3 text-sm text-muted">Fact-check lookup uses Google Fact Check Tools when configured. Otherwise, live mode searches established fact-check publishers through Tavily. Those results help you find reviews; Tavily does not supply a structured rating.</p>
      <p className="mt-3 text-sm text-muted">Optional analyst AI review supports a local OpenAI-compatible model only. Configure <code>LLM_PROVIDER=local</code>, <code>LLM_MODEL</code>, and <code>LLM_BASE_URL</code> in the backend environment. Evidence text stays on the local machine; AI notes do not change verdicts.</p>
      <p className="mt-2 text-sm text-muted">The optional ML classifier requires a compatible local model in <code>ML_MODEL_PATH</code>. Its score is a text triage signal, not a real/fake probability. Both optional components can stay unconfigured while live evidence search works.</p>
      {isError && <p className="mt-4 text-verdict-refuted">The backend is unreachable. Start it with uvicorn app.main:app.</p>}
      <dl className="mt-4 divide-y divide-rule border-y border-rule">
        {rows.map(([k, v]) => (
          <div key={k} className="flex justify-between py-2 text-sm"><dt className="text-muted">{k}</dt><dd className="font-medium">{v}</dd></div>
        ))}
      </dl>
      {data?.database_error && <p className="mt-3 text-sm text-verdict-refuted">Database error type: {data.database_error}</p>}
    </div>
  );
}

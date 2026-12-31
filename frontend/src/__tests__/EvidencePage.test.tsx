import { render, screen, waitFor, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import EvidencePage from "../pages/EvidencePage";
import { formatDate, safeHttpUrl } from "../utils/format";
import demo from "./evidence.demo.fixture.json"; // both fixtures were captured from the real backend
import failed from "./evidence.failed.fixture.json";

function renderPage(payload: unknown, status = 200) {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: status === 200, status, json: async () => payload }));
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={["/evidence/abc"]}>
        <Routes><Route path="/evidence/:claimId" element={<EvidencePage />} /></Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}
afterEach(() => vi.unstubAllGlobals());

describe("EvidencePage", () => {
  it("labels demo data everywhere and never offers a source link for it", async () => {
    renderPage(demo);
    await waitFor(() => expect(screen.getAllByTestId("evidence-card")).toHaveLength(demo.retrieval!.counts.total));
    expect(screen.getByText("DEMO DATA – NOT LIVE EVIDENCE")).toBeInTheDocument();
    expect(screen.getAllByText("DEMO DATA")).toHaveLength(demo.retrieval!.counts.total);
    expect(screen.queryByText("Open source")).not.toBeInTheDocument();
    expect(screen.getAllByText(/inconclusive/).length).toBeGreaterThan(0);
    expect(screen.getByRole("region", { name: "Claim check result" })).toBeInTheDocument();
    expect(screen.getByText("Claim check result: Not enough evidence")).toBeInTheDocument();
    expect(screen.getByText("Possible duplicate")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Fact-checks" })).toBeInTheDocument();
  });

  it("shows an explicit failure state and no evidence when retrieval failed", async () => {
    renderPage(failed);
    expect(await screen.findByText("Evidence retrieval failed.")).toBeInTheDocument();
    expect(screen.getByText("Live evidence retrieval is currently unavailable.")).toBeInTheDocument();
    expect(screen.queryByTestId("evidence-card")).not.toBeInTheDocument();
    expect(screen.queryByText("DEMO DATA – NOT LIVE EVIDENCE")).not.toBeInTheDocument();
  });

  it("invites a first search when none has run", async () => {
    renderPage({ claim_id: "abc", claim_text: "A claim.", run_count: 0, retrieval: null });
    expect(await screen.findByText("No evidence search has been run for this claim yet.")).toBeInTheDocument();
    expect(within(document.body).getByRole("button", { name: "Check this claim against evidence" })).toBeEnabled();
  });
});

describe("format helpers", () => {
  it("only allows http(s) links", () => {
    expect(safeHttpUrl("https://example.com/a")).toBe("https://example.com/a");
    expect(safeHttpUrl("javascript:alert(1)")).toBeNull();
    expect(safeHttpUrl(null)).toBeNull();
  });
  it("formats by precision", () => {
    expect(formatDate({ published_at: "2026-09-29T00:00:00Z", date_precision: "DAY" })).toBe("29 Sept 2026");
    expect(formatDate({ published_at: "2026-09-01T00:00:00Z", date_precision: "MONTH" })).toMatch(/Sep/);
    expect(formatDate({ published_at: null, date_precision: null })).toBeNull();
  });
});

import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import AnalysisResult from "../pages/AnalysisResult";
import fixture from "./analysis.fixture.json"; // captured from the real backend, not hand-written

function renderPage() {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[`/analysis/${fixture.analysis_id}`]}>
        <Routes><Route path="/analysis/:id" element={<AnalysisResult />} /></Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => vi.unstubAllGlobals());

describe("AnalysisResult", () => {
  it("renders the claims and MODEL_NOT_CONFIGURED returned by the backend", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, json: async () => fixture }));
    renderPage();
    await waitFor(() => expect(screen.getAllByTestId("claim-card")).toHaveLength(fixture.claim_count));
    expect(screen.getByText("The project is valued at ₹20,000 crore.")).toBeInTheDocument();
    expect(screen.getByText("MODEL_NOT_CONFIGURED")).toBeInTheDocument();
    expect(screen.getByText(/Claims are extracted but not checked yet/)).toBeInTheDocument();
    expect(screen.getByText(/2 sentences not treated as claims/)).toBeInTheDocument();
  });

  it("shows the backend error instead of inventing a result", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 404, json: async () => ({ detail: "Analysis not found." }) }));
    renderPage();
    expect(await screen.findByRole("alert")).toHaveTextContent("Analysis not found.");
  });
});


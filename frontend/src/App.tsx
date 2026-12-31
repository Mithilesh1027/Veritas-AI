import { Route, Routes } from "react-router-dom";
import { AppLayout } from "./layouts/AppLayout";
import Home from "./pages/Home";
import Analyze from "./pages/Analyze";
import Settings from "./pages/Settings";
import ResponsibleAI from "./pages/ResponsibleAI";
import AnalysisResult from "./pages/AnalysisResult";
import SavedClaims from "./pages/SavedClaims";
import EvidencePage from "./pages/EvidencePage";
import EvidenceIndex from "./pages/EvidenceIndex";
import { AnalystDashboardPage, AlertsPage, ClaimHistoryPage, EvidenceGraphPage,
  MonitoringPage, NarrativesPage, SourceIntelligencePage, VerificationReportPage } from "./pages/Phase5Pages";

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<Home />} />
        <Route path="analyze" element={<Analyze />} />
        <Route path="analysis/:id" element={<AnalysisResult />} />
        <Route path="claims" element={<SavedClaims />} />
        <Route path="evidence" element={<EvidenceIndex />} />
        <Route path="evidence/:claimId" element={<EvidencePage />} />
        <Route path="settings" element={<Settings />} />
        <Route path="responsible-ai" element={<ResponsibleAI />} />
        <Route path="report" element={<VerificationReportPage />} />
        <Route path="graph" element={<EvidenceGraphPage />} />
        <Route path="sources" element={<SourceIntelligencePage />} />
        <Route path="history" element={<ClaimHistoryPage />} />
        <Route path="narratives" element={<NarrativesPage />} />
        <Route path="monitoring" element={<MonitoringPage />} />
        <Route path="alerts" element={<AlertsPage />} />
        <Route path="analyst" element={<AnalystDashboardPage />} />
      </Route>
    </Routes>
  );
}

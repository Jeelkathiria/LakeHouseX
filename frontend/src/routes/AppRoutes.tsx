import { Navigate, Route, Routes } from "react-router-dom";
import { AppLayout } from "@/components/layout/AppLayout";
import { RootLayout } from "@/layouts/RootLayout";
import { AnalyticsPage } from "@/pages/Analytics/AnalyticsPage";
import { DashboardPage } from "@/pages/Dashboard/DashboardPage";
import { DatasetsPage } from "@/pages/Datasets/DatasetsPage";
import { HomePage } from "@/pages/HomePage";
import { IngestionPage } from "@/pages/Ingestion/IngestionPage";
import { LayersPage } from "@/pages/Layers/LayersPage";
import { PipelineDetailPage } from "@/pages/Pipelines/PipelineDetailPage";
import { PipelinesPage } from "@/pages/Pipelines/PipelinesPage";
import { QualityPage } from "@/pages/Quality/QualityPage";
import { RunsPage } from "@/pages/Runs/RunsPage";
import { SettingsPage } from "@/pages/Settings/SettingsPage";
import { SourcesPage } from "@/pages/Sources/SourcesPage";
import { SQLWorkspacePage } from "@/pages/SQLWorkspace/SQLWorkspacePage";

export function AppRoutes() {
  return (
    <Routes>
      {/* Preserved Public Landing Page */}
      <Route element={<RootLayout />}>
        <Route index element={<HomePage />} />
      </Route>

      {/* LakeHouseX Application Routes */}
      <Route path="/app" element={<AppLayout />}>
        <Route index element={<Navigate to="/app/dashboard" replace />} />
        <Route path="dashboard" element={<DashboardPage />} />
        <Route path="sources" element={<SourcesPage />} />
        <Route path="ingestion" element={<IngestionPage />} />
        <Route path="datasets" element={<DatasetsPage />} />
        <Route path="layers" element={<LayersPage />} />
        <Route path="pipelines" element={<PipelinesPage />} />
        <Route path="pipelines/:id" element={<PipelineDetailPage />} />
        <Route path="quality" element={<QualityPage />} />
        <Route path="sql" element={<SQLWorkspacePage />} />
        <Route path="analytics" element={<AnalyticsPage />} />
        <Route path="runs" element={<RunsPage />} />
        <Route path="settings" element={<SettingsPage />} />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

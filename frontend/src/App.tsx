import React from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'

import { AuthProvider, useAuth } from './hooks/useAuth'
import { AppShell } from './layouts/AppShell'
import { AuthPage } from './pages/AuthPage'
import { DefectAnalysisPage } from './pages/DefectAnalysisPage'
import { InspectionDetailPage } from './pages/InspectionDetailPage'
import { InspectionHistoryPage } from './pages/InspectionHistoryPage'
import { MilestonePlaceholderPage } from './pages/MilestonePlaceholderPage'
import { NewInspectionPage } from './pages/NewInspectionPage'
import { OverviewPage } from './pages/OverviewPage'
import { ResetPasswordPage } from './pages/ResetPasswordPage'
import { RunwayMonitoringPage } from './pages/RunwayMonitoringPage'
import { SettingsPage } from './pages/SettingsPage'
import { SeverityDashboardPage } from './pages/SeverityDashboardPage'

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth()

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#070D19] font-mono text-xs text-slate-400">
        Verifying Supabase session...
      </div>
    )
  }

  if (!user) {
    return <Navigate to="/auth" replace />
  }

  return <>{children}</>
}

export function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/auth" element={<AuthPage />} />
          <Route path="/auth/reset-password" element={<ResetPasswordPage />} />
          <Route
            element={
              <ProtectedRoute>
                <AppShell />
              </ProtectedRoute>
            }
          >
            <Route path="/" element={<OverviewPage />} />
            <Route path="/inspections/new" element={<NewInspectionPage />} />
            <Route path="/inspections" element={<InspectionHistoryPage />} />
            <Route path="/inspections/:inspectionId" element={<InspectionDetailPage />} />
            <Route path="/analysis" element={<DefectAnalysisPage />} />
            <Route path="/analysis/:inspectionId" element={<DefectAnalysisPage />} />
            <Route path="/severity" element={<SeverityDashboardPage />} />
            <Route path="/monitoring" element={<RunwayMonitoringPage />} />
            <Route
              path="/comparisons"
              element={
                <MilestonePlaceholderPage
                  title="Historical Inspection Comparison"
                  phase="Phase 8"
                  description="Compare inspections of the same runway section across different dates while accounting for camera perspective, alignment quality, and lighting variation."
                  deliverables={[
                    'ORB / AKAZE + RANSAC homography alignment verification',
                    'Side-by-side baseline vs. current image comparison',
                    'Dimension deltas & recurring defect uncertainty reporting',
                  ]}
                />
              }
            />
            <Route
              path="/reports"
              element={
                <MilestonePlaceholderPage
                  title="Automated PDF Reports"
                  phase="Phase 8"
                  description="Generate aviation-styled inspection PDF reports via Python ReportLab and persist them in private Supabase Storage."
                  deliverables={[
                    'ReportLab PDF builder with original & annotated imagery',
                    'Defect counts, confidence scores, and preliminary severity summary',
                    'Signed URL download archive in inspection-reports bucket',
                  ]}
                />
              }
            />
            <Route path="/settings" element={<SettingsPage />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}

export default App

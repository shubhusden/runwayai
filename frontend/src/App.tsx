import React, { Suspense, lazy } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'

import { AuthProvider, useAuth } from './hooks/useAuth'
import { AppShell } from './layouts/AppShell'

const AuthPage = lazy(() => import('./pages/AuthPage').then((m) => ({ default: m.AuthPage })))
const ComparisonsPage = lazy(() =>
  import('./pages/ComparisonsPage').then((m) => ({ default: m.ComparisonsPage })),
)
const DefectAnalysisPage = lazy(() =>
  import('./pages/DefectAnalysisPage').then((m) => ({ default: m.DefectAnalysisPage })),
)
const InspectionDetailPage = lazy(() =>
  import('./pages/InspectionDetailPage').then((m) => ({ default: m.InspectionDetailPage })),
)
const InspectionHistoryPage = lazy(() =>
  import('./pages/InspectionHistoryPage').then((m) => ({ default: m.InspectionHistoryPage })),
)
const NewInspectionPage = lazy(() =>
  import('./pages/NewInspectionPage').then((m) => ({ default: m.NewInspectionPage })),
)
const OverviewPage = lazy(() =>
  import('./pages/OverviewPage').then((m) => ({ default: m.OverviewPage })),
)
const ReportsPage = lazy(() =>
  import('./pages/ReportsPage').then((m) => ({ default: m.ReportsPage })),
)
const ResetPasswordPage = lazy(() =>
  import('./pages/ResetPasswordPage').then((m) => ({ default: m.ResetPasswordPage })),
)
const RunwayMonitoringPage = lazy(() =>
  import('./pages/RunwayMonitoringPage').then((m) => ({ default: m.RunwayMonitoringPage })),
)
const SettingsPage = lazy(() =>
  import('./pages/SettingsPage').then((m) => ({ default: m.SettingsPage })),
)
const SeverityDashboardPage = lazy(() =>
  import('./pages/SeverityDashboardPage').then((m) => ({ default: m.SeverityDashboardPage })),
)

function RouteFallback() {
  return (
    <div className="flex min-h-[40vh] items-center justify-center font-mono text-xs text-slate-400">
      Loading operations view...
    </div>
  )
}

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
        <Suspense fallback={<RouteFallback />}>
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
              <Route path="/comparisons" element={<ComparisonsPage />} />
              <Route path="/reports" element={<ReportsPage />} />
              <Route path="/settings" element={<SettingsPage />} />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Suspense>
      </BrowserRouter>
    </AuthProvider>
  )
}

export default App

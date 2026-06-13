import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AppShell } from './components/layout/AppShell'
import { ConnectPage } from './pages/ConnectPage'
import { PrivacyPage } from './pages/PrivacyPage'
import { OverviewPage } from './pages/OverviewPage'
import { StepsPage } from './pages/StepsPage'
import { WorkoutsPage } from './pages/WorkoutsPage'
import { SleepPage } from './pages/SleepPage'
import { HeartPage } from './pages/HeartPage'
import { WeightPage } from './pages/WeightPage'
import { SettingsPage } from './pages/SettingsPage'
import { ProfileSettingsPage } from './pages/ProfileSettingsPage'
import { MemoriesPage } from './pages/MemoriesPage'

const qc = new QueryClient({ defaultOptions: { queries: { retry: 1 } } })

export default function App() {
  return (
    <QueryClientProvider client={qc}>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route path="/connect" element={<ConnectPage />} />
          <Route path="/privacy" element={<PrivacyPage />} />
          <Route path="/dashboard" element={<AppShell />}>
            <Route index element={<OverviewPage />} />
            <Route path="steps" element={<StepsPage />} />
            <Route path="workouts" element={<WorkoutsPage />} />
            <Route path="sleep" element={<SleepPage />} />
            <Route path="heart" element={<HeartPage />} />
            <Route path="weight" element={<WeightPage />} />
            <Route path="settings" element={<SettingsPage />} />
            <Route path="profile" element={<ProfileSettingsPage />} />
            <Route path="memories" element={<MemoriesPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  )
}

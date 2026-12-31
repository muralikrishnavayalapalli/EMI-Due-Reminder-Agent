import { Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/layout/app-shell'
import { DemoPage } from './features/call/demo-page'
import { DashboardPage } from './features/dashboard/dashboard-page'
import { HistoryPage } from './features/history/history-page'
import { HomePage } from './features/home/home-page'

export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<HomePage />} />
        <Route path="demo" element={<DemoPage />} />
        <Route path="dashboard" element={<DashboardPage />} />
        <Route path="calls/:callId?" element={<HistoryPage />} />
      </Route>
      <Route path="simulator" element={<Navigate replace to="/demo" />} />
      <Route path="*" element={<Navigate replace to="/" />} />
    </Routes>
  )
}

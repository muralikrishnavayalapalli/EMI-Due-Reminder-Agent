import { Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/layout/app-shell'
import { HomePage } from './features/home/home-page'
import { SimulatorPage } from './features/simulator/simulator-page'

export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<HomePage />} />
        <Route path="demo" element={<SimulatorPage />} />
      </Route>
      <Route path="simulator" element={<Navigate replace to="/demo" />} />
      <Route path="*" element={<Navigate replace to="/" />} />
    </Routes>
  )
}

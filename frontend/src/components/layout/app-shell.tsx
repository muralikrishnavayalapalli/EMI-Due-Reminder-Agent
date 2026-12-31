import { ChartColumn, History, Mic } from 'lucide-react'
import { useEffect } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { Logo } from '@/components/shared/logo'
import { useHealth } from '@/lib/use-health'

const REPOSITORY = 'https://github.com/muralikrishnavayalapalli/EMI-Due-Reminder-Agent'
const API_DOCS = 'https://emi-due-reminder-api.onrender.com/docs'

export function AppShell() {
  const { pathname } = useLocation()
  useHealth()

  useEffect(() => {
    window.scrollTo(0, 0)
  }, [pathname])

  return (
    <div className="app">
      <a className="skip-link" href="#content">
        Skip to the content
      </a>
      <header className="site-header">
        <div className="wrap">
          <Link className="brand" to="/">
            <Logo />
            <span>EMI Due Reminder Agent</span>
          </Link>
          <nav aria-label="Main">
            <NavLink className="nav-link" to="/" end>
              Home
            </NavLink>
            <NavLink className="nav-link" to="/dashboard" aria-label="Dashboard">
              <ChartColumn className="nav-icon" size={21} aria-hidden="true" />
              <span className="nav-text">Dashboard</span>
            </NavLink>
            <NavLink className="nav-link" to="/calls" aria-label="Call history">
              <History className="nav-icon" size={21} aria-hidden="true" />
              <span className="nav-text">Call history</span>
            </NavLink>
            <NavLink className="nav-link nav-call" to="/demo">
              <Mic size={19} aria-hidden="true" />
              Demo call
            </NavLink>
          </nav>
        </div>
      </header>
      <main id="content" tabIndex={-1}>
        <Outlet />
      </main>
      <footer className="site-footer wrap">
        <p>A portfolio demo with invented customers. No real phone calls are made.</p>
        <p className="footer-links">
          <a href={REPOSITORY}>Code on GitHub</a>
          <a href={API_DOCS}>API docs</a>
        </p>
      </footer>
    </div>
  )
}

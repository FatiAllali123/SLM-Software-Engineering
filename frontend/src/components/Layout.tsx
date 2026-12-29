import { NavLink, Outlet } from 'react-router-dom'
import { IS_DEMO } from '../config'

const NAV_ITEMS = [
  { to: '/', label: 'Tableau de bord', end: true },
  { to: '/nouvelle-analyse', label: 'Nouvelle analyse' },
  { to: '/resultats', label: 'Résultats' },
  { to: '/devops', label: 'DevOps' },
  { to: '/execution', label: 'Exécution' },
  { to: '/supervision', label: 'Supervision' },
]

export function Layout() {
  return (
    <>
      <header className="topbar">
        <NavLink to="/" className="brand">
          <span className="brand-dot" aria-hidden="true" />
          Assistant
        </NavLink>
        <nav className="nav">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
        {IS_DEMO && <span className="demo-pill">Mode démonstration</span>}
      </header>
      <Outlet />
    </>
  )
}

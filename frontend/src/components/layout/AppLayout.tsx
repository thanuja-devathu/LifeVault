import { Link, NavLink, Outlet, useMatch } from 'react-router-dom'
import { useDashboardSummary } from '../../hooks/queries'
import { formatBytes } from '../../utils/format'
import { Icon } from './Icon'
import type { IconName } from './Icon'
import s from './layout.module.css'

const NAV_ITEMS: { to: string; label: string; icon: IconName; end?: boolean }[] = [
  { to: '/', label: 'Home', icon: 'home', end: true },
  { to: '/search', label: 'Search', icon: 'search' },
  { to: '/files', label: 'My Files', icon: 'files' },
  { to: '/collections', label: 'Collections', icon: 'collections' },
  { to: '/analytics', label: 'Analytics', icon: 'analytics' },
  { to: '/settings', label: 'Settings', icon: 'settings' },
]

function StorageMeter() {
  const { data: dashboardSummary } = useDashboardSummary()
  if (!dashboardSummary)
    return (
      <Link to="/settings/storage" className={s.storage} aria-label="Open storage settings">
        Storage —
      </Link>
    )
  const budget = dashboardSummary.storage_budget_bytes
  const used = dashboardSummary.storage_used_bytes
  return (
    <Link to="/settings/storage" className={s.storage} aria-label="Open storage settings">
      <div>Storage</div>
      <div
        className={s.bar}
        role="progressbar"
        aria-label="Storage used"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={budget ? Math.min(100, Math.round((used / budget) * 100)) : undefined}
      >
        {budget ? (
          <div
            className={s.barFill}
            style={{ width: `${Math.min(100, (used / budget) * 100)}%` }}
          />
        ) : null}
      </div>
      <div style={{ marginTop: 6 }}>
        {formatBytes(used)}
        {budget ? ` / ${formatBytes(budget)}` : ' used'}
      </div>
    </Link>
  )
}

export function AppLayout() {
  const isDocumentViewer = useMatch('/documents/:id') !== null

  return (
    <div className={isDocumentViewer ? `${s.shell} ${s.viewerShell}` : s.shell}>
      <aside className={s.sidebar}>
        <div className={s.brand}>
          <Icon name="files" size={24} />
          LifeVault
        </div>
        <nav className={s.nav} aria-label="Main">
          {NAV_ITEMS.map((navItem) => (
            <NavLink
              key={navItem.to}
              to={navItem.to}
              end={navItem.end}
              className={({ isActive }) => `${s.navLink} ${isActive ? s.navLinkActive : ''}`}
            >
              <Icon name={navItem.icon} />
              {navItem.label}
            </NavLink>
          ))}
        </nav>
        <StorageMeter />
      </aside>
      <main className={s.main}>
        <div className={s.content}>
          <Outlet />
        </div>
      </main>
    </div>
  )
}

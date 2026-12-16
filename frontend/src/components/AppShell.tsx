import {
  ArrowRightLeft,
  FlaskConical,
  Atom,
  LayoutList,
  LogOut,
  MapPinned,
  PackagePlus,
  PackageSearch,
  ShieldCheck,
  UsersRound,
} from 'lucide-react'
import { NavLink, Outlet } from 'react-router-dom'
import { useAuth } from '../auth/context'
import {
  isAdminRole,
  isSuperuserRole,
} from '../auth/roles'

const navItems = [
  {
    to: '/compounds',
    label: 'Compounds',
    icon: FlaskConical,
    adminOnly: false,
  },
  {
    to: '/structure-editor',
    label: 'Structure search',
    icon: Atom,
    adminOnly: false,
  },
  {
    to: '/bottles',
    label: 'All bottles',
    icon: PackageSearch,
    adminOnly: false,
  },
  {
    to: '/locations',
    label: 'Locations',
    icon: MapPinned,
    adminOnly: false,
  },
  {
    to: '/check-in-out',
    label: 'Check-in / Check-out',
    icon: ArrowRightLeft,
    adminOnly: true,
  },
  {
    to: '/operations',
    label: 'Operations',
    icon: PackagePlus,
    adminOnly: true,
  },
  {
    to: '/users',
    label: 'User management',
    icon: UsersRound,
    superuserOnly: true,
  },
  {
    to: '/quality',
    label: 'Data quality',
    icon: ShieldCheck,
    adminOnly: false,
  },
]

export function AppShell() {
  const { principal, signOut } = useAuth()

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar__brand">
          <div className="brand-mark">
            <FlaskConical size={23} aria-hidden="true" />
          </div>
          <div>
            <strong>CIMS</strong>
            <span>Chemical inventory</span>
          </div>
        </div>

        <div className="sidebar__section-label">Inventory</div>
        <nav className="sidebar__nav">
          {navItems
            .filter(
              (item) =>
                (!item.adminOnly && !item.superuserOnly) ||
                (item.adminOnly && isAdminRole(principal?.role)) ||
                (item.superuserOnly &&
                  isSuperuserRole(principal?.role)),
            )
            .map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                className={({ isActive }) =>
                  `nav-item ${isActive ? 'nav-item--active' : ''}`
                }
              >
                <Icon size={19} aria-hidden="true" />
                <span>{label}</span>
              </NavLink>
            ))}
        </nav>

        <div className="sidebar__footer">
          <div className="principal-card">
            <div className="principal-avatar">
              {principal?.user_code.slice(0, 1).toUpperCase()}
            </div>
            <div className="principal-card__text">
              <strong>{principal?.user_code}</strong>
              <span>
                {principal?.role === 'SUPERUSER'
                  ? 'Superuser'
                  : isAdminRole(principal?.role)
                    ? 'Administrator'
                    : 'Reader'}
              </span>
            </div>
          </div>
          <button className="sign-out-button" onClick={signOut}>
            <LogOut size={17} aria-hidden="true" />
            Sign out
          </button>
        </div>
      </aside>
      <div className="app-content">
        <div className="environment-bar">
          <LayoutList size={15} aria-hidden="true" />
          CBCS inventory workspace
        </div>
        <main className="main-content">
          <Outlet />
        </main>
      </div>
    </div>
  )
}

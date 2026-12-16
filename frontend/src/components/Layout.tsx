import { NavLink, Outlet } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'

export default function Layout() {
  const { user, logout } = useAuth()

  const link = ({ isActive }: { isActive: boolean }) => `nav-link${isActive ? ' active' : ''}`

  return (
    <div className="shell">
      <nav className="sidebar">
        <div className="auth-brand">
          <div className="logo">N</div>
          <strong>AI Nexus</strong>
        </div>
        <NavLink to="/chat" className={link}>Chat</NavLink>
        <NavLink to="/documents" className={link}>Documents</NavLink>
        <NavLink to="/settings" className={link}>Settings</NavLink>
        {user?.role === 'admin' && <NavLink to="/admin" className={link}>Admin</NavLink>}
        <div className="sidebar-footer stack" style={{ gap: 8 }}>
          <div>
            <div style={{ fontWeight: 500 }}>{user?.name}</div>
            <div className="muted" style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{user?.email}</div>
          </div>
          <button className="btn btn-sm" onClick={() => void logout()}>Sign out</button>
        </div>
      </nav>
      <main className="main">
        <Outlet />
      </main>
    </div>
  )
}

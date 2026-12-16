import { useCallback, useEffect, useState } from 'react'
import { api, errorMessage } from '../api/client'
import type { User } from '../api/types'
import { useAuth } from '../auth/AuthContext'

const PAGE_SIZE = 20

export default function AdminPage() {
  const { user: me } = useAuth()
  const [users, setUsers] = useState<User[]>([])
  const [offset, setOffset] = useState(0)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setUsers(await api<User[]>('/admin/users', { query: { limit: PAGE_SIZE, offset } }))
  }, [offset])

  useEffect(() => {
    load().catch((err) => setError(errorMessage(err)))
  }, [load])

  const setActive = async (user: User, isActive: boolean) => {
    if (!isActive && !window.confirm(`Suspend ${user.email}? They will be signed out everywhere.`)) return
    setError(null)
    try {
      await api(`/admin/users/${user.id}/status`, { method: 'PATCH', body: { is_active: isActive } })
      await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  return (
    <div className="page">
      <div className="page-header">
        <h1>Users</h1>
        <p className="muted">Review accounts and suspend access.</p>
      </div>
      {error && <div className="alert alert-error" style={{ marginBottom: 12 }}>{error}</div>}
      <div className="card">
        <table>
          <thead>
            <tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Joined</th><th /></tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id}>
                <td>{u.name}</td>
                <td>{u.email}</td>
                <td><span className="badge">{u.role}</span></td>
                <td><span className={`badge ${u.is_active ? 'badge-ok' : 'badge-off'}`}>{u.is_active ? 'Active' : 'Suspended'}</span></td>
                <td className="muted">{new Date(u.created_at).toLocaleDateString()}</td>
                <td style={{ textAlign: 'right' }}>
                  {u.id !== me?.id && u.role !== 'admin' && (
                    u.is_active
                      ? <button className="btn btn-sm btn-danger" onClick={() => void setActive(u, false)}>Suspend</button>
                      : <button className="btn btn-sm" onClick={() => void setActive(u, true)}>Reactivate</button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="row-between" style={{ marginTop: 12 }}>
          <button className="btn btn-sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>Previous</button>
          <span className="hint">Showing {users.length === 0 ? 0 : offset + 1}–{offset + users.length}</span>
          <button className="btn btn-sm" disabled={users.length < PAGE_SIZE} onClick={() => setOffset(offset + PAGE_SIZE)}>Next</button>
        </div>
      </div>
    </div>
  )
}

import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { api, errorMessage } from '../api/client'
import type { ApiKey, ApiKeyCreated, OAuthConnection, UsageSummary } from '../api/types'
import { useAuth } from '../auth/AuthContext'
import { startOAuth, useOAuthProviders } from '../components/OAuthButtons'

export default function SettingsPage() {
  return (
    <div className="page">
      <div className="page-header">
        <h1>Settings</h1>
        <p className="muted">Profile, security, API keys and usage.</p>
      </div>
      <Profile />
      <Password />
      <Usage />
      <ApiKeys />
      <Connections />
      <Sessions />
    </div>
  )
}

function Profile() {
  const { user, reloadUser } = useAuth()
  const [name, setName] = useState(user?.name ?? '')
  const [status, setStatus] = useState<{ ok: boolean; text: string } | null>(null)

  const save = async (event: FormEvent) => {
    event.preventDefault()
    try {
      await api('/users/me', { method: 'PATCH', body: { name } })
      await reloadUser()
      setStatus({ ok: true, text: 'Profile updated.' })
    } catch (err) {
      setStatus({ ok: false, text: errorMessage(err) })
    }
  }

  return (
    <form className="card stack" onSubmit={save}>
      <h2>Profile</h2>
      {status && <div className={`alert ${status.ok ? 'alert-success' : 'alert-error'}`}>{status.text}</div>}
      <div className="field">
        <label>Email</label>
        <div className="row">
          <span>{user?.email}</span>
          <span className="badge">{user?.role}</span>
        </div>
      </div>
      <div className="field">
        <label htmlFor="profile-name">Name</label>
        <input id="profile-name" className="input" required minLength={2} maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <div><button className="btn btn-primary">Save</button></div>
    </form>
  )
}

function Password() {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [error, setError] = useState<string | null>(null)

  const save = async (event: FormEvent) => {
    event.preventDefault()
    setError(null)
    try {
      await api('/users/me/password', {
        method: 'POST',
        body: { current_password: current || null, new_password: next },
      })
      // The server logs out every session after a password change.
      window.location.assign('/login')
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  return (
    <form className="card stack" onSubmit={save}>
      <h2>Password</h2>
      <p className="hint">Changing your password signs you out on every device. Accounts created with GitHub or Google can leave the current password empty to set one.</p>
      {error && <div className="alert alert-error">{error}</div>}
      <div className="field">
        <label htmlFor="pw-current">Current password</label>
        <input id="pw-current" className="input" type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />
      </div>
      <div className="field">
        <label htmlFor="pw-new">New password</label>
        <input id="pw-new" className="input" type="password" autoComplete="new-password" required minLength={8} maxLength={128} value={next} onChange={(e) => setNext(e.target.value)} />
      </div>
      <div><button className="btn btn-primary">Change password</button></div>
    </form>
  )
}

function Usage() {
  const [usage, setUsage] = useState<UsageSummary | null>(null)

  useEffect(() => {
    api<UsageSummary>('/users/me/usage').then(setUsage).catch(() => setUsage(null))
  }, [])

  const stats: [string, number][] = usage
    ? [
        ['AI requests', usage.total_requests],
        ['Failed', usage.failed_requests],
        ['Input tokens', usage.input_tokens],
        ['Output tokens', usage.output_tokens],
      ]
    : []

  return (
    <div className="card stack">
      <h2>Usage</h2>
      {usage ? (
        <div className="stats">
          {stats.map(([label, value]) => (
            <div key={label} className="stat">
              <div className="stat-value">{value.toLocaleString()}</div>
              <div className="stat-label">{label}</div>
            </div>
          ))}
        </div>
      ) : (
        <p className="muted">Loading…</p>
      )}
    </div>
  )
}

function ApiKeys() {
  const [keys, setKeys] = useState<ApiKey[]>([])
  const [name, setName] = useState('')
  const [days, setDays] = useState('')
  const [created, setCreated] = useState<ApiKeyCreated | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => setKeys(await api<ApiKey[]>('/api-keys')), [])

  useEffect(() => {
    load().catch((err) => setError(errorMessage(err)))
  }, [load])

  const create = async (event: FormEvent) => {
    event.preventDefault()
    setError(null)
    try {
      const key = await api<ApiKeyCreated>('/api-keys', {
        method: 'POST',
        body: { name, expires_in_days: days ? Number(days) : null },
      })
      setCreated(key)
      setName('')
      setDays('')
      await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const revoke = async (key: ApiKey) => {
    if (!window.confirm(`Revoke "${key.name}"? Apps using it will stop working.`)) return
    try {
      await api(`/api-keys/${key.id}`, { method: 'DELETE' })
      await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  return (
    <div className="card stack">
      <h2>API keys</h2>
      <p className="hint">Use a key in scripts with the <code>X-API-Key</code> header. Keys can chat and search, but cannot change your account.</p>
      {error && <div className="alert alert-error">{error}</div>}
      {created && (
        <div className="alert alert-success stack" style={{ gap: 6 }}>
          <span>Copy this key now. It will not be shown again.</span>
          <div className="secret">{created.api_key}</div>
          <div><button className="btn btn-sm" onClick={() => void navigator.clipboard.writeText(created.api_key)}>Copy</button></div>
        </div>
      )}
      <form className="row" onSubmit={create}>
        <input className="input" placeholder="Key name, e.g. CI script" required maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
        <select className="input" style={{ width: 150 }} value={days} onChange={(e) => setDays(e.target.value)}>
          <option value="">No expiry</option>
          <option value="30">30 days</option>
          <option value="90">90 days</option>
          <option value="365">1 year</option>
        </select>
        <button className="btn btn-primary">Create</button>
      </form>
      {keys.length > 0 && (
        <table>
          <thead>
            <tr><th>Name</th><th>Key</th><th>Status</th><th>Last used</th><th /></tr>
          </thead>
          <tbody>
            {keys.map((k) => (
              <tr key={k.id}>
                <td>{k.name}</td>
                <td><code>{k.key_prefix}…</code></td>
                <td><span className={`badge ${k.is_active ? 'badge-ok' : 'badge-off'}`}>{k.is_active ? 'Active' : 'Revoked'}</span></td>
                <td className="muted">{k.last_used_at ? new Date(k.last_used_at).toLocaleString() : 'Never'}</td>
                <td style={{ textAlign: 'right' }}>
                  {k.is_active && <button className="btn btn-sm btn-danger" onClick={() => void revoke(k)}>Revoke</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}

function Connections() {
  const providers = useOAuthProviders()
  const [connections, setConnections] = useState<OAuthConnection[]>([])
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => setConnections(await api<OAuthConnection[]>('/users/me/oauth')), [])

  useEffect(() => {
    load().catch((err) => setError(errorMessage(err)))
  }, [load])

  const link = async (provider: string) => {
    try {
      await startOAuth(provider, true)
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const unlink = async (provider: string) => {
    try {
      await api(`/users/me/oauth/${provider}`, { method: 'DELETE' })
      await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  return (
    <div className="card stack">
      <h2>Connected accounts</h2>
      {error && <div className="alert alert-error">{error}</div>}
      {providers.length === 0 && connections.length === 0 && (
        <p className="hint">GitHub and Google sign-in are not configured on this server.</p>
      )}
      {[...new Set([...providers, ...connections.map((c) => c.provider)])].map((provider) => {
        const connection = connections.find((c) => c.provider === provider)
        return (
          <div key={provider} className="row-between">
            <div>
              <strong style={{ textTransform: 'capitalize' }}>{provider}</strong>
              <div className="hint">{connection ? `Connected ${new Date(connection.created_at).toLocaleDateString()}` : 'Not connected'}</div>
            </div>
            {connection ? (
              <button className="btn btn-sm btn-danger" onClick={() => void unlink(provider)}>Disconnect</button>
            ) : (
              <button className="btn btn-sm" onClick={() => void link(provider)}>Connect</button>
            )}
          </div>
        )
      })}
    </div>
  )
}

function Sessions() {
  const { logoutAll } = useAuth()

  return (
    <div className="card row-between">
      <div>
        <h2>Sessions</h2>
        <p className="hint">Sign out of AI Nexus on every device, including this one.</p>
      </div>
      <button className="btn btn-danger" onClick={() => void logoutAll()}>Sign out everywhere</button>
    </div>
  )
}

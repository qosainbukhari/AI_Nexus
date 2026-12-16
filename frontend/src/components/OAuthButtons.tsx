import { useState } from 'react'
import { api, errorMessage } from '../api/client'

const PROVIDERS = [
  { id: 'github', label: 'GitHub' },
  { id: 'google', label: 'Google' },
]

export async function startOAuth(provider: string, link = false) {
  const { authorization_url } = await api<{ authorization_url: string }>(
    `/auth/oauth/${provider}/${link ? 'link' : 'authorize'}`,
    { method: link ? 'POST' : 'GET', auth: link },
  )
  sessionStorage.setItem('oauth_return', link ? '/settings' : '/chat')
  window.location.assign(authorization_url)
}

export default function OAuthButtons({ onError }: { onError: (message: string) => void }) {
  const [busy, setBusy] = useState<string | null>(null)

  const start = async (provider: string) => {
    setBusy(provider)
    try {
      await startOAuth(provider)
    } catch (error) {
      onError(errorMessage(error))
      setBusy(null)
    }
  }

  return (
    <div className="stack" style={{ gap: 8 }}>
      {PROVIDERS.map((p) => (
        <button key={p.id} className="btn btn-block" disabled={busy !== null} onClick={() => void start(p.id)}>
          {busy === p.id ? 'Redirecting…' : `Continue with ${p.label}`}
        </button>
      ))}
    </div>
  )
}

import { useEffect, useState } from 'react'
import { api, errorMessage } from '../api/client'

const LABELS: Record<string, string> = { github: 'GitHub', google: 'Google' }

export async function startOAuth(provider: string, link = false) {
  const { authorization_url } = await api<{ authorization_url: string }>(
    `/auth/oauth/${provider}/${link ? 'link' : 'authorize'}`,
    { method: link ? 'POST' : 'GET', auth: link },
  )
  sessionStorage.setItem('oauth_return', link ? '/settings' : '/chat')
  window.location.assign(authorization_url)
}

/** Providers configured on the server; empty while loading or on error. */
export function useOAuthProviders(): string[] {
  const [providers, setProviders] = useState<string[]>([])

  useEffect(() => {
    api<string[]>('/auth/oauth/providers', { auth: false })
      .then(setProviders)
      .catch(() => setProviders([]))
  }, [])

  return providers
}

export default function OAuthButtons({ onError }: { onError: (message: string) => void }) {
  const providers = useOAuthProviders()
  const [busy, setBusy] = useState<string | null>(null)

  if (providers.length === 0) return null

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
    <>
      <div className="divider">or</div>
      <div className="stack" style={{ gap: 8 }}>
        {providers.map((id) => (
          <button key={id} className="btn btn-block" disabled={busy !== null} onClick={() => void start(id)}>
            {busy === id ? 'Redirecting…' : `Continue with ${LABELS[id] ?? id}`}
          </button>
        ))}
      </div>
    </>
  )
}

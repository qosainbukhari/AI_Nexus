import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, errorMessage } from '../api/client'
import type { TokenPair } from '../api/types'
import { useAuth } from '../auth/AuthContext'

export default function OAuthCallbackPage() {
  const { provider } = useParams()
  const [params] = useSearchParams()
  const { completeLogin } = useAuth()
  const navigate = useNavigate()
  const [error, setError] = useState<string | null>(null)
  // The OAuth state is single-use: never send it twice (StrictMode runs
  // effects twice in development).
  const started = useRef(false)

  useEffect(() => {
    if (started.current) return
    started.current = true

    const code = params.get('code')
    const state = params.get('state')
    if (!code || !state) {
      setError(params.get('error_description') ?? 'Sign-in was cancelled.')
      return
    }

    api<TokenPair>(`/auth/oauth/${provider}/callback`, { query: { code, state }, auth: false })
      .then(completeLogin)
      .then(() => {
        const target = sessionStorage.getItem('oauth_return') ?? '/chat'
        sessionStorage.removeItem('oauth_return')
        navigate(target, { replace: true })
      })
      .catch((err) => setError(errorMessage(err)))
  }, [params, provider, completeLogin, navigate])

  return (
    <div className="auth-page">
      <div className="auth-box card stack">
        {error ? (
          <>
            <div className="alert alert-error">{error}</div>
            <Link to="/login">Back to sign in</Link>
          </>
        ) : (
          <p className="muted">Completing sign-in…</p>
        )}
      </div>
    </div>
  )
}

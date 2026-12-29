import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'

import { AuthShell } from '@/auth/AuthShell'
import { supabase } from '@/lib/supabase'

export function AuthCallbackPage() {
  const location = useLocation()
  const navigate = useNavigate()
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let mounted = true

    async function completeVerification() {
      const query = new URLSearchParams(location.search)
      const fragment = new URLSearchParams(location.hash.replace(/^#/, ''))
      const callbackError =
        query.get('error_description') ?? fragment.get('error_description') ?? null

      if (callbackError) {
        setError(callbackError)
        return
      }

      const { data, error: sessionError } = await supabase.auth.getSession()
      if (!mounted) return

      if (sessionError || !data.session) {
        setError('This verification link is invalid or expired. Sign in or request another email.')
        return
      }

      navigate('/chats', { replace: true })
    }

    void completeVerification().catch(() => {
      if (mounted) setError('We could not verify this link. Please request another email.')
    })

    return () => {
      mounted = false
    }
  }, [location.hash, location.search, navigate])

  return (
    <AuthShell
      title={error ? 'Verification failed' : 'Verifying your email'}
      description={
        error
          ? 'The confirmation link may have expired.'
          : 'Please wait while we finish setting up your account.'
      }
    >
      {error ? (
        <div className="space-y-4">
          <p className="text-sm text-destructive" role="alert">
            {error}
          </p>
          <Link className="text-sm underline underline-offset-4" to="/signup">
            Return to sign up
          </Link>
        </div>
      ) : (
        <p className="text-sm text-muted-foreground" role="status">
          Confirming your account…
        </p>
      )}
    </AuthShell>
  )
}

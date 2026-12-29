import { useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { useAuth } from '@/auth/useAuth'
import { Button } from '@/components/ui/button'
import { auth } from '@/lib/auth'

export function ChatPage() {
  const navigate = useNavigate()
  const { session } = useAuth()
  const [error, setError] = useState<string | null>(null)
  const [isSigningOut, setIsSigningOut] = useState(false)

  async function signOut() {
    setError(null)
    setIsSigningOut(true)
    const { error: signOutError } = await auth.signOut()
    setIsSigningOut(false)

    if (signOutError) {
      setError(signOutError.message)
      return
    }

    navigate('/login', { replace: true })
  }

  return (
    <main className="min-h-svh bg-background">
      <header className="flex h-16 items-center justify-between border-b px-5 sm:px-8">
        <p className="font-semibold">Document Copilot</p>
        <div className="flex items-center gap-3">
          <span className="hidden text-sm text-muted-foreground sm:inline">
            {session?.user.email}
          </span>
          <Button variant="outline" size="sm" onClick={signOut} disabled={isSigningOut}>
            {isSigningOut ? 'Signing out…' : 'Sign out'}
          </Button>
        </div>
      </header>

      <section className="mx-auto flex min-h-[calc(100svh-4rem)] max-w-3xl flex-col items-center justify-center px-5 text-center">
        <p className="mb-3 text-sm font-medium text-muted-foreground">Your research workspace</p>
        <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">
          What would you like to learn from your filings?
        </h1>
        <p className="mt-4 max-w-xl text-muted-foreground">
          Your verified account is ready for your filing research workspace.
        </p>
        {error ? (
          <p className="mt-5 text-sm text-destructive" role="alert">
            {error}
          </p>
        ) : null}
      </section>
    </main>
  )
}

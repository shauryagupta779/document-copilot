import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'

import { AuthShell } from '@/auth/AuthShell'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { auth } from '@/lib/auth'

export function LoginPage() {
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setIsSubmitting(true)

    try {
      const { error: signInError } = await auth.signInWithEmail(email, password)

      if (signInError) {
        setError(signInError.message)
        return
      }

      navigate('/chats', { replace: true })
    } catch {
      setError('Sign in is unavailable right now. Please try again.')
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <AuthShell title="Sign in" description="Sign in with your email and password.">
      <form className="space-y-4" onSubmit={handleSubmit}>
        <div className="space-y-2">
          <Label htmlFor="email">Email</Label>
          <Input
            id="email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            placeholder="analyst@company.com"
            className="h-11 rounded-xl bg-slate-50/70 px-3"
          />
        </div>

        <div className="space-y-2">
          <Label htmlFor="password">Password</Label>
          <Input
            id="password"
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            className="h-11 rounded-xl bg-slate-50/70 px-3"
          />
        </div>

        {error ? (
          <p className="rounded-xl border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-800" role="alert">
            {error}
          </p>
        ) : null}

        <Button className="mt-2 h-11 w-full rounded-xl bg-blue-700 hover:bg-blue-800" type="submit" disabled={isSubmitting}>
          {isSubmitting ? 'Signing in…' : 'Sign in'}
        </Button>
      </form>

      <p className="mt-4 text-center text-sm text-muted-foreground">
        Access is limited to analyst accounts approved by your administrator.
      </p>
    </AuthShell>
  )
}

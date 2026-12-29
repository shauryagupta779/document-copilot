import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { AuthShell } from '@/auth/AuthShell'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { auth } from '@/lib/auth'

export function SignUpPage() {
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [verificationEmail, setVerificationEmail] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [isResending, setIsResending] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setMessage(null)

    if (password !== confirmPassword) {
      setError('Passwords do not match.')
      return
    }

    setIsSubmitting(true)
    try {
      const { data, error: signUpError } = await auth.signUpWithEmail(email, password)

      if (signUpError) {
        setError(signUpError.message)
        return
      }

      if (data.session) {
        navigate('/chats', { replace: true })
        return
      }

      setVerificationEmail(email.trim())
      setMessage('Check your inbox and confirm your email before signing in.')
    } catch {
      setError('Account creation is unavailable right now. Please try again.')
    } finally {
      setIsSubmitting(false)
    }
  }

  async function resendVerificationEmail() {
    if (!verificationEmail) return

    setError(null)
    setMessage(null)
    setIsResending(true)
    try {
      const { error: resendError } = await auth.resendSignupEmail(verificationEmail)

      if (resendError) {
        setError(resendError.message)
      } else {
        setMessage('A new confirmation email has been sent.')
      }
    } catch {
      setError('We could not resend the email right now. Please try again.')
    } finally {
      setIsResending(false)
    }
  }

  return (
    <AuthShell title="Create account" description="Use your work email to join Document Copilot.">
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
            placeholder="you@driftwood.com"
          />
        </div>

        <div className="space-y-2">
          <Label htmlFor="password">Password</Label>
          <Input
            id="password"
            type="password"
            autoComplete="new-password"
            minLength={6}
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </div>

        <div className="space-y-2">
          <Label htmlFor="confirm-password">Confirm password</Label>
          <Input
            id="confirm-password"
            type="password"
            autoComplete="new-password"
            minLength={6}
            required
            value={confirmPassword}
            onChange={(event) => setConfirmPassword(event.target.value)}
          />
        </div>

        {error ? (
          <p className="text-sm text-destructive" role="alert">
            {error}
          </p>
        ) : null}
        {message ? (
          <p className="text-sm text-muted-foreground" role="status">
            {message}
          </p>
        ) : null}

        <Button className="w-full" type="submit" disabled={isSubmitting}>
          {isSubmitting ? 'Creating account…' : 'Create account'}
        </Button>
      </form>

      {verificationEmail ? (
        <Button
          className="mt-3 w-full"
          type="button"
          variant="outline"
          disabled={isResending}
          onClick={resendVerificationEmail}
        >
          {isResending ? 'Sending…' : 'Resend confirmation email'}
        </Button>
      ) : null}

      <p className="mt-4 text-center text-sm text-muted-foreground">
        Already have an account?{' '}
        <Link className="text-foreground underline-offset-4 hover:underline" to="/login">
          Sign in
        </Link>
      </p>
    </AuthShell>
  )
}

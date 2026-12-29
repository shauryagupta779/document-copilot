import { supabase } from '@/lib/supabase'

function verificationRedirectUrl(): string {
  return `${window.location.origin}/auth/callback`
}

export const auth = {
  signInWithEmail: (email: string, password: string) =>
    supabase.auth.signInWithPassword({ email: email.trim(), password }),

  signUpWithEmail: (email: string, password: string) =>
    supabase.auth.signUp({
      email: email.trim(),
      password,
      options: { emailRedirectTo: verificationRedirectUrl() },
    }),

  resendSignupEmail: (email: string) =>
    supabase.auth.resend({
      type: 'signup',
      email: email.trim(),
      options: { emailRedirectTo: verificationRedirectUrl() },
    }),

  signOut: () => supabase.auth.signOut(),
}

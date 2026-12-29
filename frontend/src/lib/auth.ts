import { supabase } from '@/lib/supabase'

export const auth = {
  signInWithEmail: (email: string, password: string) =>
    supabase.auth.signInWithPassword({ email: email.trim(), password }),
  signOut: () => supabase.auth.signOut(),
}

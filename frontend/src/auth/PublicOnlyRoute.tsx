import { Navigate, Outlet } from 'react-router-dom'

import { useAuth } from '@/auth/useAuth'

export function PublicOnlyRoute() {
  const { loading, session } = useAuth()

  if (loading) {
    return <p className="p-8 text-center text-muted-foreground">Loading your account…</p>
  }

  return session ? <Navigate to="/chats" replace /> : <Outlet />
}

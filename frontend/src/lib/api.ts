import { request, type RequestOptions } from '@/lib/http'
import { supabase } from '@/lib/supabase'

type ReadOptions = Omit<RequestOptions, 'accessToken' | 'body' | 'method'>
type WriteOptions = Omit<RequestOptions, 'accessToken' | 'body' | 'method'>

async function withAuth<T>(path: string, options: RequestOptions): Promise<T> {
  const { data } = await supabase.auth.getSession()
  return request<T>(path, { ...options, accessToken: data.session?.access_token })
}

export const api = {
  get: <T>(path: string, options?: ReadOptions) =>
    withAuth<T>(path, { ...options, method: 'GET' }),

  post: <T>(path: string, body?: unknown, options?: WriteOptions) =>
    withAuth<T>(path, { ...options, body, method: 'POST' }),

  put: <T>(path: string, body?: unknown, options?: WriteOptions) =>
    withAuth<T>(path, { ...options, body, method: 'PUT' }),

  patch: <T>(path: string, body?: unknown, options?: WriteOptions) =>
    withAuth<T>(path, { ...options, body, method: 'PATCH' }),

  delete: <T>(path: string, options?: ReadOptions) =>
    withAuth<T>(path, { ...options, method: 'DELETE' }),
}

import { request, requestStream, type RequestOptions } from '@/lib/http'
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

  stream: async function* <T>(path: string, body?: unknown): AsyncGenerator<T> {
    const { data } = await supabase.auth.getSession()
    const response = await requestStream(path, {
      accessToken: data.session?.access_token,
      body,
      method: 'POST',
    })
    const reader = response.body!.getReader()
    const decoder = new TextDecoder()
    let buffer = ''
    try {
      while (true) {
        const { done, value } = await reader.read()
        buffer += decoder.decode(value, { stream: !done })
        const events = buffer.split(/\r?\n\r?\n/)
        buffer = events.pop() ?? ''
        for (const event of events) {
          const dataLine = event.split(/\r?\n/).find((line) => line.startsWith('data:'))
          if (dataLine) yield JSON.parse(dataLine.slice(5).trim()) as T
        }
        if (done) break
      }
    } finally {
      reader.releaseLock()
    }
  },
}

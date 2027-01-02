import { env } from '@/lib/env'

export type RequestOptions = {
  accessToken?: string | null
  body?: unknown
  method?: 'DELETE' | 'GET' | 'PATCH' | 'POST' | 'PUT'
}

export class ApiError extends Error {
  readonly status: number | null
  readonly isNetworkError: boolean

  constructor(
    message: string,
    status: number | null,
    isNetworkError = false,
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.isNetworkError = isNetworkError
  }
}

function getErrorMessage(body: unknown): string {
  if (typeof body === 'string') return body
  if (body && typeof body === 'object' && 'detail' in body) {
    const detail = body.detail
    if (typeof detail === 'string') return detail
  }
  return 'The request could not be completed.'
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const url = `${env.apiBaseUrl}${path.startsWith('/') ? path : `/${path}`}`
  const headers = new Headers({ Accept: 'application/json' })

  if (options.accessToken) {
    headers.set('Authorization', `Bearer ${options.accessToken}`)
  }

  if (options.body !== undefined) {
    headers.set('Content-Type', 'application/json')
  }

  let response: Response
  try {
    response = await fetch(url, {
      method: options.method ?? 'GET',
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: AbortSignal.timeout(30_000),
    })
  } catch (error) {
    const message = error instanceof Error ? error.message : 'Network request failed.'
    throw new ApiError(message, null, true)
  }

  const responseText = await response.text()
  let responseBody: unknown
  if (responseText) {
    try {
      responseBody = JSON.parse(responseText) as unknown
    } catch {
      responseBody = responseText
    }
  }

  if (!response.ok) {
    throw new ApiError(getErrorMessage(responseBody), response.status)
  }

  return responseBody as T
}

export async function requestStream(path: string, options: RequestOptions = {}): Promise<Response> {
  const url = `${env.apiBaseUrl}${path.startsWith('/') ? path : `/${path}`}`
  const headers = new Headers({ Accept: 'text/event-stream' })
  if (options.accessToken) headers.set('Authorization', `Bearer ${options.accessToken}`)
  if (options.body !== undefined) headers.set('Content-Type', 'application/json')

  let response: Response
  try {
    response = await fetch(url, {
      method: options.method ?? 'POST',
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    })
  } catch (error) {
    const message = error instanceof Error ? error.message : 'Network request failed.'
    throw new ApiError(message, null, true)
  }

  if (!response.ok) {
    const responseText = await response.text()
    let responseBody: unknown = responseText
    try {
      responseBody = JSON.parse(responseText) as unknown
    } catch {
      // Keep the server's plain-text error message.
    }
    throw new ApiError(getErrorMessage(responseBody), response.status)
  }
  if (!response.body) throw new ApiError('The chat stream was empty.', response.status)
  return response
}

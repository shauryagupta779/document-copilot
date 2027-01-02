import { api } from '@/lib/api'

export type CitationContextChunk = {
  chunk_id: string
  chunk_index: number
  role: 'previous' | 'anchor' | 'next'
  text: string
  page: string | null
  section: string | null
}

export type CitationContext = {
  anchor_chunk_id: string
  document_id: string
  ticker: string
  company_name: string | null
  form: string
  filing_date: string
  source_url: string
  chunks: CitationContextChunk[]
  table: {
    table_index: number
    title: string | null
    units: string | null
    markdown: string
    table_data: Record<string, unknown>
  } | null
}

export type ChatThreadSummary = {
  id: string
  title: string
  created_at: string
  updated_at: string
}

export type ChatHistoryCitation = {
  citation_index: number
  chunk_id: string
  ticker: string
  company_name: string | null
  form: string
  filing_date: string
  fiscal_year: number | null
  page: string | null
  section: string | null
  excerpt: string
}

export type ChatHistoryMessage = {
  id: string
  role: 'user' | 'assistant'
  content: string
  citations: ChatHistoryCitation[]
}

export type ChatThreadHistory = {
  thread_id: string
  title: string
  messages: ChatHistoryMessage[]
}

export type ChatStreamEvent =
  | { type: 'status'; message: string }
  | { type: 'start'; thread_id: string }
  | { type: 'text_delta'; delta: string }
  | { type: 'citations'; citations: ChatHistoryCitation[]; insufficient_evidence: boolean }
  | { type: 'finish' }
  | { type: 'error'; message: string }

export async function getChatThreads(): Promise<ChatThreadSummary[]> {
  const response = await api.get<{ threads: ChatThreadSummary[] }>('/chat/threads')
  return response.threads
}

export function getChatThread(threadId: string): Promise<ChatThreadHistory> {
  return api.get<ChatThreadHistory>(`/chat/threads/${encodeURIComponent(threadId)}`)
}

export function getCitationContext(chunkId: string): Promise<CitationContext> {
  return api.get<CitationContext>(
    `/chat/citations/${encodeURIComponent(chunkId)}/context?radius=1`,
  )
}

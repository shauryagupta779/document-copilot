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
}

export function getCitationContext(chunkId: string): Promise<CitationContext> {
  return api.get<CitationContext>(
    `/chat/citations/${encodeURIComponent(chunkId)}/context?radius=1`,
  )
}

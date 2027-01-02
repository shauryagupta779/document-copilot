import { useEffect, useRef, useState } from 'react'
import { ExternalLink, X } from 'lucide-react'

import { getCitationContext, type CitationContext } from '@/lib/chat'

export type SourceCitation = {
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

type SourcePassageDialogProps = {
  citation: SourceCitation | null
  onClose: () => void
}

export function SourcePassageDialog({ citation, onClose }: SourcePassageDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [loaded, setLoaded] = useState<{
    chunkId: string
    context?: CitationContext
    error?: string
  } | null>(null)

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (citation && !dialog.open) dialog.showModal()
    if (!citation && dialog.open) dialog.close()
  }, [citation])

  useEffect(() => {
    if (!citation) return
    let active = true

    void getCitationContext(citation.chunk_id)
      .then((result) => {
        if (active) setLoaded({ chunkId: citation.chunk_id, context: result })
      })
      .catch(() => {
        if (active) {
          setLoaded({
            chunkId: citation.chunk_id,
            error: 'The full source context could not be loaded. The saved cited excerpt is shown below.',
          })
        }
      })

    return () => {
      active = false
    }
  }, [citation])

  const currentLoad = loaded?.chunkId === citation?.chunk_id ? loaded : null
  const sourceChunks = currentLoad?.context?.chunks ?? []

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="source-dialog-title"
      onClose={onClose}
      onClick={(event) => {
        if (event.target === event.currentTarget) dialogRef.current?.close()
      }}
      className="fixed inset-y-0 right-0 m-0 h-dvh max-h-none w-full max-w-2xl border-l bg-background p-0 text-foreground shadow-2xl backdrop:bg-black/35"
    >
      {citation ? (
        <div className="flex h-full min-h-0 flex-col">
          <header className="flex items-start justify-between gap-4 border-b px-5 py-4">
            <div className="min-w-0">
              <p className="text-xs font-medium text-muted-foreground">Citation [{citation.citation_index}]</p>
              <h2 id="source-dialog-title" className="mt-1 truncate text-lg font-semibold">
                {currentLoad?.context?.company_name || citation.company_name || citation.ticker}
              </h2>
              <p className="mt-1 text-sm text-muted-foreground">
                {citation.ticker} {citation.form}
                {citation.fiscal_year ? ` · FY${citation.fiscal_year}` : ''}
                {citation.page ? ` · Page ${citation.page}` : ''}
              </p>
            </div>
            <button
              type="button"
              onClick={() => dialogRef.current?.close()}
              aria-label="Close source passage"
              className="grid size-9 shrink-0 place-items-center rounded-lg text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring"
            >
              <X className="size-4" />
            </button>
          </header>

          <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-5">
            {currentLoad?.context?.source_url ? (
              <a
                href={currentLoad.context.source_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 text-sm font-medium text-primary underline-offset-4 hover:underline"
              >
                Open SEC filing <ExternalLink className="size-3.5" />
              </a>
            ) : null}

            <section className="rounded-xl border border-primary/40 bg-primary/5 p-4">
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-primary">Cited excerpt</p>
              <p className="whitespace-pre-wrap text-sm leading-6">{citation.excerpt}</p>
              {citation.section ? <p className="mt-3 text-xs text-muted-foreground">{citation.section}</p> : null}
            </section>

            {!currentLoad ? <p className="text-sm text-muted-foreground">Loading nearby source passages…</p> : null}
            {currentLoad?.error ? <p role="status" className="rounded-lg border bg-muted/40 p-3 text-sm text-muted-foreground">{currentLoad.error}</p> : null}

            {currentLoad?.context?.table ? (
              <section className="overflow-hidden rounded-xl border border-blue-200 bg-blue-50/50">
                <div className="border-b border-blue-100 px-4 py-3">
                  <p className="text-xs font-semibold uppercase tracking-wide text-blue-800">Normalized filing table</p>
                  <p className="mt-1 text-sm font-medium text-slate-800">
                    {currentLoad.context.table.title || 'Table ' + (currentLoad.context.table.table_index + 1)}
                  </p>
                  {currentLoad.context.table.units ? (
                    <p className="mt-0.5 text-xs text-slate-500">Units: {currentLoad.context.table.units}</p>
                  ) : null}
                </div>
                <pre className="max-h-80 overflow-auto p-4 text-xs leading-5 text-slate-700">{currentLoad.context.table.markdown}</pre>
              </section>
            ) : null}

            {sourceChunks.map((chunk) => (
              <section
                key={chunk.chunk_id}
                className={`rounded-xl border p-4 ${chunk.role === 'anchor' ? 'border-primary/40 bg-primary/5' : 'bg-muted/20'}`}
              >
                <div className="mb-2 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                  <span className="font-semibold uppercase">
                    {chunk.role === 'anchor' ? 'Cited passage' : chunk.role === 'previous' ? 'Previous context' : 'Next context'}
                  </span>
                  <span>Chunk {chunk.chunk_index}</span>
                  {chunk.page ? <span>· Page {chunk.page}</span> : null}
                  {chunk.section ? <span>· {chunk.section}</span> : null}
                </div>
                <p className="whitespace-pre-wrap text-sm leading-6">{chunk.text}</p>
              </section>
            ))}
          </div>
        </div>
      ) : null}
    </dialog>
  )
}

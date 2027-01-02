import { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowUp, FileSearch, MessageSquareText, Plus, Sparkles } from 'lucide-react'

import { useAuth } from '@/auth/useAuth'
import { Button } from '@/components/ui/button'
import { auth } from '@/lib/auth'
import { api } from '@/lib/api'
import { ApiError } from '@/lib/http'

type ChatMessage = {
  id: string
  role: 'assistant' | 'user'
  content: string
  citations?: ChatCitation[]
}

type ChatCitation = {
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

type ChatTurnResponse = {
  message: string
  mode: 'grounded'
  thread_id: string
  citations: ChatCitation[]
  insufficient_evidence: boolean
}

const suggestions = [
  'How did Apple describe its services revenue?',
  'What risks did NVIDIA report around its supply chain?',
  'Compare cloud investment across the latest filings',
  'What changed in Microsoft’s AI disclosures?',
]

export function ChatPage() {
  const navigate = useNavigate()
  const { session } = useAuth()
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [threadId, setThreadId] = useState<string | null>(null)
  const [draft, setDraft] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [isSending, setIsSending] = useState(false)
  const [isSigningOut, setIsSigningOut] = useState(false)
  const feedRef = useRef<HTMLDivElement>(null)

  async function signOut() {
    setError(null)
    setIsSigningOut(true)
    const { error: signOutError } = await auth.signOut()
    setIsSigningOut(false)

    if (signOutError) {
      setError(signOutError.message)
      return
    }

    navigate('/login', { replace: true })
  }

  async function sendMessage(text = draft) {
    const content = text.trim()
    if (!content || isSending) return

    const userMessage: ChatMessage = {
      id: crypto.randomUUID(),
      role: 'user',
      content,
    }
    setMessages((current) => [...current, userMessage])
    setDraft('')
    setError(null)
    setIsSending(true)

    try {
      const response = await api.post<ChatTurnResponse>('/chat/turn', {
        message: content,
        ...(threadId ? { thread_id: threadId } : {}),
      })
      setThreadId(response.thread_id)
      setMessages((current) => [
        ...current,
        { id: crypto.randomUUID(), role: 'assistant', content: response.message, citations: response.citations },
      ])
    } catch (requestError) {
      const message = requestError instanceof ApiError
        ? requestError.message
        : 'Could not reach the chat service. Check that the backend is running.'
      setError(message)
    } finally {
      setIsSending(false)
      requestAnimationFrame(() => feedRef.current?.scrollTo({ top: feedRef.current.scrollHeight }))
    }
  }

  return (
    <main className="flex min-h-svh bg-background">
      <aside className="hidden w-64 shrink-0 flex-col border-r bg-muted/30 p-4 md:flex">
        <div className="flex items-center gap-2 px-2 py-2">
          <div className="grid size-8 place-items-center rounded-lg bg-primary text-primary-foreground">
            <FileSearch className="size-4" aria-hidden="true" />
          </div>
          <span className="font-semibold tracking-tight">Document Copilot</span>
        </div>
        <Button
          variant="outline"
          className="mt-7 w-full justify-start gap-2 bg-background"
          onClick={() => {
            setMessages([])
            setThreadId(null)
            setError(null)
          }}
        >
          <Plus className="size-4" aria-hidden="true" />
          New chat
        </Button>
        <div className="mt-8 px-2 text-xs font-medium text-muted-foreground">WORKSPACE</div>
        <div className="mt-3 rounded-lg border border-dashed bg-background/60 px-3 py-4 text-sm text-muted-foreground">
          <MessageSquareText className="mb-2 size-4" aria-hidden="true" />
          Past conversations will appear here.
        </div>
        <div className="mt-auto border-t pt-4">
          <p className="truncate px-2 text-xs text-muted-foreground">{session?.user.email}</p>
          <Button
            variant="ghost"
            size="sm"
            className="mt-2 w-full justify-start px-2"
            onClick={signOut}
            disabled={isSigningOut}
          >
            {isSigningOut ? 'Signing out…' : 'Sign out'}
          </Button>
        </div>
      </aside>

      <section className="flex min-h-svh min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center justify-between border-b px-4 sm:px-7">
          <div className="flex items-center gap-2 md:hidden">
            <FileSearch className="size-5" aria-hidden="true" />
            <span className="text-sm font-semibold">Document Copilot</span>
          </div>
          <div className="hidden text-sm text-muted-foreground md:block">SEC filing research</div>
          <Button
            variant="ghost"
            size="sm"
            className="md:hidden"
            onClick={signOut}
            disabled={isSigningOut}
          >
            {isSigningOut ? 'Signing out…' : 'Sign out'}
          </Button>
          <div className="hidden max-w-52 truncate text-sm text-muted-foreground md:block">
            {session?.user.email}
          </div>
        </header>

        <div ref={feedRef} className="flex flex-1 flex-col overflow-y-auto">
          {messages.length === 0 ? (
            <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col items-center justify-center px-5 py-12 text-center">
              <div className="mb-5 grid size-12 place-items-center rounded-2xl bg-primary text-primary-foreground shadow-sm">
                <Sparkles className="size-5" aria-hidden="true" />
              </div>
              <p className="mb-2 text-sm font-medium text-muted-foreground">Your research workspace</p>
              <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">
                What would you like to learn from your filings?
              </h1>
              <p className="mt-4 max-w-xl text-sm leading-6 text-muted-foreground">
                Ask about company disclosures, risks, and reported results. Answers cite the
                filing passages used to support them.
              </p>
              <div className="mt-9 grid w-full gap-2 sm:grid-cols-2">
                {suggestions.map((suggestion) => (
                  <button
                    key={suggestion}
                    type="button"
                    onClick={() => void sendMessage(suggestion)}
                    disabled={isSending}
                    className="rounded-xl border bg-card px-4 py-3 text-left text-sm transition-colors hover:bg-accent disabled:opacity-50"
                  >
                    {suggestion}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-7 px-5 py-8">
              {messages.map((message) => (
                <article key={message.id} className="flex gap-3">
                  <div className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-full bg-muted text-xs font-semibold">
                    {message.role === 'assistant' ? 'D' : 'You'}
                  </div>
                  <div className="min-w-0 pt-1">
                    <p className="mb-1 text-sm font-medium">
                      {message.role === 'assistant' ? 'Document Copilot' : 'You'}
                    </p>
                    <p className="whitespace-pre-wrap text-sm leading-6 text-foreground/90">
                      {message.content}
                    </p>
                    {message.citations?.length ? (
                      <div className="mt-3 space-y-2">
                        {message.citations.map((citation) => (
                          <div key={citation.citation_index} className="rounded-lg border bg-muted/30 p-3 text-xs">
                            <p className="font-medium">
                              [{citation.citation_index}] {citation.ticker} {citation.form}
                              {citation.fiscal_year ? ` FY${citation.fiscal_year}` : ''}
                              {citation.page ? ` · page ${citation.page}` : ''}
                              {citation.section ? ` · ${citation.section}` : ''}
                            </p>
                            <p className="mt-1 leading-5 text-muted-foreground">“{citation.excerpt}”</p>
                          </div>
                        ))}
                      </div>
                    ) : null}
                  </div>
                </article>
              ))}
              {isSending ? <p className="pl-10 text-sm text-muted-foreground">Sending…</p> : null}
              <div aria-live="polite" className="sr-only">{error}</div>
            </div>
          )}
        </div>

        <div className="border-t bg-background px-4 py-4 sm:px-6">
          <form
            className="mx-auto w-full max-w-3xl"
            onSubmit={(event) => {
              event.preventDefault()
              void sendMessage()
            }}
          >
            {error ? <p className="mb-2 text-sm text-destructive" role="alert">{error}</p> : null}
            <div className="flex items-end gap-2 rounded-2xl border bg-card p-2 shadow-sm focus-within:ring-2 focus-within:ring-ring/40">
              <textarea
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' && !event.shiftKey) {
                    event.preventDefault()
                    void sendMessage()
                  }
                }}
                placeholder="Ask a question about SEC filings…"
                aria-label="Message Document Copilot"
                rows={1}
                className="max-h-40 min-h-10 flex-1 resize-y bg-transparent px-3 py-2 text-sm outline-none placeholder:text-muted-foreground"
                disabled={isSending}
              />
              <Button
                type="submit"
                size="icon"
                className="size-9 shrink-0 rounded-xl"
                disabled={isSending || !draft.trim()}
                aria-label="Send message"
              >
                <ArrowUp className="size-4" aria-hidden="true" />
              </Button>
            </div>
            <p className="mt-2 text-center text-xs text-muted-foreground">
              Answers are grounded in indexed SEC filings. Check the cited passages for context.
            </p>
          </form>
        </div>
      </section>
    </main>
  )
}

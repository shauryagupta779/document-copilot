import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  ArrowUp,
  ArrowUpRight,
  Building2,
  FileSearch,
  FileText,
  MessageSquareText,
  Plus,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'

import { useAuth } from '@/auth/useAuth'
import { AssistantAnswer } from '@/components/chat/AssistantAnswer'
import { SourcePassageDialog, type SourceCitation } from '@/components/chat/SourcePassageDialog'
import { Button } from '@/components/ui/button'
import { auth } from '@/lib/auth'
import { api } from '@/lib/api'
import { getChatThread, getChatThreads, type ChatStreamEvent, type ChatThreadSummary } from '@/lib/chat'
import { ApiError } from '@/lib/http'

type ChatMessage = {
  id: string
  role: 'assistant' | 'user'
  content: string
  citations?: SourceCitation[]
}

const suggestions = [
  'How did Apple describe its Services revenue?',
  'What supply chain risks did NVIDIA report?',
  'Compare AWS operating income across fiscal years',
  'What changed in Microsoft’s AI disclosures?',
]

function threadDate(value: string): string {
  const date = new Date(value)
  if (date.toDateString() === new Date().toDateString()) return 'Today'
  return new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' }).format(date)
}

export function ChatPage() {
  const navigate = useNavigate()
  const { session } = useAuth()
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [threads, setThreads] = useState<ChatThreadSummary[]>([])
  const [isLoadingThreads, setIsLoadingThreads] = useState(true)
  const [isLoadingHistory, setIsLoadingHistory] = useState(false)
  const [threadListError, setThreadListError] = useState<string | null>(null)
  const [threadId, setThreadId] = useState<string | null>(null)
  const [selectedCitation, setSelectedCitation] = useState<SourceCitation | null>(null)
  const [draft, setDraft] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [isSending, setIsSending] = useState(false)
  const [pipelineStatus, setPipelineStatus] = useState('Searching filing passages…')
  const [isSigningOut, setIsSigningOut] = useState(false)
  const feedRef = useRef<HTMLDivElement>(null)
  const initials = session?.user.email?.slice(0, 1).toUpperCase() ?? 'A'
  const activeThreadTitle = threads.find((thread) => thread.id === threadId)?.title

  useEffect(() => {
    let active = true
    void getChatThreads()
      .then((items) => {
        if (active) {
          setThreads(items)
          setThreadListError(null)
        }
      })
      .catch(() => {
        if (active) setThreadListError('Could not load saved conversations.')
      })
      .finally(() => {
        if (active) setIsLoadingThreads(false)
      })
    return () => {
      active = false
    }
  }, [])

  async function signOut() {
    setError(null)
    setPipelineStatus('Searching filing passages…')
    setIsSigningOut(true)
    const { error: signOutError } = await auth.signOut()
    setIsSigningOut(false)

    if (signOutError) {
      setError(signOutError.message)
      return
    }
    navigate('/login', { replace: true })
  }

  function startNewChat() {
    setMessages([])
    setThreadId(null)
    setSelectedCitation(null)
    setError(null)
    setDraft('')
  }

  async function openThread(thread: ChatThreadSummary) {
    if (isSending || isLoadingHistory || thread.id === threadId) return
    setIsLoadingHistory(true)
    setSelectedCitation(null)
    setError(null)
    try {
      const history = await getChatThread(thread.id)
      setThreadId(history.thread_id)
      setMessages(history.messages.map((message) => ({
        id: message.id,
        role: message.role,
        content: message.content,
        citations: message.citations,
      })))
      requestAnimationFrame(() => feedRef.current?.scrollTo({ top: feedRef.current.scrollHeight }))
    } catch (requestError) {
      setError(requestError instanceof ApiError ? requestError.message : 'Could not open this conversation.')
    } finally {
      setIsLoadingHistory(false)
    }
  }

  async function sendMessage(text = draft) {
    const content = text.trim()
    if (!content || isSending) return

    setMessages((current) => [
      ...current,
      { id: crypto.randomUUID(), role: 'user', content },
    ])
    setDraft('')
    setError(null)
    setIsSending(true)
    requestAnimationFrame(() => feedRef.current?.scrollTo({ top: feedRef.current.scrollHeight, behavior: 'smooth' }))

    try {
      let assistantMessageId: string | null = null
      for await (const event of api.stream<ChatStreamEvent>('/chat/stream', {
        message: content,
        ...(threadId ? { thread_id: threadId } : {}),
      })) {
        if (event.type === 'status') {
          setPipelineStatus(event.message)
        } else if (event.type === 'start') {
          setThreadId(event.thread_id)
          assistantMessageId = crypto.randomUUID()
          setMessages((current) => [...current, {
            id: assistantMessageId!, role: 'assistant', content: '', citations: [],
          }])
        } else if (event.type === 'text_delta' && assistantMessageId) {
          const id = assistantMessageId
          setMessages((current) => current.map((message) => message.id === id
            ? { ...message, content: message.content + event.delta }
            : message))
        } else if (event.type === 'citations' && assistantMessageId) {
          const id = assistantMessageId
          setMessages((current) => current.map((message) => message.id === id
            ? { ...message, citations: event.citations }
            : message))
        } else if (event.type === 'error') {
          throw new Error(event.message)
        } else if (event.type === 'finish') {
          void getChatThreads().then(setThreads).catch(() => setThreadListError('Could not refresh saved conversations.'))
        }
      }
    } catch (requestError) {
      const message = requestError instanceof ApiError
        ? requestError.message
        : requestError instanceof Error
          ? requestError.message
        : 'Could not reach the chat service. Check that the backend is running.'
      setError(message)
    } finally {
      setIsSending(false)
      requestAnimationFrame(() => feedRef.current?.scrollTo({ top: feedRef.current.scrollHeight, behavior: 'smooth' }))
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void sendMessage()
  }

  function handleInputKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      void sendMessage()
    }
  }

  return (
    <main className="flex h-svh min-h-[560px] overflow-hidden bg-[#f8fafc] text-slate-950">
      <aside className="hidden w-[276px] shrink-0 flex-col border-r border-slate-800 bg-[#111b29] text-white md:flex">
        <div className="px-5 pt-5">
          <div className="flex items-center gap-3 px-1 py-2">
            <div className="grid size-9 place-items-center rounded-xl bg-blue-500 text-white shadow-lg shadow-blue-950/30">
              <FileSearch className="size-[18px]" aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold tracking-tight">Document Copilot</p>
              <p className="text-[11px] text-slate-400">Analyst research workspace</p>
            </div>
          </div>

          <Button
            variant="outline"
            className="mt-7 h-10 w-full justify-start gap-2.5 border-white/10 bg-white/[0.06] text-slate-100 shadow-none hover:border-white/20 hover:bg-white/10 hover:text-white"
            onClick={startNewChat}
          >
            <Plus className="size-4" aria-hidden="true" />
            New research chat
          </Button>
        </div>

        <div className="mt-8 px-5">
          <p className="px-1 text-[10px] font-semibold tracking-[0.16em] text-slate-500 uppercase">Workspace</p>
          <div className="mt-3 flex items-center gap-3 rounded-xl border border-white/10 bg-white/[0.045] px-3 py-3">
            <div className="grid size-8 shrink-0 place-items-center rounded-lg bg-blue-400/10 text-blue-200">
              <Building2 className="size-4" aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <p className="text-xs font-medium text-slate-100">SEC filing corpus</p>
              <p className="mt-0.5 text-[11px] text-slate-400">5 companies · 10-K filings</p>
            </div>
          </div>
        </div>

        <div className="mt-8 min-h-0 flex-1 overflow-y-auto px-4">
          <div className="flex items-center justify-between px-1">
            <p className="text-[10px] font-semibold tracking-[0.16em] text-slate-500 uppercase">Recent chats</p>
            {threads.length ? <span className="text-[10px] text-slate-500">{threads.length}</span> : null}
          </div>
          <div className="mt-3 space-y-1">
            {isLoadingThreads ? <p className="px-2 py-3 text-xs text-slate-500">Loading conversations…</p> : null}
            {threadListError ? <p className="px-2 py-3 text-xs leading-5 text-rose-300" role="status">{threadListError}</p> : null}
            {!isLoadingThreads && !threadListError && threads.length === 0 ? (
              <div className="rounded-xl border border-dashed border-white/10 px-3 py-4 text-xs leading-5 text-slate-500">
                <MessageSquareText className="mb-2 size-4 text-slate-400" aria-hidden="true" />
                Your saved conversations will appear here.
              </div>
            ) : null}
            {threads.map((thread) => (
              <button
                key={thread.id}
                type="button"
                onClick={() => void openThread(thread)}
                disabled={isSending || isLoadingHistory}
                className={'group flex w-full items-start gap-2.5 rounded-xl px-2.5 py-2.5 text-left transition-colors disabled:opacity-50 ' + (thread.id === threadId ? 'bg-white/10 text-white' : 'text-slate-400 hover:bg-white/[0.06] hover:text-slate-100')}
              >
                <MessageSquareText className={'mt-0.5 size-3.5 shrink-0 ' + (thread.id === threadId ? 'text-blue-200' : 'text-slate-500')} aria-hidden="true" />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-xs font-medium">{thread.title}</span>
                  <span className="mt-1 block text-[10px] text-slate-500">{threadDate(thread.updated_at)}</span>
                </span>
              </button>
            ))}
          </div>
        </div>

        <div className="mt-auto p-4">
          <div className="mb-3 flex items-center gap-2 rounded-xl border border-emerald-300/10 bg-emerald-300/[0.06] px-3 py-2.5">
            <ShieldCheck className="size-4 shrink-0 text-emerald-300" aria-hidden="true" />
            <p className="text-[11px] leading-4 text-slate-300">Answers include links to supporting filing passages.</p>
          </div>
          <div className="flex items-center gap-3 border-t border-white/10 px-1 pt-4">
            <div className="grid size-8 shrink-0 place-items-center rounded-full bg-slate-700 text-xs font-semibold text-slate-100">{initials}</div>
            <p className="min-w-0 flex-1 truncate text-xs text-slate-300">{session?.user.email}</p>
            <Button
              variant="ghost"
              size="sm"
              className="h-8 px-2 text-xs text-slate-400 hover:bg-white/10 hover:text-white"
              onClick={signOut}
              disabled={isSigningOut}
            >
              {isSigningOut ? 'Signing out…' : 'Sign out'}
            </Button>
          </div>
        </div>
      </aside>

      <section className="flex min-h-0 min-w-0 flex-1 flex-col">
        <header className="z-10 flex h-[62px] shrink-0 items-center justify-between border-b border-slate-200/80 bg-white/85 px-4 backdrop-blur sm:px-7">
          <div className="flex min-w-0 items-center gap-3">
            <div className="grid size-8 place-items-center rounded-lg bg-slate-100 text-slate-700 md:hidden">
              <FileSearch className="size-4" aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold tracking-tight">{threadId ? (activeThreadTitle ?? 'Research conversation') : 'New research chat'}</p>
              <p className="hidden text-[11px] text-slate-500 sm:block">SEC filing research · fiscal years 2021–2025</p>
            </div>
          </div>
          <div className="flex items-center gap-2.5">
            <div className="hidden items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] font-medium text-emerald-800 sm:flex">
              <ShieldCheck className="size-3.5" aria-hidden="true" /> Source grounded
            </div>
            <Button variant="outline" size="sm" className="h-8 gap-1.5 bg-white md:hidden" onClick={startNewChat}>
              <Plus className="size-3.5" aria-hidden="true" /> New
            </Button>
            <Button variant="ghost" size="sm" className="h-8 px-2 text-xs text-slate-500 md:hidden" onClick={signOut} disabled={isSigningOut}>
              {isSigningOut ? '…' : 'Sign out'}
            </Button>
            <span className="hidden max-w-56 truncate text-xs text-slate-500 md:block">{session?.user.email}</span>
          </div>
        </header>

        {threads.length ? (
          <div className="flex shrink-0 gap-2 overflow-x-auto border-b border-slate-200/70 bg-white px-3 py-2 md:hidden">
            {threads.slice(0, 8).map((thread) => (
              <button
                key={thread.id}
                type="button"
                onClick={() => void openThread(thread)}
                disabled={isSending || isLoadingHistory}
                className={'max-w-48 shrink-0 truncate rounded-full border px-3 py-1.5 text-[11px] font-medium ' + (thread.id === threadId ? 'border-blue-200 bg-blue-50 text-blue-800' : 'border-slate-200 bg-white text-slate-600')}
              >
                {thread.title}
              </button>
            ))}
          </div>
        ) : null}

        <div ref={feedRef} className="min-h-0 flex-1 overflow-y-auto">
          {isLoadingHistory ? (
            <div className="flex h-full items-center justify-center gap-3 text-sm text-slate-500" role="status">
              <span className="size-4 animate-spin rounded-full border-2 border-slate-300 border-t-blue-700" />
              Opening saved conversation…
            </div>
          ) : messages.length === 0 ? (
            <div className="mx-auto flex min-h-full w-full max-w-4xl flex-col items-center justify-center px-5 py-10 sm:px-8 sm:py-14">
              <div className="mb-5 flex items-center gap-2 rounded-full border border-blue-100 bg-blue-50 px-3 py-1.5 text-[11px] font-medium text-blue-800">
                <Sparkles className="size-3.5" aria-hidden="true" /> Filing-grounded research
              </div>
              <h1 className="max-w-2xl text-center text-[2.4rem] leading-[1.08] font-semibold tracking-[-0.05em] text-slate-950 sm:text-5xl">
                Start with a question.<br className="hidden sm:block" /> Find it in the filing.
              </h1>
              <p className="mt-4 max-w-xl text-center text-sm leading-6 text-slate-500 sm:text-base">
                Ask about company disclosures, reported results, or changing risks. Every answer links back to the passage it uses.
              </p>

              <div className="mt-10 w-full max-w-3xl">
                <div className="mb-3 flex items-center justify-between px-1">
                  <p className="text-xs font-semibold text-slate-700">Try a research question</p>
                  <span className="hidden text-[11px] text-slate-400 sm:block">Choose a prompt to get started</span>
                </div>
                <div className="grid gap-2.5 sm:grid-cols-2">
                  {suggestions.map((suggestion, index) => (
                    <button
                      key={suggestion}
                      type="button"
                      onClick={() => void sendMessage(suggestion)}
                      disabled={isSending}
                      className="group flex min-h-[76px] items-start gap-3 rounded-2xl border border-slate-200/90 bg-white px-4 py-3.5 text-left shadow-[0_1px_2px_rgba(15,23,42,0.03)] transition-all hover:-translate-y-0.5 hover:border-blue-200 hover:shadow-[0_10px_28px_-18px_rgba(30,64,175,0.35)] disabled:opacity-50"
                    >
                      <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-lg bg-slate-50 text-slate-500 transition-colors group-hover:bg-blue-50 group-hover:text-blue-700">
                        {index === 0 ? <FileText className="size-3.5" /> : <ArrowUpRight className="size-3.5" />}
                      </span>
                      <span className="flex-1 text-[13px] leading-5 font-medium text-slate-700">{suggestion}</span>
                      <ArrowUpRight className="mt-1 size-3.5 shrink-0 text-slate-300 opacity-0 transition-opacity group-hover:opacity-100" aria-hidden="true" />
                    </button>
                  ))}
                </div>
              </div>

              <div className="mt-8 flex flex-wrap items-center justify-center gap-x-5 gap-y-2 text-[11px] text-slate-400">
                <span className="flex items-center gap-1.5"><FileSearch className="size-3.5" /> Search across SEC filings</span>
                <span className="hidden text-slate-300 sm:inline">·</span>
                <span className="flex items-center gap-1.5"><ShieldCheck className="size-3.5" /> Click a citation to inspect the source</span>
              </div>
            </div>
          ) : (
            <div className="mx-auto flex w-full max-w-3xl flex-col gap-8 px-4 py-7 sm:gap-10 sm:px-8 sm:py-10">
              {messages.map((message) => (
                <article key={message.id} className={`flex gap-3.5 sm:gap-4 ${message.role === 'user' ? 'justify-end' : ''}`}>
                  {message.role === 'assistant' ? (
                    <div className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-xl bg-[#14243a] text-blue-100 shadow-sm">
                      <FileSearch className="size-4" aria-hidden="true" />
                    </div>
                  ) : null}
                  <div className={`min-w-0 ${message.role === 'user' ? 'max-w-[86%] sm:max-w-[78%]' : 'flex-1'}`}>
                    <p className={`mb-1.5 text-[11px] font-semibold tracking-wide ${message.role === 'assistant' ? 'text-slate-600' : 'text-right text-slate-500'}`}>
                      {message.role === 'assistant' ? 'DOCUMENT COPILOT' : 'YOU'}
                    </p>
                    {message.role === 'assistant' ? (
                      <AssistantAnswer
                        answer={message.content}
                        citations={message.citations ?? []}
                        selectedCitationIndex={selectedCitation?.citation_index ?? null}
                        onSelectCitation={setSelectedCitation}
                      />
                    ) : (
                      <p className="rounded-2xl rounded-tr-md border border-slate-200 bg-white px-4 py-3 text-sm leading-6 text-slate-800 shadow-[0_1px_3px_rgba(15,23,42,0.04)]">
                        {message.content}
                      </p>
                    )}
                  </div>
                  {message.role === 'user' ? (
                    <div className="mt-0.5 grid size-8 shrink-0 place-items-center rounded-full bg-slate-200 text-xs font-semibold text-slate-600">{initials}</div>
                  ) : null}
                </article>
              ))}
              {isSending ? (
                <div className="flex items-center gap-3.5 text-sm text-slate-500" role="status" aria-live="polite">
                  <div className="grid size-8 shrink-0 place-items-center rounded-xl bg-[#14243a] text-blue-100"><FileSearch className="size-4" /></div>
                  <span>{pipelineStatus}</span>
                  <span className="flex gap-1"><i className="size-1 animate-pulse rounded-full bg-blue-500" /><i className="size-1 animate-pulse rounded-full bg-blue-500 [animation-delay:150ms]" /><i className="size-1 animate-pulse rounded-full bg-blue-500 [animation-delay:300ms]" /></span>
                </div>
              ) : null}
              {error ? <p className="ml-11 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800" role="alert">{error}</p> : null}
            </div>
          )}
        </div>

        <SourcePassageDialog citation={selectedCitation} onClose={() => setSelectedCitation(null)} />

        <div className="shrink-0 border-t border-slate-200/80 bg-white/90 px-3 py-3.5 backdrop-blur sm:px-6 sm:py-4">
          <form className="mx-auto w-full max-w-3xl" onSubmit={handleSubmit}>
            {error && messages.length === 0 ? <p className="mb-2 text-sm text-red-700" role="alert">{error}</p> : null}
            <div className="flex items-end gap-2 rounded-[1.25rem] border border-slate-200 bg-white p-2 shadow-[0_8px_28px_-20px_rgba(15,23,42,0.25)] transition-shadow focus-within:border-blue-300 focus-within:shadow-[0_0_0_3px_rgba(59,130,246,0.09)]">
              <textarea
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={handleInputKeyDown}
                placeholder="Ask about a company, filing, or fiscal year…"
                aria-label="Ask a question about SEC filings"
                rows={1}
                maxLength={10_000}
                className="max-h-36 min-h-10 flex-1 resize-y bg-transparent px-3 py-2.5 text-sm leading-5 outline-none placeholder:text-slate-400"
                disabled={isSending}
              />
              <Button
                type="submit"
                size="icon"
                className="size-9 shrink-0 rounded-xl bg-blue-700 text-white shadow-sm hover:bg-blue-800"
                disabled={isSending || !draft.trim()}
                aria-label="Send research question"
              >
                <ArrowUp className="size-4" aria-hidden="true" />
              </Button>
            </div>
            <div className="mt-2 flex items-center justify-between px-1 text-[10px] text-slate-400 sm:text-[11px]">
              <span>Answers use indexed SEC filings and cite their source passages.</span>
              <span className="hidden items-center gap-1 sm:flex"><kbd className="rounded border border-slate-200 bg-slate-50 px-1 py-0.5">Enter</kbd> to send</span>
            </div>
          </form>
        </div>
      </section>
    </main>
  )
}

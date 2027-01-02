import type { ReactNode } from 'react'
import { ArrowUpRight, BookOpenCheck, FileSearch, ShieldCheck } from 'lucide-react'

type AuthShellProps = {
  children: ReactNode
  description: string
  title: string
}

export function AuthShell({ children, description, title }: AuthShellProps) {
  return (
    <main className="min-h-svh bg-[#f7f8fa] p-3 sm:p-5 lg:p-8">
      <div className="mx-auto grid min-h-[calc(100svh-1.5rem)] max-w-7xl overflow-hidden rounded-[1.75rem] border border-slate-200 bg-white shadow-[0_24px_80px_-48px_rgba(15,23,42,0.28)] sm:min-h-[calc(100svh-2.5rem)] lg:grid-cols-[1.1fr_0.9fr]">
        <section className="relative hidden flex-col justify-between overflow-hidden bg-[#101c2b] p-10 text-white lg:flex xl:p-14">
          <div className="absolute -right-24 -top-28 size-[28rem] rounded-full border border-white/10" />
          <div className="absolute -right-8 -top-12 size-[22rem] rounded-full border border-white/10" />
          <div className="absolute bottom-0 right-0 h-80 w-80 translate-x-1/3 translate-y-1/3 rounded-full bg-blue-400/15 blur-3xl" />

          <div className="relative">
            <div className="flex items-center gap-3">
              <div className="grid size-10 place-items-center rounded-xl border border-white/15 bg-white/10">
                <FileSearch className="size-5" />
              </div>
              <span className="font-semibold tracking-tight">Document Copilot</span>
            </div>
          </div>

          <div className="relative max-w-xl py-12">
            <p className="mb-5 text-xs font-semibold tracking-[0.2em] text-blue-200 uppercase">
              Filing research, with receipts
            </p>
            <h1 className="text-5xl leading-[1.08] font-semibold tracking-[-0.045em] xl:text-6xl">
              Spend less time finding the passage.
            </h1>
            <p className="mt-6 max-w-lg text-base leading-7 text-slate-300">
              Ask questions across company filings, review the cited language, and keep your research grounded in the source.
            </p>
            <div className="mt-10 grid gap-3 sm:grid-cols-2">
              <div className="rounded-2xl border border-white/10 bg-white/[0.06] p-4">
                <BookOpenCheck className="mb-5 size-5 text-blue-200" />
                <p className="text-sm font-medium">Source passages</p>
                <p className="mt-1 text-xs leading-5 text-slate-400">Open the cited filing context from each answer.</p>
              </div>
              <div className="rounded-2xl border border-white/10 bg-white/[0.06] p-4">
                <ShieldCheck className="mb-5 size-5 text-blue-200" />
                <p className="text-sm font-medium">Private workspace</p>
                <p className="mt-1 text-xs leading-5 text-slate-400">Access is limited to approved analyst accounts.</p>
              </div>
            </div>
          </div>

          <div className="relative flex items-center justify-between border-t border-white/10 pt-5 text-xs text-slate-400">
            <span>Internal research workspace</span>
            <span className="flex items-center gap-1">SEC filings <ArrowUpRight className="size-3.5" /></span>
          </div>
        </section>

        <section className="flex min-h-[calc(100svh-1.5rem)] flex-col justify-center px-5 py-10 sm:px-12 lg:min-h-0 xl:px-20">
          <div className="mx-auto w-full max-w-sm">
            <div className="mb-9 lg:hidden">
              <div className="mb-7 grid size-11 place-items-center rounded-2xl bg-[#101c2b] text-white shadow-sm">
                <FileSearch className="size-5" />
              </div>
              <p className="text-sm font-semibold tracking-tight">Document Copilot</p>
            </div>
            <div className="mb-8">
              <p className="mb-2 text-xs font-semibold tracking-[0.16em] text-primary uppercase">Analyst workspace</p>
              <h2 className="text-3xl font-semibold tracking-[-0.035em]">{title}</h2>
              <p className="mt-2 text-sm leading-6 text-muted-foreground">{description}</p>
            </div>
            {children}
          </div>
        </section>
      </div>
    </main>
  )
}

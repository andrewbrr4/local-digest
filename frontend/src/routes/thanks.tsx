import { createFileRoute, Link } from '@tanstack/react-router'

type Search = { signal?: 'up' | 'down'; title?: string }

export const Route = createFileRoute('/thanks')({
  validateSearch: (s: Record<string, unknown>): Search => ({
    signal: s.signal === 'up' || s.signal === 'down' ? s.signal : undefined,
    title: typeof s.title === 'string' ? s.title : undefined,
  }),
  component: Thanks,
})

function Thanks() {
  const { signal, title } = Route.useSearch()
  return (
    <main className="mx-auto max-w-xl px-5 py-20">
      <h1 className="text-3xl font-extrabold text-sign-deep">
        {signal === 'down' ? "Got it, you'll see less like that." : "Got it, you'll see more like that."}
      </h1>
      {title && <p className="mt-4 font-serif text-lg text-ink/80">“{title}”</p>}
      <p className="mt-6 text-muted">Next week's digest takes this into account.</p>
      <Link to="/settings" className="btn-quiet mt-8 no-underline">
        Fine-tune your preferences
      </Link>
    </main>
  )
}

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { api, type Candidate, unwrap } from '../../../lib/api'
import { digestQuery } from '../../../lib/queries'

export const Route = createFileRoute('/_app/digests/$digestId')({
  loader: ({ context, params }) => context.queryClient.ensureQueryData(digestQuery(params.digestId)),
  component: DigestPage,
})

function DigestPage() {
  const { digestId } = Route.useParams()
  const { data: d } = useQuery(digestQuery(digestId))
  if (!d) return null

  return (
    <div>
      <Link to="/digests" className="text-sm font-semibold text-muted no-underline hover:text-ink">
        ← All digests
      </Link>

      {d.status === 'pending' || d.status === 'running' ? (
        <Running progress={d.progress} />
      ) : d.status === 'failed' ? (
        <div className="mt-8 max-w-2xl">
          <h1 className="text-3xl font-extrabold text-alert">This run failed</h1>
          <pre className="mt-4 overflow-x-auto rounded-md bg-panel p-4 text-sm whitespace-pre-wrap">{d.error}</pre>
        </div>
      ) : (
        <div className="mt-6 grid gap-10 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
          <section aria-label="Email preview">
            <iframe
              title="Email preview"
              src={`/api/digests/${d.id}/html`}
              className="h-[80vh] w-full rounded-lg border border-contour bg-white"
            />
          </section>
          <Feedback digestId={d.id} items={d.candidates.filter((c) => c.included)} />
        </div>
      )}
    </div>
  )
}

function Running({ progress }: { progress: string }) {
  return (
    <div className="mt-16 max-w-xl" role="status" aria-live="polite">
      <div className="h-2 w-full overflow-hidden rounded-full bg-contour/60">
        <div className="h-full w-1/3 animate-[trail_1.6s_ease-in-out_infinite] rounded-full bg-blaze" />
      </div>
      <h1 className="mt-6 text-3xl font-extrabold text-sign-deep">{progress}…</h1>
      <p className="mt-2 text-muted">
        This usually takes a minute or two. It’s searching local news live, so you can leave this
        page and come back.
      </p>
      <style>{`@keyframes trail { 0% { transform: translateX(-100%) } 100% { transform: translateX(300%) } }`}</style>
    </div>
  )
}

function Feedback({ digestId, items }: { digestId: string; items: Candidate[] }) {
  if (items.length === 0) return null
  return (
    <section>
      <h2 className="text-xl font-extrabold text-sign-deep">Was this useful?</h2>
      <ul className="mt-3 divide-y divide-contour border-y border-contour">
        {items.map((c) => (
          <FeedbackRow key={c.item_id} digestId={digestId} c={c} />
        ))}
      </ul>
    </section>
  )
}

function FeedbackRow({ digestId, c }: { digestId: string; c: Candidate }) {
  const qc = useQueryClient()
  const fb = useMutation({
    mutationFn: (signal: 'up' | 'down') =>
      unwrap(
        api.POST('/api/digests/{digest_id}/feedback', {
          params: { path: { digest_id: digestId } },
          body: { item_id: c.item_id, signal },
        }),
      ),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['digests', digestId] }),
  })
  return (
    <li className="flex items-center gap-3 py-3">
      <span className="min-w-0 flex-1 leading-snug">{c.title}</span>
      <span className="flex shrink-0 gap-1" role="group" aria-label={`Feedback on ${c.title}`}>
        {(['up', 'down'] as const).map((s) => (
          <button
            key={s}
            onClick={() => fb.mutate(s)}
            aria-pressed={c.feedback === s}
            aria-label={s === 'up' ? 'Thumbs up' : 'Thumbs down'}
            className="rounded border border-contour px-2 py-1 hover:border-sign aria-pressed:border-sign aria-pressed:bg-sign"
          >
            {s === 'up' ? '👍' : '👎'}
          </button>
        ))}
      </span>
    </li>
  )
}

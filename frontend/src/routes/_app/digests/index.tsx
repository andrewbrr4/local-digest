import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createFileRoute, Link, useNavigate } from '@tanstack/react-router'
import { api, unwrap } from '../../../lib/api'
import { digestsQuery } from '../../../lib/queries'
import { StatusBadge } from '../../../components/StatusBadge'

export const Route = createFileRoute('/_app/digests/')({
  loader: ({ context }) => context.queryClient.ensureQueryData(digestsQuery),
  component: Digests,
})

const fmt = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', year: 'numeric' })

function Digests() {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const digests = useQuery(digestsQuery)
  const busy = digests.data?.some((d) => d.status === 'pending' || d.status === 'running')

  const run = useMutation({
    mutationFn: () => unwrap(api.POST('/api/digests/run', { body: { send_email: false } })),
    onSuccess: (d) => {
      qc.invalidateQueries({ queryKey: ['digests'] })
      navigate({ to: '/digests/$digestId', params: { digestId: d.id } })
    },
  })

  return (
    <div className="max-w-3xl">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-4xl font-extrabold tracking-tight text-sign-deep">Digests</h1>
        </div>
        <button className="btn-primary" disabled={busy || run.isPending} onClick={() => run.mutate()}>
          {busy ? 'A digest is running…' : 'Preview this week’s digest'}
        </button>
      </div>
      {run.error && <p className="mt-3 text-alert">{run.error.message}</p>}

      {digests.data?.length === 0 ? (
        <p className="mt-12 text-muted">
          No digests yet.
        </p>
      ) : (
        <ul className="mt-10 divide-y divide-contour border-y border-contour">
          {digests.data?.map((d) => (
            <li key={d.id}>
              <Link
                to="/digests/$digestId"
                params={{ digestId: d.id }}
                className="flex flex-wrap items-baseline gap-x-4 gap-y-1 py-4 text-ink no-underline hover:bg-panel"
              >
                <span className="w-28 shrink-0 text-sm text-muted">
                  {fmt.format(new Date(d.created_at))}
                </span>
                <span className="min-w-0 flex-1 font-serif text-lg font-semibold">
                  {d.subject ?? (d.status === 'failed' ? 'Run failed' : 'Running…')}
                </span>
                <StatusBadge status={d.status} emailed={d.emailed} />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

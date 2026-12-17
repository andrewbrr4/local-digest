import type { QueryClient } from '@tanstack/react-query'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { createRootRouteWithContext, Link, Outlet, useNavigate } from '@tanstack/react-router'
import { Wordmark } from '../components/Wordmark'
import { api } from '../lib/api'
import { meQuery } from '../lib/queries'

export const Route = createRootRouteWithContext<{ queryClient: QueryClient }>()({
  component: Root,
})

function Root() {
  const me = useQuery(meQuery)
  const qc = useQueryClient()
  const navigate = useNavigate()

  async function signOut() {
    await api.POST('/api/auth/logout')
    // Leave the signed-in pages first, then drop every cached query. Mounted components (the nav,
    // the home page) also need to see "signed out": clear() alone leaves them on stale data.
    await navigate({ to: '/' })
    qc.removeQueries({ predicate: (q) => q.queryKey[0] !== 'me' })
    await qc.resetQueries({ queryKey: meQuery.queryKey })
  }

  const navLink =
    'rounded px-2 py-1 font-semibold text-muted no-underline hover:text-ink [&.active]:text-ink [&.active]:underline [&.active]:decoration-blaze [&.active]:decoration-[3px] [&.active]:underline-offset-[6px]'

  return (
    <div className="min-h-dvh">
      <header className="mx-auto flex max-w-5xl items-center justify-between px-5 py-5">
        <Wordmark />
        {me.data && (
          <nav className="flex items-center gap-2 text-[15px]">
            <Link to="/settings" className={navLink}>
              Preferences
            </Link>
            <Link to="/digests" className={navLink}>
              Digests
            </Link>
            <button onClick={signOut} className="rounded px-2 py-1 font-semibold text-muted hover:text-ink">
              Sign out
            </button>
          </nav>
        )}
      </header>
      <Outlet />
    </div>
  )
}

import { createFileRoute, Outlet, redirect } from '@tanstack/react-router'
import { meQuery } from '../lib/queries'

/** Pathless layout: everything under it requires a signed-in user. */
export const Route = createFileRoute('/_app')({
  beforeLoad: async ({ context }) => {
    try {
      await context.queryClient.ensureQueryData(meQuery)
    } catch {
      throw redirect({ to: '/' })
    }
  },
  component: () => (
    <main className="mx-auto max-w-5xl px-5 pt-6 pb-24">
      <Outlet />
    </main>
  ),
})

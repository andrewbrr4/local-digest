import { useMutation, useQuery } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { useState } from 'react'
import { api, unwrap } from '../lib/api'
import { meQuery } from '../lib/queries'

export const Route = createFileRoute('/')({ component: Home })

function Home() {
  const me = useQuery(meQuery)
  return (
    <main className="mx-auto max-w-sm px-5 pt-24">
      {me.data ? (
        <Link to="/settings" className="btn-primary no-underline">
          Go to your preferences
        </Link>
      ) : (
        <>
          <h1 className="text-2xl font-extrabold text-sign-deep">Sign in</h1>
          <div className="mt-6">
            <SignIn />
          </div>
        </>
      )}
    </main>
  )
}

function SignIn() {
  const [email, setEmail] = useState('')
  const send = useMutation({
    mutationFn: () => unwrap(api.POST('/api/auth/request', { body: { email } })),
  })

  if (send.data) {
    return (
      <div className="rounded-lg border border-contour bg-panel p-5">
        <p className="font-bold">Check your email.</p>
        <p className="mt-1 text-muted">
          We sent a sign-in link to {email}. It works for 30 minutes.
        </p>
        {send.data.dev_link && (
          <a href={send.data.dev_link} className="btn-quiet mt-4 no-underline">
            Open sign-in link (dev only)
          </a>
        )}
      </div>
    )
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        send.mutate()
      }}
      className="flex flex-col gap-2"
    >
      <label htmlFor="email" className="sr-only">
        Email
      </label>
      <input
        id="email"
        type="email"
        required
        autoComplete="email"
        placeholder="you@example.com"
        value={email}
        onChange={(e) => setEmail(e.target.value)}
        className="field"
      />
      <button type="submit" className="btn-primary shrink-0" disabled={send.isPending}>
        {send.isPending ? 'Sending…' : 'Sign in'}
      </button>
      {send.error && <p className="text-sm text-alert">{send.error.message}</p>}
    </form>
  )
}

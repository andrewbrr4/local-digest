import { useMutation, useQuery } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { useState } from 'react'
import { Contours } from '../components/Contours'
import { api, unwrap } from '../lib/api'
import { meQuery } from '../lib/queries'

export const Route = createFileRoute('/')({ component: Home })

const PEAKS = [
  { x: 880, y: 300, rings: 16, step: 26 },
  { x: 260, y: 620, rings: 9, step: 30 },
]

function Home() {
  const me = useQuery(meQuery)
  return (
    <main className="relative isolate min-h-[calc(100dvh-5rem)] overflow-hidden">
      <Contours
        peaks={PEAKS}
        marker={{ x: 880, y: 300 }}
        className="absolute inset-0 -z-10 h-full w-full [mask-image:linear-gradient(to_bottom,transparent,black_18%,black_75%,transparent)]"
      />
      <div className="mx-auto max-w-5xl px-5 pt-14 pb-24 sm:pt-24 sm:pb-32">
        <h1 className="max-w-[13ch] text-[clamp(2.6rem,7vw,5rem)] leading-[0.98] font-extrabold tracking-[-0.02em] text-sign-deep">
          What changed near you this week.
        </h1>
        <p className="mt-6 max-w-[46ch] font-serif text-lg leading-relaxed text-ink/85 sm:text-xl">
          One short email a week about your town: restaurants opening, rules passed, trails
          reopened. Researched fresh every week and tuned to what you care about, so you know
          what's worth getting out for.
        </p>
        <div className="mt-9 max-w-md">
          {me.data ? (
            <Link to="/settings" className="btn-primary no-underline">
              Go to your preferences
            </Link>
          ) : (
            <SignIn />
          )}
        </div>
      </div>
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
      <div className="rounded-lg border border-contour bg-panel/90 p-5 backdrop-blur">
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
    <>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          send.mutate()
        }}
        className="flex flex-col gap-2 sm:flex-row"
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
          className="field bg-panel/95"
        />
        <button type="submit" className="btn-primary shrink-0" disabled={send.isPending}>
          {send.isPending ? 'Sending…' : 'Get started'}
        </button>
      </form>
      {send.error && <p className="mt-2 text-sm text-alert">{send.error.message}</p>}
    </>
  )
}

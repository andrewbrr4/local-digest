import { useMutation, useQuery, useQueryClient, useSuspenseQuery } from '@tanstack/react-query'
import { createFileRoute, useNavigate } from '@tanstack/react-router'
import { useState } from 'react'
import { AddressInput } from '../../components/AddressInput'
import { api, type Preferences, unwrap, WEEKDAYS } from '../../lib/api'
import { preferencesQuery, topicsQuery } from '../../lib/queries'

export const Route = createFileRoute('/_app/settings')({
  loader: ({ context }) => context.queryClient.ensureQueryData(preferencesQuery),
  component: Settings,
})

type Draft = Pick<
  Preferences,
  'address' | 'scope' | 'topics' | 'interests' | 'avoid' | 'send_weekday' | 'active'
>

const SCOPES: { value: Preferences['scope']; label: string; hint: string }[] = [
  { value: 'neighborhood', label: 'Neighborhood', hint: 'Mostly what’s close by' },
  { value: 'city', label: 'City', hint: 'Your whole town' },
  { value: 'county', label: 'County', hint: 'The wider area' },
]

function toDraft(p: Preferences): Draft {
  return {
    address: p.address ?? '',
    scope: p.scope,
    topics: p.topics,
    interests: p.interests,
    avoid: p.avoid,
    send_weekday: p.send_weekday,
    active: p.active,
  }
}

function Settings() {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const prefs = useSuspenseQuery(preferencesQuery)
  const topics = useQuery(topicsQuery)
  const [draft, setDraft] = useState<Draft>(() => toDraft(prefs.data))
  const [savedAt, setSavedAt] = useState<number | null>(null)

  const save = useMutation({
    mutationFn: (d: Draft) => unwrap(api.PATCH('/api/preferences', { body: d })),
    onSuccess: (p) => {
      qc.setQueryData(preferencesQuery.queryKey, p)
      setDraft(toDraft(p))
      setSavedAt(Date.now())
    },
  })

  const run = useMutation({
    mutationFn: () => unwrap(api.POST('/api/digests/run', { body: { send_email: false } })),
    onSuccess: (d) => {
      qc.invalidateQueries({ queryKey: ['digests'] })
      navigate({ to: '/digests/$digestId', params: { digestId: d.id } })
    },
  })

  const p = prefs.data
  const dirty = JSON.stringify(draft) !== JSON.stringify(toDraft(p))
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setDraft({ ...draft, [k]: v })

  return (
    <form
      className="max-w-2xl"
      onSubmit={(e) => {
        e.preventDefault()
        save.mutate(draft)
      }}
    >
      <h1 className="text-4xl font-extrabold tracking-tight text-sign-deep">Your digest</h1>
      <p className="mt-2 text-muted">
        Signed in as {p.email}.{' '}
        {p.area_label ? `Covering ${p.area_label}.` : 'Add your address to get started.'}
      </p>

      <Section title="Where you live">
        <AddressInput initial={p.address} onChange={(a) => set('address', a)} />
        <p className="mt-2 text-sm text-muted">
          Used only to work out your area. US addresses for now.
        </p>

        <fieldset className="mt-6">
          <legend className="mb-2 font-semibold">How far to look</legend>
          <div className="grid gap-2 sm:grid-cols-3">
            {SCOPES.map((s) => (
              <label
                key={s.value}
                className="cursor-pointer rounded-md border border-contour bg-panel px-3 py-2.5 has-checked:border-sign has-checked:bg-sign has-checked:text-white has-focus-visible:outline-3 has-focus-visible:outline-blaze"
              >
                <input
                  type="radio"
                  name="scope"
                  value={s.value}
                  checked={draft.scope === s.value}
                  onChange={() => set('scope', s.value)}
                  className="sr-only"
                />
                <span className="block font-bold">{s.label}</span>
                <span className="block text-sm opacity-80">{s.hint}</span>
              </label>
            ))}
          </div>
        </fieldset>
      </Section>

      <Section title="What you care about">
        <fieldset>
          <legend className="mb-2 font-semibold">Topics</legend>
          <div className="flex flex-wrap gap-2">
            {topics.data?.map((t) => {
              const on = draft.topics.includes(t.key)
              return (
                <label
                  key={t.key}
                  title={t.hint}
                  className="cursor-pointer rounded-full border border-contour bg-panel px-3.5 py-1.5 text-[15px] font-semibold has-checked:border-sign has-checked:bg-sign has-checked:text-white has-focus-visible:outline-3 has-focus-visible:outline-blaze"
                >
                  <input
                    type="checkbox"
                    className="sr-only"
                    checked={on}
                    onChange={() =>
                      set('topics', on ? draft.topics.filter((k) => k !== t.key) : [...draft.topics, t.key])
                    }
                  />
                  {t.label}
                </label>
              )
            })}
          </div>
        </fieldset>

        <label htmlFor="interests" className="mt-6 mb-1.5 block font-semibold">
          In your own words
        </label>
        <textarea
          id="interests"
          rows={4}
          className="field font-serif"
          placeholder="New coffee shops and bakeries, anything about the greenway extension, changes to the 14 bus, and how the school board votes on the new middle school."
          value={draft.interests}
          onChange={(e) => set('interests', e.target.value)}
        />
        <p className="mt-1.5 text-sm text-muted">
          The more specific, the better. Name places, routes, projects, and kinds of news.
        </p>

        <label htmlFor="avoid" className="mt-6 mb-1.5 block font-semibold">
          Leave out
        </label>
        <input
          id="avoid"
          className="field"
          placeholder="Crime reports, high school sports"
          value={draft.avoid}
          onChange={(e) => set('avoid', e.target.value)}
        />
      </Section>

      <Section title="When it arrives">
        <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
          <label className="flex items-center gap-2 font-semibold">
            Every
            <select
              className="field w-auto py-2"
              value={draft.send_weekday}
              onChange={(e) => set('send_weekday', Number(e.target.value))}
            >
              {WEEKDAYS.map((d, i) => (
                <option key={d} value={i}>
                  {d}
                </option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              className="size-5 accent-sign"
              checked={draft.active}
              onChange={(e) => set('active', e.target.checked)}
            />
            Send me the weekly email
          </label>
        </div>
      </Section>

      <div className="sticky bottom-0 -mx-5 mt-10 flex flex-wrap items-center gap-3 border-t border-contour bg-paper/95 px-5 py-4 backdrop-blur">
        <button type="submit" className="btn-primary" disabled={!dirty || draft.address === null || save.isPending}>
          {save.isPending ? 'Saving…' : 'Save changes'}
        </button>
        <button
          type="button"
          className="btn-quiet"
          disabled={dirty || !p.area_label || run.isPending}
          onClick={() => run.mutate()}
          title={dirty ? 'Save your changes first' : undefined}
        >
          {run.isPending ? 'Starting…' : 'Preview this week’s digest'}
        </button>
        <span role="status" className="text-sm text-muted">
          {save.error?.message ?? run.error?.message ?? (savedAt && !dirty ? 'Changes saved.' : '')}
        </span>
      </div>

    </form>
  )
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mt-12">
      <h2 className="mb-4 border-b-2 border-sign pb-2 text-xl font-extrabold text-sign-deep">{title}</h2>
      {children}
    </section>
  )
}

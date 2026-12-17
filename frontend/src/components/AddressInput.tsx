import { useEffect, useRef, useState } from 'react'
import { type AddressParts, useAddressAutocomplete } from '../lib/useAddressAutocomplete'
import { US_STATES } from '../lib/usStates'

const ZIP = /^\d{5}(-\d{4})?$/

// The backend stores the Census-matched address: "123 MAIN ST, SPRINGFIELD, IL, 62701".
function parse(address: string | null | undefined): AddressParts {
  const [street = '', city = '', state = '', zip = ''] = (address ?? '').split(', ')
  return US_STATES.some((s) => s.code === state) ? { street, city, state, zip } : { street: '', city: '', state: '', zip: '' }
}

/** One-line address, or null while the fields are partly filled in. '' when all are empty. */
function compose(a: AddressParts): string | null {
  const parts = [a.street, a.city, a.state, a.zip].map((s) => s.trim())
  if (parts.every((s) => !s)) return ''
  if (parts.some((s) => !s) || !ZIP.test(parts[3])) return null
  return parts.join(', ')
}

/** State first, then a street field that autocompletes (Google Places) and fills in city + ZIP. */
export function AddressInput({
  initial,
  onChange,
}: {
  initial: string | null | undefined
  onChange: (address: string | null) => void
}) {
  const [a, setA] = useState<AddressParts>(() => parse(initial))
  const [highlight, setHighlight] = useState(-1)
  const state = US_STATES.find((s) => s.code === a.state)
  const ac = useAddressAutocomplete(state)
  const wrapper = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const onDown = (e: MouseEvent) => {
      if (!wrapper.current?.contains(e.target as Node)) ac.clear()
    }
    document.addEventListener('mousedown', onDown)
    return () => document.removeEventListener('mousedown', onDown)
  }, [ac.clear])

  function update(next: AddressParts) {
    setA(next)
    onChange(compose(next))
  }

  async function pick(i: number) {
    const s = ac.suggestions[i]
    ac.clear()
    setHighlight(-1)
    const d = await ac.details(s.placeId)
    update(d ? { ...a, ...Object.fromEntries(Object.entries(d).filter(([, v]) => v)) } : { ...a, street: s.fullText })
  }

  function onKeyDown(e: React.KeyboardEvent) {
    const n = ac.suggestions.length
    if (!n) return
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setHighlight((i) => (i + 1) % n)
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setHighlight((i) => (i <= 0 ? n - 1 : i - 1))
    } else if (e.key === 'Enter' && highlight >= 0) {
      e.preventDefault()
      void pick(highlight)
    } else if (e.key === 'Escape') {
      ac.clear()
      setHighlight(-1)
    }
  }

  const label = 'mb-1.5 block font-semibold'
  const partial = compose(a) === null && Object.values(a).some((v) => v.trim())

  return (
    <div className="grid gap-4">
      <div className="sm:w-60">
        <label htmlFor="addr-state" className={label}>
          State
        </label>
        <select
          id="addr-state"
          className="field"
          value={a.state}
          onChange={(e) => {
            ac.clear()
            update({ ...a, state: e.target.value })
          }}
        >
          <option value="">Select a state</option>
          {US_STATES.map((s) => (
            <option key={s.code} value={s.code}>
              {s.name}
            </option>
          ))}
        </select>
      </div>

      <div>
        <label htmlFor="addr-street" className={label}>
          Street address
        </label>
        <div ref={wrapper} className="relative">
          <input
            id="addr-street"
            className="field"
            placeholder={a.state ? '123 Main St' : 'Select a state first'}
            disabled={!a.state}
            autoComplete="off"
            role="combobox"
            aria-expanded={ac.suggestions.length > 0}
            aria-autocomplete="list"
            aria-controls="addr-suggestions"
            aria-activedescendant={highlight >= 0 ? `addr-suggestion-${highlight}` : undefined}
            value={a.street}
            onChange={(e) => {
              setHighlight(-1)
              update({ ...a, street: e.target.value })
              ac.onInput(e.target.value)
            }}
            onKeyDown={onKeyDown}
          />
          {ac.suggestions.length > 0 && (
            <div className="absolute z-20 mt-1 w-full overflow-hidden rounded-md border border-contour bg-panel shadow-lg">
              <ul id="addr-suggestions" role="listbox">
                {ac.suggestions.map((s, i) => (
                  <li
                    key={s.placeId}
                    id={`addr-suggestion-${i}`}
                    role="option"
                    aria-selected={i === highlight}
                    className={`cursor-pointer px-3 py-2 ${i === highlight ? 'bg-sign text-white' : ''}`}
                    onMouseDown={(e) => {
                      e.preventDefault()
                      void pick(i)
                    }}
                    onMouseEnter={() => setHighlight(i)}
                  >
                    <span className="font-semibold">{s.mainText}</span>{' '}
                    <span className={`text-sm ${i === highlight ? 'opacity-80' : 'text-muted'}`}>
                      {s.secondaryText}
                    </span>
                  </li>
                ))}
              </ul>
              <p className="border-t border-contour px-3 py-1 text-right text-[11px] text-muted">
                Powered by Google
              </p>
            </div>
          )}
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-[1fr_8rem]">
        <div>
          <label htmlFor="addr-city" className={label}>
            City
          </label>
          <input
            id="addr-city"
            className="field"
            autoComplete="off"
            value={a.city}
            onChange={(e) => update({ ...a, city: e.target.value })}
          />
        </div>
        <div>
          <label htmlFor="addr-zip" className={label}>
            ZIP code
          </label>
          <input
            id="addr-zip"
            className="field"
            inputMode="numeric"
            maxLength={10}
            autoComplete="off"
            value={a.zip}
            onChange={(e) => update({ ...a, zip: e.target.value })}
          />
        </div>
      </div>
      {partial && <p className="-mt-1 text-sm text-muted">Fill in state, street, city and a 5-digit ZIP.</p>}
    </div>
  )
}

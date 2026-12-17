import { useCallback, useEffect, useRef, useState } from 'react'
import type { UsState } from './usStates'

// Google Places (New) autocomplete, narrowed to one state. Same approach as MyReps.

export type Suggestion = { mainText: string; secondaryText: string; fullText: string; placeId: string }
export type AddressParts = { street: string; city: string; state: string; zip: string }

const AUTOCOMPLETE_URL = 'https://places.googleapis.com/v1/places:autocomplete'
const DETAILS_URL = 'https://places.googleapis.com/v1/places/'
const DEBOUNCE_MS = 300
const MIN_CHARS = 3

type Component = { longText?: string; shortText?: string; types?: string[] }
type Prediction = {
  placeId?: string
  text?: { text: string }
  structuredFormat?: { mainText: { text: string }; secondaryText?: { text: string } }
}

function parseComponents(components: Component[]): AddressParts {
  let number = ''
  let route = ''
  let city = ''
  let state = ''
  let zip = ''
  for (const c of components) {
    const t = c.types ?? []
    if (t.includes('street_number')) number = c.longText ?? ''
    else if (t.includes('route')) route = c.longText ?? ''
    else if (t.includes('locality')) city = c.longText ?? ''
    else if (!city && (t.includes('postal_town') || t.includes('sublocality_level_1')))
      city = c.longText ?? ''
    else if (t.includes('administrative_area_level_1')) state = c.shortText ?? ''
    else if (t.includes('postal_code')) zip = c.longText ?? ''
  }
  return { street: [number, route].filter(Boolean).join(' '), city, state, zip }
}

export function useAddressAutocomplete(state: UsState | undefined) {
  const [suggestions, setSuggestions] = useState<Suggestion[]>([])
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const inflight = useRef<AbortController | null>(null)
  const key = import.meta.env.VITE_GOOGLE_PLACES_API_KEY as string | undefined

  const clear = useCallback(() => {
    if (timer.current) clearTimeout(timer.current)
    inflight.current?.abort()
    setSuggestions([])
  }, [])

  useEffect(() => clear, [clear])

  const fetchSuggestions = useCallback(
    async (input: string) => {
      if (!key || !state) return
      inflight.current?.abort()
      const ctrl = new AbortController()
      inflight.current = ctrl
      try {
        const resp = await fetch(AUTOCOMPLETE_URL, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-Goog-Api-Key': key },
          body: JSON.stringify({
            // State bounding boxes overlap, so the rectangle alone leaks neighbouring states.
            // Appending the state code steers results; we also post-filter on it below.
            input: `${input}, ${state.code}`,
            includedRegionCodes: ['us'],
            // "premise" covers building-level addresses (e.g. rowhouses) that aren't street_address.
            includedPrimaryTypes: ['street_address', 'premise', 'subpremise'],
            locationRestriction: { rectangle: state.bbox },
          }),
          signal: ctrl.signal,
        })
        if (!resp.ok) return setSuggestions([])
        const data = (await resp.json()) as { suggestions?: { placePrediction?: Prediction }[] }
        setSuggestions(
          (data.suggestions ?? [])
            .map((s) => s.placePrediction)
            .filter((p): p is Prediction => !!p?.placeId && !!p.structuredFormat && !!p.text)
            .map((p) => ({
              placeId: p.placeId!,
              fullText: p.text!.text,
              mainText: p.structuredFormat!.mainText.text,
              secondaryText: p.structuredFormat!.secondaryText?.text ?? '',
            }))
            .filter((s) => s.fullText.includes(`, ${state.code}`)),
        )
      } catch (err) {
        if (!(err instanceof DOMException && err.name === 'AbortError')) setSuggestions([])
      }
    },
    [key, state],
  )

  const onInput = useCallback(
    (value: string) => {
      if (timer.current) clearTimeout(timer.current)
      if (value.trim().length < MIN_CHARS) return setSuggestions([])
      timer.current = setTimeout(() => void fetchSuggestions(value), DEBOUNCE_MS)
    },
    [fetchSuggestions],
  )

  const details = useCallback(
    async (placeId: string): Promise<AddressParts | null> => {
      if (!key) return null
      try {
        const resp = await fetch(`${DETAILS_URL}${placeId}`, {
          headers: { 'X-Goog-Api-Key': key, 'X-Goog-FieldMask': 'addressComponents' },
        })
        if (!resp.ok) return null
        const data = (await resp.json()) as { addressComponents?: Component[] }
        return data.addressComponents ? parseComponents(data.addressComponents) : null
      } catch {
        return null
      }
    },
    [key],
  )

  return { suggestions, onInput, details, clear, enabled: !!key }
}

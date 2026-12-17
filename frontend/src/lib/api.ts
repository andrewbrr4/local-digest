import createClient from 'openapi-fetch'
import type { components, paths } from './openapi'

// Same-origin everywhere: /api is proxied by Vite in dev and by nginx in production.
export const api = createClient<paths>({ baseUrl: '' })

export type Schemas = components['schemas']
export type Preferences = Schemas['Preferences']
export type DigestSummary = Schemas['DigestSummary']
export type DigestDetail = Schemas['DigestDetail']
export type Candidate = Schemas['Candidate']
export type Topic = Schemas['Topic']

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

/** Unwrap an openapi-fetch result, throwing ApiError with the server's `detail` message. */
export async function unwrap<T>(
  p: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  const { data, error, response } = await p
  if (error !== undefined || data === undefined) {
    const detail = (error as { detail?: unknown } | undefined)?.detail
    const msg =
      typeof detail === 'string'
        ? detail
        : Array.isArray(detail)
          ? detail.map((d: { msg?: string }) => d.msg).join('; ')
          : `Request failed (${response.status})`
    throw new ApiError(response.status, msg)
  }
  return data
}

export const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

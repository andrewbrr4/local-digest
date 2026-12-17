import { queryOptions } from '@tanstack/react-query'
import { api, unwrap } from './api'

export const meQuery = queryOptions({
  queryKey: ['me'],
  queryFn: () => unwrap(api.GET('/api/auth/me')),
  retry: false,
  staleTime: 60_000,
})

export const preferencesQuery = queryOptions({
  queryKey: ['preferences'],
  queryFn: () => unwrap(api.GET('/api/preferences')),
})

export const topicsQuery = queryOptions({
  queryKey: ['topics'],
  queryFn: () => unwrap(api.GET('/api/topics')),
  staleTime: Infinity,
})

export const digestsQuery = queryOptions({
  queryKey: ['digests'],
  queryFn: () => unwrap(api.GET('/api/digests')),
  refetchInterval: (q) =>
    q.state.data?.some((d) => d.status === 'pending' || d.status === 'running') ? 3000 : false,
})

export const digestQuery = (id: string) =>
  queryOptions({
    queryKey: ['digests', id],
    queryFn: () => unwrap(api.GET('/api/digests/{digest_id}', { params: { path: { digest_id: id } } })),
    refetchInterval: (q) =>
      q.state.data && ['pending', 'running'].includes(q.state.data.status) ? 2500 : false,
  })

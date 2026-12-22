import { keepPreviousData, queryOptions, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from './client'
import {
  type Answer,
  type ChangeList,
  type FileInfo,
  type Health,
  type HostRow,
  type Login,
  type MapData,
  type Parallel,
  type Project,
  type ProjectRow,
  type Source,
  type Suggestion,
} from './types'

const at = (project: string) => `/projects/${encodeURIComponent(project)}`
export const busy = (sources: Source[]) => sources.some((s) => s.state === 'waiting' || s.state === 'reading')

export const healthQuery = queryOptions({ queryKey: ['health'], queryFn: () => api<Health>('/health') })
export const hostsQuery = queryOptions({ queryKey: ['hosts'], queryFn: () => api<HostRow[]>('/hosts') })
export const projectsQuery = queryOptions({ queryKey: ['projects'], queryFn: () => api<ProjectRow[]>('/projects') })

/** Asks often while repos are being read, and rarely otherwise. */
export const projectQuery = (project: string) =>
  queryOptions({
    queryKey: ['project', project],
    queryFn: () => api<Project>(at(project)),
    refetchInterval: (query) => (query.state.data && busy(query.state.data.sources) ? 1000 : 20000),
  })

// Everything below is only true for one state of the index, so its version is part of the key.
export const mapQuery = (project: string, version: string) =>
  queryOptions({
    queryKey: ['map', project, version],
    queryFn: () => api<MapData>(`${at(project)}/map`),
    enabled: version !== '',
    staleTime: Infinity,
    placeholderData: keepPreviousData,
  })

export const askQuery = (project: string, version: string, question: string) =>
  queryOptions({
    queryKey: ['ask', project, version, question],
    queryFn: () => api<Answer>(`${at(project)}/ask?q=${encodeURIComponent(question)}`),
    enabled: question !== '' && version !== '',
    staleTime: Infinity,
  })

export const fileQuery = (project: string, version: string, file: number) =>
  queryOptions({
    queryKey: ['file', project, version, file],
    queryFn: () => api<FileInfo>(`${at(project)}/files/${file}`),
    enabled: file >= 0,
    staleTime: Infinity,
  })

export const searchQuery = (project: string, version: string, text: string) =>
  queryOptions({
    queryKey: ['search', project, version, text],
    queryFn: () => api<Suggestion[]>(`${at(project)}/search?q=${encodeURIComponent(text)}`),
    enabled: text.length > 2,
    staleTime: Infinity,
  })

export const changesQuery = (project: string, version: string) =>
  queryOptions({
    queryKey: ['changes', project, version],
    queryFn: () => api<ChangeList>(`${at(project)}/changes`),
    enabled: version !== '',
    staleTime: Infinity,
  })

export interface Plans {
  plans: Record<string, string[]>
  changes: string[]
}

export const parallelQuery = (project: string, version: string, body: Plans) =>
  queryOptions({
    queryKey: ['parallel', project, version, body],
    queryFn: () => api<Parallel>(`${at(project)}/parallel`, 'POST', body),
    enabled: version !== '' && Object.keys(body.plans).length + body.changes.length > 1,
    staleTime: Infinity,
  })

function useSend<In, Out>(send: (input: In) => Promise<Out>, touched: (input: In) => string[][]) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: send,
    onSettled: (_out, _error, input) => Promise.all(touched(input).map((queryKey) => client.invalidateQueries({ queryKey }))),
  })
}

export interface NewLogin {
  address: string
  token: string
  user: string
  ca: string
}

export const useLogin = () =>
  useSend(
    (body: NewLogin) => api<Login>('/hosts', 'POST', body),
    () => [['hosts']],
  )
export const useLogout = () =>
  useSend(
    (address: string) => api(`/hosts?address=${encodeURIComponent(address)}`, 'DELETE'),
    () => [['hosts']],
  )

export const useAddProject = () =>
  useSend(
    (name: string) => api<ProjectRow>('/projects', 'POST', { name }),
    () => [['projects']],
  )
export const useRemoveProject = () =>
  useSend(
    (project: string) => api(at(project), 'DELETE'),
    () => [['projects']],
  )

export const useAddRepo = () =>
  useSend(
    (input: { project: string; address: string }) => api<Source[]>(`${at(input.project)}/repos`, 'POST', { address: input.address }),
    (input) => [['projects'], ['project', input.project]],
  )

export const useReadRepo = (project: string) =>
  useSend(
    (key: string | null) => api(key === null ? `${at(project)}/read` : `${at(project)}/repos/${encodeURIComponent(key)}/read`, 'POST'),
    () => [['project', project]],
  )

export const useRemoveRepo = (project: string) =>
  useSend(
    (key: string) => api(`${at(project)}/repos/${encodeURIComponent(key)}`, 'DELETE'),
    () => [['projects'], ['project', project]],
  )

export const useSetHotspots = (project: string) =>
  useSend(
    (hotspots: string[] | null) => api<Project>(at(project), 'PATCH', { hotspots }),
    () => [
      ['project', project],
      ['changes', project],
      ['parallel', project],
    ],
  )

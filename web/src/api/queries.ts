import { keepPreviousData, queryOptions, useMutation, useQueryClient } from '@tanstack/react-query'
import { api, signOut } from './client'
import {
  type Answer,
  type ChangeList,
  type FileInfo,
  type Health,
  type HostRow,
  type KeyRow,
  type Login,
  type MapData,
  type Me,
  type Member,
  type ModelRow,
  type NewKey,
  type Parallel,
  type Project,
  type ProjectRow,
  type Source,
  type Suggestion,
  type Told,
} from './types'

const at = (project: string) => `/projects/${encodeURIComponent(project)}`
export const busy = (sources: Source[]) => sources.some((s) => s.state === 'waiting' || s.state === 'reading')

export const healthQuery = queryOptions({ queryKey: ['health'], queryFn: () => api<Health>('/health') })
export const projectsQuery = queryOptions({ queryKey: ['projects'], queryFn: () => api<ProjectRow[]>('/projects') })

export const meQuery = queryOptions({ queryKey: ['me'], queryFn: () => api<Me>('/me'), staleTime: 60_000, retry: false })
export const keysQuery = queryOptions({ queryKey: ['keys'], queryFn: () => api<KeyRow[]>('/keys') })
export const hostsQuery = (project: string) =>
  queryOptions({ queryKey: ['hosts', project], queryFn: () => api<HostRow[]>(`${at(project)}/hosts`) })
export const membersQuery = (project: string) =>
  queryOptions({ queryKey: ['people', project], queryFn: () => api<Member[]>(`${at(project)}/people`) })

export const modelQuery = queryOptions({ queryKey: ['model'], queryFn: () => api<ModelRow>('/model') })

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

/** Costs money and sends names to the model, so it runs once per question and never again by itself. */
export const explainQuery = (project: string, version: string, question: string, wanted: boolean) =>
  queryOptions({
    queryKey: ['explain', project, version, question],
    queryFn: () => api<Told>(`${at(project)}/explain`, 'POST', { question }),
    enabled: wanted && question !== '',
    staleTime: Infinity,
    retry: false,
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

export const useLogin = (project: string) =>
  useSend(
    (body: NewLogin) => api<Login>(`${at(project)}/hosts`, 'POST', body),
    () => [['hosts']],
  )
export const useLogout = (project: string) =>
  useSend(
    (address: string) => api(`${at(project)}/hosts?address=${encodeURIComponent(address)}`, 'DELETE'),
    () => [['hosts']],
  )

export const useGiveRole = (project: string) =>
  useSend(
    (body: { person: string; role: string }) => api(`${at(project)}/people`, 'POST', body),
    () => [['people'], ['project', project], ['projects']],
  )
export const useSetAdmin = (project: string) =>
  useSend(
    (body: { person: string; admin: boolean }) => api('/people/admin', 'POST', body),
    () => [['people', project]],
  )
export const useRemovePerson = (project: string) =>
  useSend(
    (person: string) => api(`/people?person=${encodeURIComponent(person)}`, 'DELETE'),
    () => [['people', project]],
  )

export interface NewModel {
  address: string
  name: string
  key: string
  ca: string
}
export const useConnectModel = () =>
  useSend(
    (body: NewModel) => api<ModelRow>('/model', 'POST', body),
    () => [['model'], ['project']],
  )
export const useDropModel = () =>
  useSend(
    () => api('/model', 'DELETE'),
    () => [['model'], ['project']],
  )
export const useAllowModel = (project: string) =>
  useSend(
    (on: boolean) => api(`${at(project)}/model`, 'POST', { on }),
    () => [['project', project]],
  )

export const useAddKey = () =>
  useSend(
    (name: string) => api<NewKey>('/keys', 'POST', { name }),
    () => [['keys']],
  )
export const useRemoveKey = () =>
  useSend(
    (key: string) => api(`/keys/${encodeURIComponent(key)}`, 'DELETE'),
    () => [['keys']],
  )

/** Starts the page afresh, so nothing of this person stays in the memory of the browser tab. */
export const useSignOut = () => useMutation({ mutationFn: signOut, onSuccess: () => location.assign('/') })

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

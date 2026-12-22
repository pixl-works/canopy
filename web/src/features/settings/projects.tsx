import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import { Trash2 } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { projectsQuery, useAddProject, useRemoveProject } from '@/api/queries'
import { type ProjectRow } from '@/api/types'
import { count } from '@/lib/words'
import { IconButton } from '@/ui/icon-button'

/** Projects never mix: names, links and answers of one are not visible in another. */
export function Projects({ current, admin }: { current: string; admin: boolean }) {
  const { data = [] } = useQuery(projectsQuery)
  const [name, setName] = useState('')
  const add = useAddProject()
  const remove = useRemoveProject()
  const navigate = useNavigate()
  const create = (event: FormEvent) => {
    event.preventDefault()
    if (!name.trim()) return
    add.mutate(name.trim(), { onSuccess: (made) => void navigate({ to: '/p/$project', params: { project: made.key } }) })
  }
  const drop = (row: ProjectRow) => {
    if (!confirm(`Remove the project ${row.name} and its map? The repos themselves stay as they are.`)) return
    remove.mutate(row.key, { onSuccess: () => (row.key === current ? void navigate({ to: '/' }) : undefined) })
  }
  return (
    <>
      <p className="text-muted mb-3 max-w-[65ch]">Projects are kept apart. Repos are only joined with others in the same project.</p>
      <ul>
        {data.map((row) => (
          <li key={row.key} className="border-line flex items-center gap-3 py-2 not-first:border-t">
            <Link to="/p/$project" params={{ project: row.key }} className="min-w-0 flex-1 py-2">
              <b className="wrap-anywhere">{row.name}</b> <span className="text-muted text-sm">{count(row.repos, 'repo')}</span>
            </Link>
            {admin && <IconButton icon={Trash2} label={`Remove the project ${row.name}`} onClick={() => drop(row)} />}
          </li>
        ))}
      </ul>
      {admin && (
        <form onSubmit={create} className="mt-4 flex flex-wrap gap-2.5">
          <input
            className="field w-auto min-w-0 flex-[1_1_220px]"
            aria-label="Name of the new project"
            placeholder="Name of the new project"
            maxLength={80}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
          <button type="submit" className="btn" disabled={add.isPending}>
            Create
          </button>
        </form>
      )}
      {(add.error ?? remove.error) && <p role="alert">{(add.error ?? remove.error)?.message}</p>}
    </>
  )
}

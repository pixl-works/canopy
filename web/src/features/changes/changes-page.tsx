import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { useState } from 'react'
import { changesQuery } from '@/api/queries'
import { type ChangeList, type Project } from '@/api/types'
import { count } from '@/lib/words'
import { Failure, Notice } from '@/ui/notice'
import { ChangeRow } from './change-row'

export function ChangesPage({ project }: { project: Project }) {
  const { data, error, refetch } = useQuery(changesQuery(project.key, project.version))
  return (
    <main className="relative overflow-auto">
      <div className="page">
        <h2 className="text-2xl">Open changes</h2>
        <p className="text-muted mt-2 max-w-[68ch]">
          Branches that are not merged yet, biggest first. The facts help you decide where to look closely. They are not a prediction of
          bugs.
        </p>
        {error && <Failure error={error} onRetry={() => void refetch()} />}
        {!data && !error && <p className="text-muted mt-6">Comparing the open changes</p>}
        {data && !data.changes.length && (
          <Notice title="No open changes">Every branch Canopy saw is merged or too old. Read the repos again after the next push.</Notice>
        )}
        {data && data.changes.length > 0 && <List project={project} data={data} />}
      </div>
    </main>
  )
}

function List({ project, data }: { project: Project; data: ChangeList }) {
  const [picked, setPicked] = useState<string[]>([])
  const toggle = (id: string) => setPicked(picked.includes(id) ? picked.filter((other) => other !== id) : [...picked, id])
  return (
    <>
      <p className="mt-4">
        {count(data.changes.length, 'open change')}, {count(data.pairs.length, 'pair')} that {data.pairs.length === 1 ? 'meets' : 'meet'}.
        {data.cut > 0 && ` ${data.cut} older ones are not shown.`}
      </p>
      <ul className="mt-2">
        {data.changes.map((look) => (
          <ChangeRow
            key={`${look.repo}/${look.id}`}
            look={look}
            pairs={data.pairs.filter((pair) => pair.a === look.id || pair.b === look.id)}
            picked={picked.includes(look.id)}
            onPick={() => toggle(look.id)}
          />
        ))}
      </ul>
      {picked.length > 0 && (
        <div className="bg-raise shadow-lift sticky bottom-3 mt-4 flex flex-wrap items-center justify-between gap-3 rounded-[14px] p-3 pl-5">
          <span aria-live="polite">{picked.length === 1 ? 'Pick one more to compare' : `${picked.length} picked`}</span>
          {picked.length > 1 && (
            <Link to="/p/$project/parallel" params={{ project: project.key }} search={{ changes: picked }} className="btn go">
              Compare side by side
            </Link>
          )}
        </div>
      )}
    </>
  )
}

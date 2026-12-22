import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { parallelQuery } from '@/api/queries'
import { type Project } from '@/api/types'
import { Failure } from '@/ui/notice'
import { Outcome } from './outcome'
import { type Wanted, plansFrom } from './plan'
import { PlanForm } from './plan-form'

interface Props {
  project: Project
  wanted: Wanted
  onCompare: (wanted: Wanted) => void
}

export function ParallelPage({ project, wanted, onCompare }: Props) {
  const body = plansFrom(wanted)
  const amount = Object.keys(body.plans).length + body.changes.length
  const { data, error, isFetching } = useQuery(parallelQuery(project.key, project.version, body))
  return (
    <main className="relative overflow-auto">
      <div className="page">
        <h2 className="text-2xl">Which work can run side by side?</h2>
        <p className="text-muted mt-2 max-w-[65ch]">
          Name each piece of work and what it will touch: routes, functions or files.{' '}
          <Link to="/p/$project/changes" params={{ project: project.key }} className="text-act font-bold underline underline-offset-3">
            Or pick open changes
          </Link>
        </p>
        <PlanForm key={JSON.stringify(wanted)} wanted={wanted} onCompare={onCompare} />
        {amount === 1 && <p className="mt-6">One more is needed to compare.</p>}
        {amount > 1 && error && <Failure error={error} />}
        {amount > 1 && isFetching && !data && <p className="text-muted mt-6">Comparing</p>}
        {amount > 1 && data && <Outcome found={data} />}
      </div>
    </main>
  )
}

import { createFileRoute } from '@tanstack/react-router'
import { ParallelPage } from '@/features/parallel/parallel-page'
import { type Wanted, readWanted } from '@/features/parallel/plan'
import { useProject } from '@/lib/use-project'

export const Route = createFileRoute('/p/$project/parallel')({
  validateSearch: (search: Record<string, unknown>): Wanted => readWanted(search),
  component: ParallelRoute,
})

function ParallelRoute() {
  const { project } = Route.useParams()
  const navigate = Route.useNavigate()
  return <ParallelPage project={useProject(project)} wanted={Route.useSearch()} onCompare={(search) => void navigate({ search })} />
}

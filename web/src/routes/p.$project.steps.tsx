import { createFileRoute } from '@tanstack/react-router'
import { StepsPage } from '@/features/steps/steps-page'
import { useProject } from '@/lib/use-project'

export const Route = createFileRoute('/p/$project/steps')({
  validateSearch: (search: Record<string, unknown>): { q?: string } => ({ q: typeof search.q === 'string' ? search.q : undefined }),
  component: StepsRoute,
})

function StepsRoute() {
  const { project } = Route.useParams()
  const navigate = Route.useNavigate()
  return <StepsPage project={useProject(project)} question={Route.useSearch().q ?? ''} onAsk={(q) => void navigate({ search: { q } })} />
}

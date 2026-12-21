import { createFileRoute } from '@tanstack/react-router'
import { type Looking, MapPage } from '@/features/map/map-page'
import { useProject } from '@/lib/use-project'

const text = (value: unknown) => (typeof value === 'string' && value ? value : undefined)

export const Route = createFileRoute('/p/$project/')({
  validateSearch: (search: Record<string, unknown>): Looking => ({ q: text(search.q), file: text(search.file), repo: text(search.repo) }),
  component: MapRoute,
})

function MapRoute() {
  const { project } = Route.useParams()
  const navigate = Route.useNavigate()
  return <MapPage key={project} project={useProject(project)} looking={Route.useSearch()} onLook={(search) => void navigate({ search })} />
}

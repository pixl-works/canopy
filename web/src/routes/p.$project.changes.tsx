import { createFileRoute } from '@tanstack/react-router'
import { ChangesPage } from '@/features/changes/changes-page'
import { useProject } from '@/lib/use-project'

export const Route = createFileRoute('/p/$project/changes')({ component: ChangesRoute })

function ChangesRoute() {
  const { project } = Route.useParams()
  return <ChangesPage key={project} project={useProject(project)} />
}

import { createFileRoute } from '@tanstack/react-router'
import { SettingsPage } from '@/features/settings/settings-page'
import { useProject } from '@/lib/use-project'

export const Route = createFileRoute('/p/$project/settings')({ component: SettingsRoute })

function SettingsRoute() {
  const { project } = Route.useParams()
  return <SettingsPage project={useProject(project)} />
}

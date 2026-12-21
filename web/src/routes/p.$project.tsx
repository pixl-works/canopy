import { useQuery } from '@tanstack/react-query'
import { Link, Outlet, createFileRoute } from '@tanstack/react-router'
import { projectQuery } from '@/api/queries'
import { Header } from '@/features/shell/header'
import { Failure } from '@/ui/notice'

export const Route = createFileRoute('/p/$project')({ component: ProjectFrame })

function ProjectFrame() {
  const { project } = Route.useParams()
  const { data, error, refetch } = useQuery(projectQuery(project))
  if (error && !data)
    return (
      <main className="page">
        <Failure error={error} onRetry={() => void refetch()} />
        <Link to="/" className="btn">
          Go to the start
        </Link>
      </main>
    )
  if (!data) return <p className="page text-muted">Loading the project</p>
  return (
    <div className="grid h-dvh grid-rows-[auto_minmax(0,1fr)]">
      <Header project={data} />
      <Outlet />
    </div>
  )
}

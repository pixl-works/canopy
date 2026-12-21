import { useQuery } from '@tanstack/react-query'
import { Navigate, createFileRoute, useNavigate } from '@tanstack/react-router'
import { projectsQuery, useAddProject } from '@/api/queries'
import { AddRepo } from '@/features/start/add-repo'
import { Failure } from '@/ui/notice'

export const Route = createFileRoute('/')({ component: Start })

function Start() {
  const { data, error, refetch } = useQuery(projectsQuery)
  const add = useAddProject()
  const navigate = useNavigate()
  const first = data?.find((project) => project.repos > 0) ?? data?.[0]
  if (first) return <Navigate to="/p/$project" params={{ project: first.key }} replace />
  return (
    <main className="mx-auto grid min-h-dvh max-w-[760px] content-center gap-8 px-5 py-12">
      <header>
        <h1 className="text-[34px]">Canopy</h1>
        <p className="mt-3 max-w-[52ch] text-xl leading-snug">
          See how your repos hang together, what a change can reach, and which work can run side by side.
        </p>
      </header>
      {error && <Failure error={error} onRetry={() => void refetch()} />}
      {data && (
        <AddRepo
          project={async () => (await add.mutateAsync('My code')).key}
          onAdded={(project) => void navigate({ to: '/p/$project', params: { project } })}
        />
      )}
      <p className="text-muted max-w-[60ch] text-sm">
        Everything runs on this machine. Nothing is sent anywhere, and no model is involved.
      </p>
    </main>
  )
}

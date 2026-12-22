import { useQuery } from '@tanstack/react-query'
import { Navigate, createFileRoute, useNavigate } from '@tanstack/react-router'
import { meQuery, projectsQuery, useAddProject } from '@/api/queries'
import { Account } from '@/features/settings/account'
import { AddRepo } from '@/features/start/add-repo'
import { Failure, Notice } from '@/ui/notice'

export const Route = createFileRoute('/')({ component: Start })

function Start() {
  const { data, error, refetch } = useQuery(projectsQuery)
  const { data: me } = useQuery(meQuery)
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
      {data && me && !me.admin && (
        <Notice title="You have no project yet">
          <p>An admin has to give you a role first. Send them this id if they cannot find you by name:</p>
          <p className="code text-ink mt-2 select-all">{me.id}</p>
        </Notice>
      )}
      {data && me?.admin && (
        <AddRepo
          project={async () => (await add.mutateAsync('My code')).key}
          onAdded={(project) => void navigate({ to: '/p/$project', params: { project } })}
        />
      )}
      {me?.shared ? (
        <Account me={me} />
      ) : (
        <p className="text-muted max-w-[60ch] text-sm">
          Everything runs on this machine, and nothing is sent anywhere unless you connect a model yourself.
        </p>
      )}
    </main>
  )
}

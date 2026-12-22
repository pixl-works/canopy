import { useQuery } from '@tanstack/react-query'
import { Outlet, createRootRoute } from '@tanstack/react-router'
import { ApiError } from '@/api/client'
import { meQuery } from '@/api/queries'
import { SignIn } from '@/features/shell/sign-in'
import { Failure } from '@/ui/notice'

export const Route = createRootRoute({
  component: Frame,
  errorComponent: ({ error }) => (
    <main className="page">
      <Failure error={error instanceof Error ? error : new Error(String(error))} onRetry={() => location.reload()} />
    </main>
  ),
  notFoundComponent: () => (
    <main className="page">
      <h1 className="text-2xl">There is no such page</h1>
      <a href="/" className="btn mt-4">
        Go to the start
      </a>
    </main>
  ),
})

function Frame() {
  const { data, error, refetch } = useQuery(meQuery)
  if (error instanceof ApiError && error.status === 401) return <SignIn />
  if (error && !data)
    return (
      <main className="page">
        <Failure error={error} onRetry={() => void refetch()} />
      </main>
    )
  return data ? <Outlet /> : <p className="page text-muted">Loading</p>
}

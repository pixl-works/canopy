import { Outlet, createRootRoute } from '@tanstack/react-router'
import { Failure } from '@/ui/notice'

export const Route = createRootRoute({
  component: Outlet,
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

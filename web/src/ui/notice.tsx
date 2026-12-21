import { type ReactNode } from 'react'

/** A plain message where content would be: nothing here yet, or what went wrong, in the server's own words. */
export function Notice({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div role="status" className="max-w-[62ch] py-6">
      <h2 className="text-xl">{title}</h2>
      {children && <div className="text-muted mt-2">{children}</div>}
    </div>
  )
}

export function Failure({ error, onRetry }: { error: Error; onRetry?: () => void }) {
  return (
    <div role="alert" className="max-w-[62ch] py-6">
      <h2 className="text-xl">That did not work</h2>
      <p className="mt-2 wrap-anywhere">{error.message}</p>
      {onRetry && (
        <button type="button" className="btn mt-4" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  )
}

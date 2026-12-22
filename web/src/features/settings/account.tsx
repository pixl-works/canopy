import { useSignOut } from '@/api/queries'
import { type Me } from '@/api/types'

export function Account({ me }: { me: Me }) {
  const out = useSignOut()
  return (
    <div>
      <p className="mb-3 wrap-anywhere">
        <b>{me.name}</b>
        {me.mail && <span className="text-muted">, {me.mail}</span>}
      </p>
      <button type="button" className="btn" disabled={out.isPending} onClick={() => out.mutate(undefined)}>
        Sign out
      </button>
      {out.error && <p role="alert">{out.error.message}</p>}
    </div>
  )
}

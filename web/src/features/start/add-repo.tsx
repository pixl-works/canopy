import { type FormEvent, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { meQuery, useAddRepo } from '@/api/queries'

interface Props {
  /** The project to add to. On the very first start it is made on the way. */
  project: () => Promise<string>
  onAdded?: (project: string) => void
}

export function AddRepo({ project, onAdded }: Props) {
  const [address, setAddress] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const add = useAddRepo()
  const { data: me } = useQuery(meQuery)

  const send = async (event: FormEvent) => {
    event.preventDefault()
    if (!address.trim()) return
    setBusy(true)
    setError('')
    try {
      const key = await project()
      await add.mutateAsync({ project: key, address: address.trim() })
      setAddress('')
      onAdded?.(key)
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : String(problem))
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={(event) => void send(event)}>
      <label className="block">
        <b className="mb-1.5 block">{me?.shared ? 'Repo' : 'Repo or folder'}</b>
        <span className="flex flex-wrap gap-2.5">
          <input
            value={address}
            onChange={(event) => setAddress(event.target.value)}
            className="field w-auto min-w-0 flex-[1_1_280px]"
            placeholder={me?.shared ? 'https://git.example.com/shop/api.git' : 'https://git.example.com/shop/api.git or ~/code'}
            autoCapitalize="off"
            spellCheck={false}
            aria-describedby="add-help"
          />
          <button type="submit" className="btn go" disabled={busy}>
            {busy ? 'Adding' : 'Add and read'}
          </button>
        </span>
      </label>
      <p id="add-help" className="text-muted mt-2 max-w-[65ch] text-sm">
        A page copied from Bitbucket works too, and a whole Bitbucket project adds all its repos.{' '}
        {me?.shared
          ? 'Private repos need a token, which an admin of this project saves under Git hosts.'
          : 'Private repos use the token saved under Settings, or the login git already has.'}{' '}
        Canopy works on its own copy and keeps names, paths and links, never the code.
      </p>
      {error && (
        <p role="alert" className="text-root mt-2 max-w-[65ch] wrap-anywhere whitespace-pre-wrap">
          {error}
        </p>
      )}
    </form>
  )
}

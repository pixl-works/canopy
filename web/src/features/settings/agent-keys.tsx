import { useQuery } from '@tanstack/react-query'
import { Trash2 } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { keysQuery, useAddKey, useRemoveKey } from '@/api/queries'
import { moment } from '@/lib/words'
import { IconButton } from '@/ui/icon-button'

/** A key lets a coding agent ask in the name of its person. The secret is shown once and never again. */
export function AgentKeys() {
  const { data = [] } = useQuery(keysQuery)
  const [name, setName] = useState('')
  const add = useAddKey()
  const remove = useRemoveKey()
  const create = (event: FormEvent) => {
    event.preventDefault()
    if (name.trim()) add.mutate(name.trim(), { onSuccess: () => setName('') })
  }
  const problem = add.error ?? remove.error
  return (
    <>
      <p className="text-muted mb-3 max-w-[65ch]">
        With a key, your coding agent can ask this Canopy about the projects you can see. It can only look, and the key ends after 90 days.
      </p>
      <ul className="mb-4">
        {data.map((key) => (
          <li key={key.id} className="border-line flex items-center gap-3 py-2 not-first:border-t">
            <div className="min-w-0 flex-1">
              <b className="block wrap-anywhere">{key.name}</b>
              <span className="text-muted text-sm">Ends {moment(key.until)}</span>
            </div>
            <IconButton
              icon={Trash2}
              label={`Delete the key ${key.name}`}
              onClick={() => {
                if (confirm(`Delete the key ${key.name}? The agent that uses it can no longer ask.`)) remove.mutate(key.id)
              }}
            />
          </li>
        ))}
      </ul>
      <form onSubmit={create} className="flex max-w-[65ch] flex-wrap gap-2.5">
        <input
          className="field w-auto min-w-0 flex-[1_1_220px]"
          aria-label="Name of the new key"
          placeholder="What is it for? Like: laptop"
          maxLength={80}
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
        <button type="submit" className="btn" disabled={add.isPending}>
          Create a key
        </button>
      </form>
      {add.data && !problem && (
        <div role="status" className="mt-4 max-w-[65ch]">
          <p className="mb-2">Copy this now. The key is not shown again. For Claude Code, run this line:</p>
          <pre className="code bg-well overflow-auto rounded-[10px] p-3 whitespace-pre-wrap select-all">
            {`claude mcp add --transport http canopy ${location.origin}/mcp --header "Authorization: Bearer ${add.data.secret}"`}
          </pre>
        </div>
      )}
      {problem && (
        <p role="alert" className="text-root mt-3 wrap-anywhere">
          {problem.message}
        </p>
      )}
    </>
  )
}

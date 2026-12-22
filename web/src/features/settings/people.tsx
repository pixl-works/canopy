import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { meQuery, membersQuery, useGiveRole, useRemovePerson, useSetAdmin } from '@/api/queries'
import { type Member } from '@/api/types'
import { moment } from '@/lib/words'

export const ROLES = [
  ['', 'No access'],
  ['look', 'Look and ask'],
  ['manage', 'Manage repos'],
  ['admin', 'Admin'],
] as const

/** Everybody who has signed in once. The login provider knows who they are, the role is given here. */
export function People({ project }: { project: string }) {
  const { data = [], error } = useQuery(membersQuery(project))
  const { data: me } = useQuery(meQuery)
  const [wanted, setWanted] = useState('')
  const give = useGiveRole(project)
  const setAdmin = useSetAdmin(project)
  const remove = useRemovePerson(project)
  const text = wanted.trim().toLowerCase()
  const shown = data.filter((person) => `${person.name} ${person.mail}`.toLowerCase().includes(text))
  const problem = error ?? give.error ?? setAdmin.error ?? remove.error
  return (
    <>
      <p className="text-muted mb-3 max-w-[65ch]">
        People show up here after they have signed in once. Without a role they cannot see that this project exists.
      </p>
      {data.length > 8 && (
        <input
          className="field mb-3 max-w-[420px]"
          aria-label="Find a person"
          placeholder="Find a person"
          value={wanted}
          onChange={(event) => setWanted(event.target.value)}
        />
      )}
      <ul>
        {shown.map((person) => (
          <Row
            key={person.id}
            person={person}
            canopyAdmin={me?.admin ?? false}
            self={person.id === me?.id}
            onRole={(role) => give.mutate({ person: person.id, role })}
            onAdmin={(admin) => setAdmin.mutate({ person: person.id, admin })}
            onRemove={() => remove.mutate(person.id)}
          />
        ))}
      </ul>
      {data.length > 0 && shown.length === 0 && <p className="text-muted py-3">Nobody with that name has signed in yet.</p>}
      {problem && (
        <p role="alert" className="text-root mt-3 max-w-[65ch] wrap-anywhere">
          {problem.message}
        </p>
      )}
    </>
  )
}

interface RowProps {
  person: Member
  canopyAdmin: boolean
  self: boolean
  onRole: (role: string) => void
  onAdmin: (admin: boolean) => void
  onRemove: () => void
}

function Row({ person, canopyAdmin, self, onRole, onAdmin, onRemove }: RowProps) {
  return (
    <li className="border-line flex flex-wrap items-center gap-x-4 gap-y-2 py-3 not-first:border-t">
      <div className="min-w-0 flex-[1_1_240px]">
        <b className="block wrap-anywhere">
          {person.name}
          {self && ' (you)'}
        </b>
        <span className="text-muted block text-sm wrap-anywhere">
          {person.mail && `${person.mail}, `}last signed in {moment(person.seen)}
        </span>
      </div>
      {person.admin ? (
        <span className="text-muted">Admin of the whole Canopy</span>
      ) : (
        <select
          className="field w-auto"
          aria-label={`Role of ${person.name}`}
          value={person.role}
          onChange={(event) => onRole(event.target.value)}
        >
          {ROLES.map(([key, name]) => (
            <option key={key} value={key}>
              {name}
            </option>
          ))}
        </select>
      )}
      {canopyAdmin && !self && (
        <details className="basis-full">
          <summary className="text-muted cursor-pointer py-1 text-sm">For the whole Canopy</summary>
          <div className="mt-2 flex flex-wrap gap-2.5">
            <button
              type="button"
              className="btn"
              onClick={() => {
                if (person.admin || confirm(`Make ${person.name} an admin of the whole Canopy, with every project?`)) onAdmin(!person.admin)
              }}
            >
              {person.admin ? 'Take away admin rights' : 'Make admin of the whole Canopy'}
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => {
                if (confirm(`Remove ${person.name}, with all roles and agent keys? They can sign in again, but start without a role.`))
                  onRemove()
              }}
            >
              Remove this person
            </button>
          </div>
        </details>
      )}
    </li>
  )
}

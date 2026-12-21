import { Plus, X } from 'lucide-react'
import { type FormEvent, useState } from 'react'
import { IconButton } from '@/ui/icon-button'
import { type Wanted, type Work } from './plan'

const EMPTY: Work = { name: '', touches: '' }

export function PlanForm({ wanted, onCompare }: { wanted: Wanted; onCompare: (wanted: Wanted) => void }) {
  const changes = wanted.changes ?? []
  const [works, setWorks] = useState<Work[]>(wanted.works ?? (changes.length ? [] : [EMPTY, EMPTY]))
  const edit = (at: number, part: Partial<Work>) => setWorks(works.map((work, i) => (i === at ? { ...work, ...part } : work)))
  const send = (event: FormEvent) => {
    event.preventDefault()
    const filled = works.filter((work) => work.touches.trim())
    onCompare({ works: filled.length ? filled : undefined, changes: wanted.changes })
  }
  return (
    <form onSubmit={send} className="mt-6">
      {changes.length > 0 && (
        <ul aria-label="Open changes to compare" className="mb-4 flex flex-wrap gap-2">
          {changes.map((id) => (
            <li key={id} className="bg-raise flex items-center rounded-[10px] pl-3.5">
              <b className="wrap-anywhere">{id}</b>
              <IconButton
                icon={X}
                label={`Leave out ${id}`}
                onClick={() => onCompare({ ...wanted, changes: changes.filter((other) => other !== id) })}
              />
            </li>
          ))}
        </ul>
      )}
      {works.map((work, i) => (
        <fieldset key={i} className="mb-3 flex flex-wrap items-end gap-2.5">
          <legend className="sr-only">Piece of work {i + 1}</legend>
          <label className="min-w-0 flex-[1_1_180px]">
            <span className="text-muted mb-1 block text-sm">Name</span>
            <input className="field" value={work.name} placeholder="Login page" onChange={(e) => edit(i, { name: e.target.value })} />
          </label>
          <label className="min-w-0 flex-[3_1_300px]">
            <span className="text-muted mb-1 block text-sm">What it will touch</span>
            <input
              className="field"
              value={work.touches}
              placeholder="GET /api/users, src/app.py"
              autoCapitalize="off"
              spellCheck={false}
              onChange={(e) => edit(i, { touches: e.target.value })}
            />
          </label>
          <IconButton icon={X} label={`Remove piece of work ${i + 1}`} onClick={() => setWorks(works.filter((_, other) => other !== i))} />
        </fieldset>
      ))}
      <div className="mt-4 flex flex-wrap gap-2.5">
        <button type="submit" className="btn go">
          Compare
        </button>
        <button type="button" className="btn" onClick={() => setWorks([...works, EMPTY])}>
          <Plus size={18} aria-hidden /> Add work
        </button>
      </div>
    </form>
  )
}

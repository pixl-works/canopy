import { type Plans } from '@/api/queries'

export interface Work {
  name: string
  touches: string // routes, functions, files; separated by commas or new lines
}

export interface Wanted {
  works?: Work[]
  changes?: string[]
}

export const targetsOf = (touches: string) =>
  touches
    .split(/[,\n]/)
    .map((part) => part.trim())
    .filter(Boolean)

/** What the server compares. Empty rows are left out, and a name used twice stays two pieces of work. */
export function plansFrom({ works = [], changes = [] }: Wanted): Plans {
  const plans: Record<string, string[]> = {}
  works.forEach((work, i) => {
    const targets = targetsOf(work.touches)
    if (!targets.length) return
    const name = work.name.trim() || targets[0] || `Work ${i + 1}`
    plans[name in plans || changes.includes(name) ? `${name} (${i + 1})` : name] = targets
  })
  return { plans, changes }
}

const isWork = (x: unknown): x is Work =>
  typeof x === 'object' && x !== null && 'name' in x && 'touches' in x && typeof x.name === 'string' && typeof x.touches === 'string'

/** The address bar can hold anything, so only take what fits. */
export function readWanted(search: Record<string, unknown>): Wanted {
  const works = Array.isArray(search.works) ? search.works.filter(isWork) : []
  const changes = Array.isArray(search.changes) ? search.changes.filter((x): x is string => typeof x === 'string') : []
  return { works: works.length ? works : undefined, changes: changes.length ? changes : undefined }
}

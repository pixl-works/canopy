import { type Answer } from '@/api/types'

type Root = Answer['roots'][number]

export interface Place {
  first: Root
  ids: number[]
  more: number // other names in the same file that belong to the change
}

/** One card per file. A class brings its methods and constructors along, and a card for each would say the same thing twenty times. */
export function places(roots: Root[]): Place[] {
  const files = new Map<string, Root[]>()
  for (const root of roots) {
    const key = `${root.repo}/${root.path}`
    files.set(key, [...(files.get(key) ?? []), root])
  }
  return [...files.values()].flatMap((own) => {
    const [first] = own
    if (!first) return []
    return [{ first, ids: own.map((root) => root.id), more: new Set(own.map((root) => root.name)).size - 1 }]
  })
}

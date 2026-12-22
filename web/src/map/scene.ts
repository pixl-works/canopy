import { type Answer, type MapData } from '@/api/types'
import { type Layout } from './layout'

export interface Link {
  from: number
  to: number
  crosses: boolean // goes through a route another repo serves
  steps: number
}

/** What an answer lights up, as files. */
export interface Lit {
  files: Map<number, number> // file -> steps away
  roots: Set<number>
  links: Link[]
}

export interface Scene {
  map: MapData
  layout: Layout
  lit: Lit | null
  focus: ReadonlySet<number> | null
}

/** Places a model mentioned. No lines between them, because the map does not vouch for its sentences. */
export function lightPlaces(files: number[]): Lit | null {
  const known = files.filter((file) => file >= 0)
  return known.length ? { files: new Map(known.map((file) => [file, 1])), roots: new Set(), links: [] } : null
}

export function lightUp(answer: Answer | null): Lit | null {
  if (!answer || answer.kind === 'none' || !answer.roots.length) return null
  const files = new Map(answer.roots.map((root) => [root.file, 0]))
  const roots = new Set(files.keys())
  const home = new Map([...answer.roots, ...answer.hits].map((symbol) => [symbol.id, symbol.file]))
  const links = new Map<string, Link>()
  for (const hit of answer.hits) {
    const from = home.get(hit.via) ?? hit.file
    if (!files.has(hit.file)) files.set(hit.file, hit.steps)
    const key = `${from}>${hit.file}`
    if (from !== hit.file && !links.has(key)) links.set(key, { from, to: hit.file, crosses: hit.route !== '', steps: hit.steps })
  }
  return { files, roots, links: [...links.values()] }
}

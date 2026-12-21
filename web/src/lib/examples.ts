import { type MapData } from '@/api/types'
import { fileName } from './words'

export const whatBreaks = (target: string) => `What breaks if I change ${target}?`

/** Questions that have an answer in this very project. */
export function examplesFor(map: MapData): string[] {
  const out: string[] = []
  const routes = map.between.flatMap((link) => link.routes)
  const busiest = routes.sort((a, b) => b.callers.length - a.callers.length || a.label.length - b.label.length)[0]
  if (busiest) out.push(whatBreaks(busiest.label))
  const pair = [...map.between].sort((a, b) => b.routes.length - a.routes.length)[0]
  if (pair) out.push(`How does ${pair.user} connect to ${pair.used}?`)
  const tallest = map.files.filter((file) => !file.test).sort((a, b) => b.height - a.height)[0]
  if (!busiest && tallest) out.push(whatBreaks(fileName(tallest.path)))
  out.push('What does everything lean on?')
  if (map.repos.some((repo) => repo.routes)) out.push('Which routes does nobody call?')
  return out
}

import { type Answer, type HitRow } from '@/api/types'

/** The way from a hit back to what was changed, nearest to the change first. */
export function trailOf(answer: Pick<Answer, 'hits'>, id: number): HitRow[] {
  const known = new Map(answer.hits.map((hit) => [hit.id, hit]))
  const way: HitRow[] = []
  for (let hit = known.get(id); hit && !way.includes(hit); hit = known.get(hit.via)) way.push(hit)
  return way.reverse()
}

export function filesOnTrail(answer: Answer, id: number): Set<number> {
  return new Set([...answer.roots.map((root) => root.file), ...trailOf(answer, id).map((hit) => hit.file)])
}

export const stepsAway = (steps: number) => (steps === 1 ? 'direct' : `${steps} steps`)

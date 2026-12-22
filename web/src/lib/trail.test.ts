import { expect, it } from 'vitest'
import { type HitRow } from '@/api/types'
import { trailOf } from './trail'

const hit = (id: number, via: number): HitRow => ({
  id,
  via,
  name: `n${id}`,
  kind: 'function',
  repo: 'shop',
  path: 'a.py',
  line: 1,
  file: 0,
  test: false,
  steps: 1,
  route: '',
  sure: true,
})

it('walks from the change to the hit, and stops when hits point at each other', () => {
  expect(trailOf({ hits: [hit(2, 1), hit(3, 2), hit(4, 3)] }, 4).map((h) => h.id)).toEqual([2, 3, 4])
  expect(trailOf({ hits: [hit(2, 3), hit(3, 2)] }, 3).map((h) => h.id)).toEqual([2, 3])
})

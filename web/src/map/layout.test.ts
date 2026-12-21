import { describe, expect, it } from 'vitest'
import { type MapData } from '@/api/types'
import { layOut } from './layout'

const repo = (name: string) => ({
  name,
  branch: 'main',
  commit: 'abc',
  read_at: '',
  files: 0,
  symbols: 0,
  routes: 0,
  languages: [],
  notes: [],
})

function project(sizes: number[], links: [number, number][] = []): Pick<MapData, 'repos' | 'files' | 'between'> {
  return {
    repos: sizes.map((_, i) => repo(`repo-${i}`)),
    files: sizes.flatMap((size, i) => Array.from({ length: size }, (_, n) => ({ repo: i, path: `${n}.py`, height: n % 7, test: false }))),
    between: links.map(([a, b]) => ({ user: `repo-${a}`, used: `repo-${b}`, packages: ['shared'], routes: [] })),
  }
}

describe('layOut', () => {
  it.each([[[40]], [[300, 20, 60]], [Array.from({ length: 80 }, (_, i) => 5 + i * 3)]])('keeps repos apart', (sizes) => {
    const { crowns } = layOut(project(sizes))
    for (const a of crowns)
      for (const b of crowns) if (a !== b) expect(Math.hypot(a.x - b.x, a.y - b.y)).toBeGreaterThan(a.radius + b.radius)
  })

  it('puts linked repos closer than strangers', () => {
    const { crowns } = layOut(project([200, 50, 50, 50, 50, 50, 50, 50], [[0, 7]]))
    const away = crowns.map((crown) => Math.hypot(crown.x, crown.y))
    expect(away[7]).toBeLessThanOrEqual(Math.min(...away.slice(1, 7)))
  })

  it('counts both directions between two repos as one line', () => {
    const both = project(
      [3, 3],
      [
        [0, 1],
        [1, 0],
      ],
    )
    expect(layOut(both).bridges).toEqual([{ a: 0, b: 1, label: '2 packages' }])
  })

  it('gives the same picture every time, and copes with nothing', () => {
    const data = project([30, 12, 9], [[0, 2]])
    expect(layOut(data)).toEqual(layOut(data))
    expect(layOut(project([]))).toEqual({ crowns: [], bridges: [], at: [] })
  })
})

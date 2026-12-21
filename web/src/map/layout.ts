import { type MapData } from '@/api/types'

export interface Crown {
  name: string
  index: number
  files: number[]
  radius: number
  x: number
  y: number
}

/** A line between two repos that share routes or packages. */
export interface Bridge {
  a: number
  b: number
  label: string
}

export interface Layout {
  crowns: Crown[]
  bridges: Bridge[]
  at: [number, number][] // where each file sits
}

const GOLDEN = Math.PI * (3 - Math.sqrt(5))
const SPACE = 11 // between two files
const GAP = 150 // between two repos, wide enough for a label on the line

/** Every repo is a tree crown, the files most others lean on in the middle. The same data always gives the same picture. */
export function layOut(map: Pick<MapData, 'repos' | 'files' | 'between'>, tall = false): Layout {
  const own: number[][] = map.repos.map(() => [])
  map.files.forEach((file, i) => own[file.repo]?.push(i))
  const height = (i: number) => map.files[i]?.height ?? 0
  const crowns = map.repos.map((repo, index): Crown => {
    const files = (own[index] ?? []).sort((a, b) => height(b) - height(a) || a - b)
    return { name: repo.name, index, files, radius: SPACE * Math.sqrt(files.length) + 14, x: 0, y: 0 }
  })
  const bridges = bridgesOf(map)
  place(crowns, bridges, tall ? [1.5, 1] : [1, 1.5])
  const at: [number, number][] = map.files.map(() => [0, 0])
  for (const crown of crowns) {
    crown.files.forEach((file, n) => {
      const away = SPACE * Math.sqrt(n + 0.4)
      at[file] = [crown.x + away * Math.cos(n * GOLDEN), crown.y + away * Math.sin(n * GOLDEN)]
    })
  }
  return { crowns, bridges, at }
}

function bridgesOf(map: Pick<MapData, 'repos' | 'between'>): Bridge[] {
  const index = new Map(map.repos.map((repo, i) => [repo.name, i]))
  const found = new Map<string, { a: number; b: number; routes: number; packages: number }>()
  for (const link of map.between) {
    const [a, b] = [index.get(link.user) ?? -1, index.get(link.used) ?? -1].sort((x, y) => x - y) as [number, number]
    if (a < 0 || a === b) continue
    const line = found.get(`${a}-${b}`) ?? { a, b, routes: 0, packages: 0 }
    line.routes += link.routes.length
    line.packages += link.packages.length
    found.set(`${a}-${b}`, line)
  }
  return [...found.values()].map(({ a, b, routes, packages }) => ({ a, b, label: labelOf(routes, packages) }))
}

function labelOf(routes: number, packages: number) {
  if (routes) return `${routes} ${routes === 1 ? 'route' : 'routes'}`
  return `${packages} ${packages === 1 ? 'package' : 'packages'}`
}

/** Biggest repo first, then each next one touching the group, as near as possible to the repos it is linked with. */
function place(crowns: Crown[], bridges: Bridge[], price: [number, number]) {
  const linked = (a: Crown, b: Crown) => bridges.some((x) => (x.a === a.index && x.b === b.index) || (x.b === a.index && x.a === b.index))
  const waiting = [...crowns].sort((a, b) => b.radius - a.radius || a.name.localeCompare(b.name))
  const placed: Crown[] = []
  while (waiting.length) {
    const next = Math.max(
      0,
      waiting.findIndex((crown) => placed.some((other) => linked(crown, other))),
    )
    const [crown] = waiting.splice(next, 1)
    if (!crown) return
    if (placed.length) {
      const friends = placed.filter((other) => linked(crown, other))
      const spot = bestSpot(crown, placed, friends.length ? friends : placed, price)
      crown.x = spot[0]
      crown.y = spot[1]
    }
    placed.push(crown)
  }
}

function bestSpot(crown: Crown, placed: Crown[], near: Crown[], price: [number, number]): [number, number] {
  const turns = placed.length > 60 ? 10 : 36
  let best: [number, number] = [0, 0]
  let least = Infinity
  for (const other of placed) {
    for (let turn = 0; turn < turns; turn++) {
      const angle = (turn / turns) * 2 * Math.PI
      const away = other.radius + crown.radius + GAP
      const x = other.x + away * Math.cos(angle)
      const y = other.y + away * Math.sin(angle)
      const far = cost(x, y, near, price) + 0.3 * cost(x, y, placed, price)
      if (far < least && placed.every((p) => Math.hypot(p.x - x, p.y - y) >= p.radius + crown.radius + GAP - 1)) {
        least = far
        best = [x, y]
      }
    }
  }
  return best
}

/** Average distance. Screens are wide and phones are tall, so one direction costs more than the other. */
const cost = (x: number, y: number, to: Crown[], [wide, high]: [number, number]) =>
  to.reduce((sum, p) => sum + Math.hypot((p.x - x) * wide, (p.y - y) * high), 0) / to.length

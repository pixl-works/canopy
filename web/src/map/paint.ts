import { fileName } from '@/lib/words'
import { type Palette } from './palette'
import { type Scene } from './scene'

export interface Camera {
  k: number
  x: number
  y: number
}

export interface Frame {
  ctx: CanvasRenderingContext2D
  scene: Scene
  colours: Palette
  camera: Camera
  width: number
  height: number
  hover: number
  reach: number // steps shown so far while the answer spreads out
  quiet: boolean // a small picture without file names
}

type Point = [number, number]
const TURN = Math.PI * 2

export const dotSize = (height: number) => 2.6 + Math.min(6, Math.sqrt(height) * 0.85)

const spot = (f: Frame, file: number): Point => {
  const [x, y] = f.scene.layout.at[file] ?? [0, 0]
  return [x * f.camera.k + f.camera.x, y * f.camera.k + f.camera.y]
}

export function paint(f: Frame) {
  f.ctx.clearRect(0, 0, f.width, f.height)
  crowns(f)
  if (!f.scene.lit) bridges(f)
  f.scene.map.files.forEach((_, i) => {
    if (!f.scene.lit?.files.has(i)) restingDot(f, i)
  })
  f.ctx.globalAlpha = 1
  links(f)
  litDots(f)
  labels(f)
}

function crowns({ ctx, scene, colours, camera }: Frame) {
  ctx.fillStyle = colours.crown
  for (const crown of scene.layout.crowns) {
    ctx.beginPath()
    ctx.arc(crown.x * camera.k + camera.x, crown.y * camera.k + camera.y, (crown.radius + 6) * camera.k, 0, TURN)
    ctx.fill()
  }
}

/** The line runs from edge to edge, so it never hides a file. */
function bridgeEnds(f: Frame, a: number, b: number): [Point, Point] | null {
  const [from, to] = [f.scene.layout.crowns[a], f.scene.layout.crowns[b]]
  if (!from || !to) return null
  const far = Math.hypot(to.x - from.x, to.y - from.y) || 1
  const [dx, dy] = [(to.x - from.x) / far, (to.y - from.y) / far]
  const on = (x: number, y: number): Point => [x * f.camera.k + f.camera.x, y * f.camera.k + f.camera.y]
  const [one, two] = [from.radius + 6, to.radius + 6]
  return [on(from.x + dx * one, from.y + dy * one), on(to.x - dx * two, to.y - dy * two)]
}

function bridges(f: Frame) {
  f.ctx.strokeStyle = f.colours.cross
  f.ctx.lineWidth = 2.5
  f.ctx.lineCap = 'round'
  for (const bridge of f.scene.layout.bridges) {
    const ends = bridgeEnds(f, bridge.a, bridge.b)
    if (!ends) continue
    f.ctx.beginPath()
    f.ctx.moveTo(...ends[0])
    f.ctx.lineTo(...ends[1])
    f.ctx.stroke()
  }
}

function restingDot(f: Frame, i: number) {
  const file = f.scene.map.files[i]
  if (!file) return
  const [x, y] = spot(f, i)
  if (x < -20 || y < -20 || x > f.width + 20 || y > f.height + 20) return
  f.ctx.globalAlpha = f.scene.lit ? 0.28 : 1
  const size = dotSize(file.height) * f.camera.k
  const colour = f.colours.ofHeight(file.height)
  if (file.test) ring(f.ctx, x, y, size, colour)
  else dot(f.ctx, x, y, size, colour)
}

function dot(ctx: CanvasRenderingContext2D, x: number, y: number, size: number, colour: string) {
  ctx.beginPath()
  ctx.arc(x, y, Math.max(1, size), 0, TURN)
  ctx.fillStyle = colour
  ctx.fill()
}

function ring(ctx: CanvasRenderingContext2D, x: number, y: number, size: number, colour: string) {
  ctx.beginPath()
  ctx.arc(x, y, Math.max(1, size - 0.6), 0, TURN)
  ctx.strokeStyle = colour
  ctx.lineWidth = Math.max(1, Math.min(1.6, size / 2.2))
  ctx.stroke()
}

function links(f: Frame) {
  const { ctx, colours, scene } = f
  for (const link of scene.lit?.links ?? []) {
    if (link.steps > f.reach + 0.5) continue
    const [x1, y1] = spot(f, link.from)
    const [x2, y2] = spot(f, link.to)
    const [dx, dy] = [x2 - x1, y2 - y1]
    ctx.globalAlpha = scene.focus && !(scene.focus.has(link.from) && scene.focus.has(link.to)) ? 0.12 : 1
    ctx.strokeStyle = link.crosses ? colours.cross : colours.link
    ctx.lineWidth = link.crosses ? 2.5 : 1.25
    ctx.beginPath()
    ctx.moveTo(x1, y1)
    ctx.quadraticCurveTo(x1 + dx / 2 - dy * 0.16, y1 + dy / 2 + dx * 0.16, x2, y2)
    ctx.stroke()
  }
  ctx.globalAlpha = 1
}

function litDots(f: Frame) {
  const { lit, focus } = f.scene
  if (!lit) return
  for (const [file, steps] of lit.files) {
    if (steps > f.reach) continue
    const size = Math.max(4.5, dotSize(f.scene.map.files[file]?.height ?? 0) * f.camera.k)
    f.ctx.globalAlpha = focus && !focus.has(file) ? 0.3 : 1
    dot(f.ctx, ...spot(f, file), size, lit.roots.has(file) ? f.colours.root : f.colours.hit)
    f.ctx.strokeStyle = f.colours.ground
    f.ctx.lineWidth = 1.5
    f.ctx.stroke()
  }
  f.ctx.globalAlpha = 1
}

type Box = [number, number, number, number]
type Put = (text: string, x: number, y: number, style: { bold?: boolean; size: number; colour?: string; force?: boolean }) => void

/** Labels never cover each other: whoever comes first keeps the place. */
function writer(f: Frame): Put {
  const taken: Box[] = []
  const hits = (b: Box) => taken.some((o) => b[0] < o[2] && b[2] > o[0] && b[1] < o[3] && b[3] > o[1])
  const outside = (b: Box) => b[0] < 2 || b[2] > f.width - 2 || b[1] < 2 || b[3] > f.height - 2
  return (text, x, y, { bold = false, size, colour = f.colours.ink, force = false }) => {
    const { ctx } = f
    ctx.font = `${bold ? 700 : 400} ${size}px ${f.colours.face}`
    const wide = ctx.measureText(text).width / 2 + 4
    const box: Box = [x - wide, y - size - 1, x + wide, y + 5]
    if (!force && (outside(box) || hits(box))) return
    taken.push(box)
    ctx.textAlign = 'center'
    ctx.lineJoin = 'round'
    ctx.strokeStyle = f.colours.ground
    ctx.lineWidth = 4
    ctx.strokeText(text, x, y)
    ctx.fillStyle = colour
    ctx.fillText(text, x, y)
  }
}

function labels(f: Frame) {
  const { scene, camera } = f
  const put = writer(f)
  const small = f.width < 520
  const above = (file: number, least = 0) => Math.max(least, dotSize(scene.map.files[file]?.height ?? 0) * camera.k)
  const name = (file: number) => fileName(scene.map.files[file]?.path ?? '')
  if (f.hover >= 0) {
    const [x, y] = spot(f, f.hover)
    put(name(f.hover), x, y - above(f.hover) - 9, { bold: true, size: 13, force: true })
  }
  for (const crown of scene.layout.crowns) {
    const y = (crown.y - crown.radius - 14) * camera.k + camera.y
    put(crown.name, crown.x * camera.k + camera.x, y, { bold: true, size: small ? 13 : 15 })
  }
  if (!scene.lit) return bridgeLabels(f, put)
  if (f.quiet) return
  const near = [...scene.lit.files].sort((a, b) => a[1] - b[1]).slice(0, small ? 7 : 16)
  for (const [file] of near) {
    const [x, y] = spot(f, file)
    put(name(file), x, y - above(file, 5) - 7, { size: 12 })
  }
}

/** Above a flat line, beside a steep one. */
function bridgeLabels(f: Frame, put: Put) {
  for (const bridge of f.scene.layout.bridges) {
    const ends = bridgeEnds(f, bridge.a, bridge.b)
    if (!ends) continue
    const [[x1, y1], [x2, y2]] = ends
    const steep = Math.abs(y2 - y1) > Math.abs(x2 - x1)
    const [x, y] = [(x1 + x2) / 2 + (steep ? 38 : 0), (y1 + y2) / 2 + (steep ? 4 : -9)]
    put(bridge.label, x, y, { size: 13, colour: f.colours.cross, bold: true })
  }
}

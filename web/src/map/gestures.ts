import { type Stage } from './stage'

type Point = [number, number]
interface Picks {
  file: (file: number) => void
  repo: (name: string) => void
}

/** Mouse, touch and pen: drag to move, pinch or wheel to zoom, tap to pick. */
class Hands {
  private readonly down = new Map<number, Point>()
  private travelled = 0
  private pinch = 0
  private readonly canvas: HTMLCanvasElement
  private readonly stage: Stage
  private readonly pick: () => Picks

  constructor(canvas: HTMLCanvasElement, stage: Stage, pick: () => Picks) {
    this.canvas = canvas
    this.stage = stage
    this.pick = pick
  }

  private at(event: MouseEvent): Point {
    const box = this.canvas.getBoundingClientRect()
    return [event.clientX - box.left, event.clientY - box.top]
  }

  hover(file: number) {
    if (file === this.stage.hover) return
    this.stage.hover = file
    this.canvas.style.cursor = file >= 0 ? 'pointer' : 'grab'
    this.stage.draw()
  }

  wheel(event: WheelEvent) {
    event.preventDefault()
    this.stage.zoom(Math.exp(-event.deltaY * 0.0016), ...this.at(event))
  }

  press(event: PointerEvent) {
    this.stage.stop()
    this.canvas.setPointerCapture(event.pointerId)
    this.down.set(event.pointerId, this.at(event))
    this.travelled = 0
    this.pinch = 0
  }

  drag(event: PointerEvent) {
    const [now, was] = [this.at(event), this.down.get(event.pointerId)]
    if (!was) return this.hover(this.stage.fileAt(...now))
    this.down.set(event.pointerId, now)
    this.travelled += Math.hypot(now[0] - was[0], now[1] - was[1])
    if (this.down.size === 1) this.stage.move(now[0] - was[0], now[1] - was[1])
    else this.spread()
  }

  private spread() {
    const [a, b] = [...this.down.values()]
    if (!a || !b) return
    this.travelled = 99 // two fingers never pick
    const wide = Math.hypot(a[0] - b[0], a[1] - b[1])
    if (this.pinch) this.stage.zoom(wide / this.pinch, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    this.pinch = wide
  }

  release(event: PointerEvent) {
    const start = this.down.get(event.pointerId)
    this.down.delete(event.pointerId)
    this.pinch = 0
    if (!start || this.travelled > 6 || event.type !== 'pointerup') return
    const file = this.stage.fileAt(...start)
    const repo = this.stage.repoAt(...start)
    this.hover(file)
    if (file >= 0) this.pick().file(file)
    else if (repo) this.pick().repo(repo)
  }
}

/** Returns the way to undo it. */
export function listen(canvas: HTMLCanvasElement, stage: Stage, pick: () => Picks) {
  const hands = new Hands(canvas, stage, pick)
  const on = new AbortController()
  const { signal } = on
  canvas.style.touchAction = 'none'
  canvas.style.cursor = 'grab'
  canvas.addEventListener('wheel', (event) => hands.wheel(event), { passive: false, signal })
  canvas.addEventListener('pointerdown', (event) => hands.press(event), { signal })
  canvas.addEventListener('pointermove', (event) => hands.drag(event), { signal })
  canvas.addEventListener('pointerup', (event) => hands.release(event), { signal })
  canvas.addEventListener('pointercancel', (event) => hands.release(event), { signal })
  canvas.addEventListener('pointerleave', () => hands.hover(-1), { signal })
  return () => on.abort()
}

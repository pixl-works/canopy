import { type Palette, readPalette } from './palette'
import { type Camera, paint } from './paint'
import { type Scene } from './scene'

/** Space other things cover: top, right, bottom, left. */
export type Insets = [number, number, number, number]
export interface StageOptions {
  quiet?: boolean
  insets: (width: number, height: number) => Insets
}

const FAR = 99

/** One canvas with a camera: fits what matters into the free space and glides there. */
export class Stage {
  hover = -1
  scene: Scene | null = null
  width = 0
  height = 0
  camera: Camera = { k: 1, x: 0, y: 0 }
  private readonly ctx: CanvasRenderingContext2D | null
  private readonly canvas: HTMLCanvasElement
  private readonly options: StageOptions
  private colours: Palette
  private moving = 0
  private reach = FAR
  private moved = false // the person moved the map, so a resize must not take it away again

  constructor(canvas: HTMLCanvasElement, options: StageOptions) {
    this.canvas = canvas
    this.options = options
    this.ctx = canvas.getContext('2d')
    this.colours = readPalette()
  }

  recolour() {
    this.colours = readPalette()
    this.draw()
  }

  resize() {
    const { width, height } = this.canvas.getBoundingClientRect()
    if (!width || !height) return
    const sharp = Math.min(devicePixelRatio || 1, 2)
    this.canvas.width = Math.round(width * sharp)
    this.canvas.height = Math.round(height * sharp)
    this.width = width
    this.height = height
    this.ctx?.setTransform(sharp, 0, 0, sharp, 0, 0)
    if (this.moved) this.draw()
    else this.fit(false)
  }

  show(scene: Scene, refit: boolean) {
    const first = !this.scene
    this.scene = scene
    if (refit) this.fit(!first)
    else this.draw()
  }

  draw() {
    if (!this.ctx || !this.scene || !this.width) return
    const { ctx, scene, colours, camera, width, height, hover, reach } = this
    paint({ ctx, scene, colours, camera, width, height, hover, reach, quiet: this.options.quiet ?? false })
  }

  stop() {
    cancelAnimationFrame(this.moving)
    this.reach = FAR
  }

  move(dx: number, dy: number) {
    this.moved = true
    this.camera = { ...this.camera, x: this.camera.x + dx, y: this.camera.y + dy }
    this.draw()
  }

  zoom(by: number, x = this.width / 2, y = this.height / 2) {
    this.stop()
    this.moved = true
    const k = Math.max(0.02, Math.min(7, this.camera.k * by))
    const grown = k / this.camera.k
    this.camera = { k, x: x - (x - this.camera.x) * grown, y: y - (y - this.camera.y) * grown }
    this.draw()
  }

  private target(): Camera {
    const [left, top, right, bottom] = this.bounds()
    const [t, r, b, l] = this.options.insets(this.width, this.height)
    const [wide, high] = [Math.max(60, this.width - l - r), Math.max(60, this.height - t - b)]
    const k = Math.min(wide / (right - left), high / (bottom - top), 2.4)
    return { k, x: l + wide / 2 - (k * (left + right)) / 2, y: t + high / 2 - (k * (top + bottom)) / 2 }
  }

  /** Circles that have to be visible. A small picture shows whole repos, the big map goes as close as the answer allows. */
  private circles(): [number, number, number][] {
    if (!this.scene) return []
    const { layout, lit, map } = this.scene
    const files = [...(lit?.files.keys() ?? [])]
    if (files.length && !this.options.quiet) return files.map((file) => [...(layout.at[file] ?? [0, 0]), 30] as [number, number, number])
    const homes = new Set(files.map((file) => map.files[file]?.repo))
    return layout.crowns.filter((c) => !files.length || homes.has(c.index)).map((c) => [c.x, c.y, c.radius + 24])
  }

  private bounds(): [number, number, number, number] {
    const circles = this.circles()
    if (!circles.length) return [-100, -100, 100, 100]
    return [
      Math.min(...circles.map(([x, , r]) => x - r)),
      Math.min(...circles.map(([, y, r]) => y - r)),
      Math.max(...circles.map(([x, , r]) => x + r)),
      Math.max(...circles.map(([, y, r]) => y + r)),
    ]
  }

  fit(glide = true) {
    if (!this.width || !this.scene) return
    this.stop()
    this.moved = false
    const [from, to] = [this.camera, this.target()]
    if (!glide || matchMedia('(prefers-reduced-motion: reduce)').matches) {
      this.camera = to
      return this.draw()
    }
    const start = performance.now()
    const step = (now: number) => {
      const done = Math.min(1, (now - start) / 900)
      const ease = 1 - (1 - Math.min(1, done * 1.8)) ** 4
      const between = (a: number, b: number) => a + (b - a) * ease
      this.camera = { k: between(from.k, to.k), x: between(from.x, to.x), y: between(from.y, to.y) }
      this.reach = done < 1 ? done * 5 : FAR
      this.draw()
      if (done < 1) this.moving = requestAnimationFrame(step)
    }
    this.moving = requestAnimationFrame(step)
  }

  fileAt(x: number, y: number) {
    let best = -1
    let least = 14 ** 2
    this.scene?.layout.at.forEach(([fx, fy], i) => {
      const far = (fx * this.camera.k + this.camera.x - x) ** 2 + (fy * this.camera.k + this.camera.y - y) ** 2
      if (far < least) {
        least = far
        best = i
      }
    })
    return best
  }

  repoAt(x: number, y: number) {
    const [mx, my] = [(x - this.camera.x) / this.camera.k, (y - this.camera.y) / this.camera.k]
    return this.scene?.layout.crowns.find((c) => Math.hypot(c.x - mx, c.y - my) < c.radius + 30)?.name ?? null
  }
}

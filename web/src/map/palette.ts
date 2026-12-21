type Rgb = [number, number, number]

export interface Palette {
  ink: string
  ground: string
  crown: string
  root: string
  hit: string
  link: string
  cross: string
  face: string
  ofHeight: (height: number) => string
}

const parse = (hex: string): Rgb => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as Rgb

/** The canvas uses the same colours as the page, read again whenever the theme changes. */
export function readPalette(): Palette {
  const style = getComputedStyle(document.documentElement)
  const read = (name: string) => style.getPropertyValue(`--${name}`).trim()
  const ramp = [0, 1, 2, 3, 4].map((i) => parse(read(`h${i}`) || '#888888'))
  return {
    ink: read('ink'),
    ground: read('ground'),
    crown: read('crown'),
    root: read('root'),
    hit: read('hit'),
    link: read('link'),
    cross: read('cross'),
    face: read('face'),
    ofHeight: (height) => {
      const v = Math.min(1, Math.log2(1 + height) / 6) * 4
      const step = Math.min(3, Math.floor(v))
      const [from, to] = [ramp[step] ?? [0, 0, 0], ramp[step + 1] ?? [0, 0, 0]]
      return `rgb(${from.map((x, i) => Math.round(x + ((to[i] ?? x) - x) * (v - step))).join(' ')})`
    },
  }
}

import { type HitRow } from '@/api/types'

const SVG = 'http://www.w3.org/2000/svg'

/** Draws a curve from every card to the one it uses. Measured from the page, because cards grow with their text. */
export function drawWires(svg: SVGSVGElement, hits: HitRow[], on: ReadonlySet<number> | null) {
  const home = svg.getBoundingClientRect()
  const card = (id: number) => svg.parentElement?.querySelector(`[data-node~="${id}"]`)?.getBoundingClientRect()
  const lines = hits.flatMap((hit) => {
    const [from, to] = [card(hit.via), card(hit.id)]
    if (!from || !to) return []
    const [x1, y1] = [from.right - home.left, from.top + from.height / 2 - home.top]
    const [x2, y2] = [to.left - home.left, to.top + to.height / 2 - home.top]
    const middle = (x1 + x2) / 2
    const line = document.createElementNS(SVG, 'path')
    line.setAttribute('d', `M${x1} ${y1}C${middle} ${y1} ${middle} ${y2} ${x2} ${y2}`)
    line.setAttribute('fill', 'none')
    line.setAttribute('stroke', hit.route ? 'var(--cross)' : 'var(--link)')
    line.setAttribute('stroke-width', hit.route ? '2.5' : '1.5')
    line.setAttribute('opacity', !on || (on.has(hit.id) && on.has(hit.via)) ? '1' : '0.15')
    return [line]
  })
  svg.replaceChildren(...lines)
}

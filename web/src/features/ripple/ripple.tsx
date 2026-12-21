import clsx from 'clsx'
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { type Answer } from '@/api/types'
import { trailOf } from '@/lib/trail'
import { shortPath } from '@/lib/words'
import { Column } from './column'
import { drawWires } from './wires'

interface Props {
  answer: Answer
  picked: number | null
  onPick: (id: number | null) => void
}

/** The change on the left, then everything it can reach, one column per step. */
export function Ripple({ answer, picked, onPick }: Props) {
  const wires = useRef<SVGSVGElement>(null)
  const [opened, setOpened] = useState(0) // redraw after a list grew
  const on = useMemo(
    () => (picked === null ? null : new Set([...answer.roots.map((r) => r.id), ...trailOf(answer, picked).map((h) => h.id)])),
    [answer, picked],
  )
  const steps = [...new Set(answer.hits.map((hit) => hit.steps))].sort((a, b) => a - b)

  useLayoutEffect(() => {
    if (wires.current) drawWires(wires.current, answer.hits, on)
  }, [answer, on, opened])
  useEffect(() => {
    const svg = wires.current
    if (!svg) return
    const size = new ResizeObserver(() => drawWires(svg, answer.hits, on))
    size.observe(svg)
    return () => size.disconnect()
  }, [answer, on])

  return (
    <div
      className={clsx(
        'flow relative grid gap-6 min-[900px]:[grid-template-columns:repeat(var(--n),minmax(0,1fr))] min-[900px]:items-start min-[900px]:gap-x-[clamp(28px,4vw,68px)]',
        on && 'picked',
      )}
      style={{ '--n': steps.length + 1 } as React.CSSProperties}
    >
      <svg ref={wires} aria-hidden className="pointer-events-none absolute inset-0 size-full overflow-visible max-[899px]:hidden" />
      <section className="relative min-w-0">
        <h3 className="mb-2 text-base">Your change</h3>
        {answer.roots.slice(0, 8).map((root) => (
          <div key={root.id}>
            <h4 className="text-muted mt-3 mb-1 text-[13px] font-normal">{root.repo}</h4>
            <button type="button" className="node root" data-node={root.id} onClick={() => onPick(null)}>
              <b>{root.name}</b>
              <span title={`${root.path}:${root.line}`}>{shortPath(root.path)}</span>
            </button>
          </div>
        ))}
        {answer.roots.length > 8 && <p className="text-muted text-sm">and {answer.roots.length - 8} more in the same place</p>}
      </section>
      {steps.map((step) => (
        <Column
          key={step}
          step={step}
          hits={answer.hits.filter((hit) => hit.steps === step)}
          on={on}
          onPick={(id) => onPick(picked === id ? null : id)}
          onOpened={() => setOpened(opened + 1)}
        />
      ))}
    </div>
  )
}

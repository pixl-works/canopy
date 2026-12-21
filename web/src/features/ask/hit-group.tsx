import { useState } from 'react'
import { type Answer, type HitRow } from '@/api/types'
import { stepsAway, trailOf } from '@/lib/trail'

interface Props {
  answer: Answer
  repo: string
  total: number
  open: number | null
  onOpen: (id: number | null) => void
}

export function HitGroup({ answer, repo, total, open, onOpen }: Props) {
  const [all, setAll] = useState(false)
  const hits = answer.hits.filter((hit) => hit.repo === repo)
  const shown = all ? hits : hits.slice(0, 6)
  return (
    <section className="mt-5">
      <h3 className="mb-1 flex justify-between gap-3 text-[15px]">
        {repo} <span className="text-muted font-normal">{total}</span>
      </h3>
      {shown.map((hit) => (
        <div key={hit.id}>
          <button type="button" className="hit" aria-expanded={open === hit.id} onClick={() => onOpen(open === hit.id ? null : hit.id)}>
            <b>{hit.name}</b>
            <span className="side">{stepsAway(hit.steps)}</span>
            <span className="code">
              {hit.path}:{hit.line}
            </span>
          </button>
          {open === hit.id && <Trail answer={answer} hit={hit} />}
        </div>
      ))}
      {hits.length > shown.length && (
        <button type="button" className="more" onClick={() => setAll(true)}>
          Show {hits.length - shown.length} more
        </button>
      )}
      {all && total > hits.length && <p className="text-muted text-sm">Only the nearest {hits.length} are listed.</p>}
    </section>
  )
}

function Trail({ answer, hit }: { answer: Answer; hit: HitRow }) {
  return (
    <ol aria-label="How the change gets there" className="scroll-mb-24 pt-2 pb-2.5 pl-0.5 text-sm">
      <li className="py-0.5">
        <b className="wrap-anywhere">{answer.label}</b>
      </li>
      {trailOf(answer, hit.id).map((step) => (
        <li key={step.id} className="py-0.5">
          <span className="text-muted">used by </span>
          <b className="wrap-anywhere">{step.name}</b>
          {step.route && <span className="text-cross font-bold"> through {step.route}</span>}
        </li>
      ))}
    </ol>
  )
}

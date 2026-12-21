import { Link } from '@tanstack/react-router'
import { useState } from 'react'
import { type Answer, type Row } from '@/api/types'
import { whatBreaks } from '@/lib/examples'
import { filesOnTrail } from '@/lib/trail'
import { HitGroup } from './hit-group'

interface Props {
  project: string
  answer: Answer
  onAsk: (question: string) => void
  /** Which files to keep bright on the map. */
  onFocus?: (files: ReadonlySet<number> | null) => void
}

export function AnswerView({ project, answer, onAsk, onFocus }: Props) {
  const [open, setOpen] = useState<number | null>(null)
  const choose = (id: number | null) => {
    setOpen(id)
    onFocus?.(id === null ? null : filesOnTrail(answer, id))
  }
  const stepped = answer.kind !== 'none' && answer.hits.length > 0
  const groups = answer.groups.length ? answer.groups : [...new Set(answer.hits.map((h) => h.repo))].map((repo) => ({ repo, count: 0 }))
  return (
    <article aria-live="polite">
      <h2 className="text-[21px] wrap-anywhere">{answer.title}</h2>
      {answer.text && <p className="text-muted mt-1.5 max-w-[65ch] wrap-anywhere">{answer.text}</p>}
      {stepped && answer.kind !== 'path' && (
        <Link to="/p/$project/steps" params={{ project }} search={{ q: answer.q }} className="btn bg-act-soft mt-3.5">
          Show step by step
        </Link>
      )}
      {groups.map(({ repo, count }) => (
        <HitGroup
          key={repo}
          answer={answer}
          repo={repo}
          total={count || answer.hits.filter((h) => h.repo === repo).length}
          open={open}
          onOpen={choose}
        />
      ))}
      <Rows rows={answer.rows} onAsk={onAsk} />
      {answer.same.length > 0 && (
        <section className="mt-6">
          <h3 className="text-[15px]">Other things with this name</h3>
          <Rows rows={answer.same} onAsk={onAsk} />
        </section>
      )}
    </article>
  )
}

function Rows({ rows, onAsk }: { rows: Row[]; onAsk: (question: string) => void }) {
  const [all, setAll] = useState(false)
  const shown = all ? rows : rows.slice(0, 12)
  if (!rows.length) return null
  return (
    <div className="mt-3">
      {shown.map((row) => (
        <button key={`${row.ask}${row.sub}`} type="button" className="hit" onClick={() => onAsk(whatBreaks(row.ask))}>
          <b>{row.label}</b>
          {row.sure === false && <span className="side">not sure</span>}
          <span className="code">{row.sub}</span>
        </button>
      ))}
      {rows.length > shown.length && (
        <button type="button" className="more" onClick={() => setAll(true)}>
          Show {rows.length - shown.length} more
        </button>
      )}
    </div>
  )
}

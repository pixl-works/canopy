import clsx from 'clsx'
import { useState } from 'react'
import { type HitRow } from '@/api/types'
import { shortPath } from '@/lib/words'

interface Props {
  step: number
  hits: HitRow[]
  on: ReadonlySet<number> | null
  onPick: (id: number) => void
  onOpened: () => void
}

export function Column({ step, hits, on, onPick, onOpened }: Props) {
  const repos = [...new Set(hits.map((hit) => hit.repo))]
  return (
    <section className="max-[899px]:border-line relative min-w-0 max-[899px]:border-t max-[899px]:pt-5">
      <h3 className="mb-2 text-base">
        {step === 1 ? 'Uses it directly' : `${step} steps away`} <span className="text-muted font-normal">{hits.length}</span>
      </h3>
      {repos.map((repo) => (
        <Cards key={repo} repo={repo} hits={hits.filter((hit) => hit.repo === repo)} on={on} onPick={onPick} onOpened={onOpened} />
      ))}
    </section>
  )
}

function Cards({ repo, hits, on, onPick, onOpened }: Omit<Props, 'step'> & { repo: string }) {
  const [all, setAll] = useState(false)
  const shown = all ? hits : hits.slice(0, 6)
  return (
    <div>
      <h4 className="text-muted mt-3 mb-1 text-[13px] font-normal">{repo}</h4>
      {shown.map((hit) => (
        <button
          key={hit.id}
          type="button"
          data-node={hit.id}
          aria-pressed={on?.has(hit.id) ?? false}
          className={clsx('node', on?.has(hit.id) && 'on')}
          title={`${hit.path}:${hit.line}`}
          onClick={() => onPick(hit.id)}
        >
          <b>{hit.name}</b>
          {hit.route && (
            <span className="through">
              through {hit.route}
              {hit.sure ? '' : ', not sure'}
            </span>
          )}
          {!hit.route && !hit.sure && <span>not sure</span>}
          <span>{shortPath(hit.path)}</span>
        </button>
      ))}
      {hits.length > shown.length && (
        <button
          type="button"
          className="more"
          onClick={() => {
            setAll(true)
            onOpened()
          }}
        >
          Show {hits.length - shown.length} more
        </button>
      )}
    </div>
  )
}

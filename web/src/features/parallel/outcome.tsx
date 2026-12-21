import { type Parallel } from '@/api/types'
import { count } from '@/lib/words'
import { PairRow } from './pair-row'

const RANK: Record<string, number> = { clash: 0, linked: 1, unknown: 2, none: 3 }

/** Groups that can run together, one after the other, then the reason for every pair. */
export function Outcome({ found }: { found: Parallel }) {
  const works = new Map(found.works.map((work) => [work.id, work]))
  const pairs = [...found.verdicts].sort((a, b) => (RANK[a.verdict] ?? 9) - (RANK[b.verdict] ?? 9))
  const missing = found.works.filter((work) => work.unknown.length)
  return (
    <section aria-live="polite" className="mt-10">
      <h2 className="text-[23px]">{headline(found)}</h2>
      <p className="text-muted mt-1.5 max-w-[70ch]">
        A suggestion from what the map sees. Shared data, settings and behaviour at run time are not in it.
      </p>
      <ol className="mt-5 grid gap-3 min-[820px]:grid-cols-[repeat(auto-fit,minmax(200px,1fr))]">
        {found.waves.map((wave, i) => (
          <li key={wave.join()} className="bg-panel rounded-[14px] p-4">
            <h3 className="text-muted text-[15px]">{i === 0 ? 'Start with' : 'Then'}</h3>
            {wave.map((id) => (
              <div key={id} className="bg-raise mt-2 rounded-[10px] px-3 py-2.5">
                <b className="block wrap-anywhere">{id}</b>
                <span className="text-muted text-[13px]">touches {count(works.get(id)?.files.length ?? 0, 'file')}</span>
              </div>
            ))}
          </li>
        ))}
        {found.by_hand.length > 0 && (
          <li className="border-muted rounded-[14px] border border-dashed p-4">
            <h3 className="text-muted text-[15px]">Decide by hand</h3>
            {found.by_hand.map((id) => (
              <b key={id} className="mt-2 block py-2 wrap-anywhere">
                {id}
              </b>
            ))}
            <p className="text-muted text-sm">The map does not know what this touches.</p>
          </li>
        )}
      </ol>
      {missing.map((work) => (
        <p key={work.id} className="mt-3 text-sm wrap-anywhere">
          Not found for {work.id}: <span className="code">{work.unknown.join(', ')}</span>
        </p>
      ))}
      <h3 className="mt-9 mb-1 text-lg">Why</h3>
      <ul>
        {pairs.map((pair) => (
          <PairRow key={`${pair.a}|${pair.b}`} pair={pair} />
        ))}
      </ul>
      <p className="text-muted mt-4 text-sm">
        Read at{' '}
        {Object.entries(found.commits)
          .map(([repo, commit]) => `${repo} ${commit.slice(0, 7)}`)
          .join(', ')}
      </p>
    </section>
  )
}

function headline(found: Parallel) {
  if (!found.waves.length) return 'The map cannot place any of these'
  if (found.waves.length > 1) return `Better in ${found.waves.length} rounds`
  return found.by_hand.length ? 'No link found between the ones the map knows' : 'No link found, these can run side by side'
}

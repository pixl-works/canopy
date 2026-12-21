import { type Verdict } from '@/api/types'

const WORDS: Record<string, string> = { clash: 'Clash', linked: 'Linked', none: 'No link found', unknown: 'Unknown' }

export function PairRow({ pair }: { pair: Verdict }) {
  const strong = pair.verdict === 'clash' || pair.verdict === 'linked'
  return (
    <li className="border-line py-3.5 not-first:border-t">
      <p className="flex flex-wrap items-baseline gap-x-3">
        <b className={strong ? 'text-cross' : 'text-muted'}>{WORDS[pair.verdict] ?? pair.verdict}</b>
        <span className="wrap-anywhere">
          <b>{pair.a}</b> and <b>{pair.b}</b>
        </span>
      </p>
      <p className="text-muted mt-0.5 max-w-[75ch] wrap-anywhere">{pair.why}</p>
      {(pair.trail?.length ?? 0) > 0 && (
        <details className="mt-1">
          <summary className="text-act inline-flex min-h-11 items-center font-bold underline underline-offset-3">Show the way</summary>
          <ol className="pb-1 text-sm">
            {pair.trail?.map((hop, i) => (
              <li key={hop.id} className="py-0.5">
                {i > 0 && <span className="text-muted">used by </span>}
                <b className="wrap-anywhere">{hop.name}</b>
                {hop.route && <span className="text-cross font-bold"> through {hop.route}</span>}
                <span className="code text-muted block">
                  {hop.repo}/{hop.path}:{hop.line}
                </span>
              </li>
            ))}
          </ol>
        </details>
      )}
    </li>
  )
}

import { type Look, type Verdict } from '@/api/types'
import { count, moment } from '@/lib/words'

interface Props {
  look: Look
  pairs: Verdict[]
  picked: boolean
  onPick: () => void
}

export function ChangeRow({ look, pairs, picked, onPick }: Props) {
  const lines = [...(look.facts ?? []), ...(look.spread ?? [])]
  return (
    <li className="border-line py-5 not-first:border-t">
      <label className="flex cursor-pointer items-start gap-3.5">
        <input type="checkbox" checked={picked} onChange={onPick} className="accent-act mt-1 size-5 shrink-0" />
        <span className="min-w-0 flex-1">
          <b className="line-clamp-2 text-lg leading-snug wrap-anywhere" title={look.title}>
            {look.title || look.id}
          </b>
          <span className="text-muted block text-sm wrap-anywhere">
            {look.repo}, {look.id}, last changed {moment(look.updated)}
          </span>
        </span>
        <span className="shrink-0 text-right">
          <b className="block">{look.lines.toLocaleString('en')}</b>
          <span className="text-muted text-[13px]">changed {look.lines === 1 ? 'line' : 'lines'}</span>
        </span>
      </label>
      <div className="mt-2 pl-[34px]">
        <ul className="max-w-[75ch] list-disc pl-4 text-[15px]">
          {lines.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
        {(look.notes ?? []).map((note) => (
          <p key={note} className="text-muted mt-1 text-sm">
            {note}
          </p>
        ))}
        {pairs.length > 0 && <Meets id={look.id} pairs={pairs} />}
        {look.url && (
          <a href={look.url} target="_blank" rel="noreferrer" className="more inline-flex items-center">
            Open it
          </a>
        )}
      </div>
    </li>
  )
}

function Meets({ id, pairs }: { id: string; pairs: Verdict[] }) {
  return (
    <details>
      <summary className="text-cross inline-flex min-h-11 items-center font-bold underline underline-offset-3">
        Meets {count(pairs.length, 'other open change')}
      </summary>
      <ul className="pb-1 text-sm">
        {pairs.map((pair) => (
          <li key={`${pair.a}|${pair.b}`} className="py-1 wrap-anywhere">
            <b>{pair.a === id ? pair.b : pair.a}</b> <span className="text-muted">{pair.why}</span>
          </li>
        ))}
      </ul>
    </details>
  )
}

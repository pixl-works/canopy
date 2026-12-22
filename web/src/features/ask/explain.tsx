import { useQuery } from '@tanstack/react-query'
import { Fragment, useState } from 'react'
import { explainQuery } from '@/api/queries'
import { type Row, type Told } from '@/api/types'
import { whatBreaks } from '@/lib/examples'

interface Props {
  project: string
  version: string
  question: string
  model: string
  /** Canopy itself only matched names, so the model is asked at once instead of on a click. */
  first: boolean
  onAsk: (question: string) => void
}

/** The question in words, from the connected model. Everything it may name comes from the map. */
export function Explain({ project, version, question, model, first, onAsk }: Props) {
  const [wanted, setWanted] = useState(first)
  const { data, error, isFetching, refetch } = useQuery(explainQuery(project, version, question, wanted))
  if (!wanted)
    return (
      <button type="button" className="btn mt-3.5" onClick={() => setWanted(true)}>
        Explain with {model}
      </button>
    )
  return (
    <section
      aria-label={`Answer from ${model}`}
      aria-live="polite"
      className={first ? 'border-line mb-4 border-b pb-4' : 'border-line mt-4 border-t pt-4'}
    >
      {isFetching && <p className="text-muted">{model} is looking things up on the map</p>}
      {error && !isFetching && (
        <>
          <p role="alert" className="text-root wrap-anywhere">
            {error.message}
          </p>
          <button type="button" className="btn mt-3" onClick={() => void refetch()}>
            Ask again
          </button>
        </>
      )}
      {data && !isFetching && <Words told={data} onAsk={onAsk} />}
    </section>
  )
}

function Words({ told, onAsk }: { told: Told; onAsk: (question: string) => void }) {
  return (
    <>
      {told.lines.map((line) => (
        <p key={line} className="mb-2.5 max-w-[65ch] wrap-anywhere">
          <Linked line={line} places={told.places} onAsk={onAsk} />
        </p>
      ))}
      {told.lines.length === 0 && <p>Nothing was left of the answer after checking its names against the map.</p>}
      <p className="text-muted text-sm">
        Written by {told.model}. Canopy checked that the names exist, not that every sentence is right.
        {told.left_out > 0 &&
          ` Left out: ${told.left_out} ${told.left_out === 1 ? 'sentence' : 'sentences'} with names the map did not show.`}
      </p>
      {told.looked.length > 0 && (
        <details className="mt-1.5 text-sm">
          <summary className="text-muted cursor-pointer py-1">What it looked up ({told.looked.length})</summary>
          <ul className="mt-1">
            {told.looked.map((step, i) => (
              <li key={`${i}${step}`} className="text-muted py-0.5 wrap-anywhere">
                {step}
              </li>
            ))}
          </ul>
        </details>
      )}
    </>
  )
}

const fileName = (place: Row) => place.sub.split(', ')[1]?.split(' ')[0]?.split('/').at(-1) ?? place.label

/** Turns [2] into a button that opens the second place. */
function Linked({ line, places, onAsk }: { line: string; places: Row[]; onAsk: (question: string) => void }) {
  return line.split(/(\s*\[\d+\])/).map((part, i) => {
    const place = places[Number(/\[(\d+)\]/.exec(part)?.[1] ?? 0) - 1]
    if (!place) return <Fragment key={i}>{part}</Fragment>
    return (
      <button
        key={i}
        type="button"
        title={place.sub}
        aria-label={`Open ${place.label} in ${place.sub}`}
        className="bg-act-soft text-ink ml-1 rounded-md px-1.5 text-sm hover:underline"
        onClick={() => onAsk(whatBreaks(place.ask))}
      >
        {fileName(place)}
      </button>
    )
  })
}

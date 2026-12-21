import { useQuery } from '@tanstack/react-query'
import { fileQuery } from '@/api/queries'
import { whatBreaks } from '@/lib/examples'
import { count, fileName } from '@/lib/words'
import { Failure } from '@/ui/notice'

interface Props {
  project: string
  version: string
  file: number
  onAsk: (question: string) => void
}

export function FileCard({ project, version, file, onAsk }: Props) {
  const { data, error, refetch } = useQuery(fileQuery(project, version, file))
  if (error) return <Failure error={error} onRetry={() => void refetch()} />
  if (!data) return <p className="text-muted">Loading the file</p>
  const facts = [
    `${count(data.height, 'other file')} ${data.height === 1 ? 'leans' : 'lean'} on it.`,
    data.changes ? `Changed ${count(data.changes, 'time')} in the last two years, ${data.fixes} of them fixes.` : '',
  ]
  return (
    <article aria-live="polite">
      <h2 className="text-[21px] wrap-anywhere">{fileName(data.path)}</h2>
      <p className="code text-muted mt-1">
        {data.repo}/{data.path}
      </p>
      <p className="text-muted mt-2">{facts.join(' ')}</p>
      <button type="button" className="btn bg-act-soft mt-3.5" onClick={() => onAsk(whatBreaks(`${data.repo}:${data.path}`))}>
        What breaks if I change it?
      </button>
      {data.symbols.length > 0 && (
        <section className="mt-5">
          <h3 className="mb-1 text-[15px]">What is in it</h3>
          {data.symbols.slice(0, 40).map((symbol) => (
            <button
              key={symbol.id}
              type="button"
              className="hit"
              onClick={() => onAsk(whatBreaks(`${symbol.repo}:${symbol.path}:${symbol.line}`))}
            >
              <b>{symbol.name}</b>
              <span className="side">{symbol.users ? count(symbol.users, 'use') : 'no use seen'}</span>
              <span className="code">
                {symbol.kind}, line {symbol.line}
              </span>
            </button>
          ))}
        </section>
      )}
    </article>
  )
}

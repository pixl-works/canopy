import { type MapData } from '@/api/types'
import { count, languageName, moment } from '@/lib/words'

interface Props {
  map: MapData
  name: string
  onAsk: (question: string) => void
  onFile: (file: number) => void
}

export function RepoCard({ map, name, onAsk, onFile }: Props) {
  const index = map.repos.findIndex((repo) => repo.name === name)
  const repo = map.repos[index]
  if (!repo) return <p className="text-muted">This repo is not in the map any more.</p>
  const links = map.between.filter((link) => link.user === name || link.used === name)
  const tallest = map.files
    .map((file, i) => ({ ...file, i }))
    .filter((file) => file.repo === index && !file.test && file.height > 0)
    .sort((a, b) => b.height - a.height)
    .slice(0, 8)
  return (
    <article aria-live="polite">
      <h2 className="text-[21px] wrap-anywhere">{repo.name}</h2>
      <p className="text-muted mt-1.5">
        {count(repo.files, 'file')}, {count(repo.symbols, 'function and type', 'functions and types')}
        {repo.routes > 0 && `, serves ${count(repo.routes, 'route')}`}. {repo.languages.map(languageName).join(', ')}.
      </p>
      <p className="text-muted mt-1 text-sm">
        Read {moment(repo.read_at)}, {repo.branch} at <span className="code">{repo.commit.slice(0, 7)}</span>
      </p>
      {repo.notes.map((note) => (
        <p key={note} className="mt-2 text-sm">
          {note}
        </p>
      ))}
      <section className="mt-5">
        <h3 className="mb-1 text-[15px]">How it hangs together with other repos</h3>
        {!links.length && <p className="text-muted">The map sees no shared route or package.</p>}
        {links.map((link) => (
          <button
            key={`${link.user}-${link.used}`}
            type="button"
            className="hit"
            onClick={() => onAsk(`How does ${link.user} connect to ${link.used}?`)}
          >
            <b>{link.user === name ? `Uses ${link.used}` : `Used by ${link.user}`}</b>
            <span className="text-muted text-sm">
              {[link.routes.length && count(link.routes.length, 'route'), link.packages.length && count(link.packages.length, 'package')]
                .filter(Boolean)
                .join(', ')}
            </span>
          </button>
        ))}
      </section>
      {tallest.length > 0 && (
        <section className="mt-5">
          <h3 className="mb-1 text-[15px]">Files most others lean on</h3>
          {tallest.map((file) => (
            <button key={file.i} type="button" className="hit" onClick={() => onFile(file.i)}>
              <b className="font-mono text-[0.86em] font-normal">{file.path}</b>
              <span className="side">{file.height}</span>
            </button>
          ))}
        </section>
      )}
    </article>
  )
}

import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { ChevronDown } from 'lucide-react'
import { meQuery, projectsQuery } from '@/api/queries'
import { type Project } from '@/api/types'
import { count } from '@/lib/words'

/** Uses the browser's own popover: it closes on Escape and on a click elsewhere, and is never cut off. */
export function ProjectMenu({ project }: { project: Project }) {
  const { data = [] } = useQuery(projectsQuery)
  const { data: me } = useQuery(meQuery)
  const close = () => document.getElementById('projects')?.hidePopover()
  return (
    <>
      <button
        type="button"
        popoverTarget="projects"
        className="hover:bg-act-soft text-muted flex min-h-11 min-w-0 items-center gap-1 rounded-[10px] px-2.5"
      >
        <span className="truncate">{project.name}</span>
        <ChevronDown size={16} aria-hidden className="shrink-0" />
        <span className="sr-only">Switch project</span>
      </button>
      <div
        id="projects"
        popover="auto"
        className="bg-raise text-ink shadow-lift fixed top-[60px] left-[18px] m-0 w-[min(320px,calc(100vw-36px))] rounded-[14px] p-1.5"
      >
        {data.map((row) => (
          <Link
            key={row.key}
            to="/p/$project"
            params={{ project: row.key }}
            onClick={close}
            className="hover:bg-act-soft aria-[current=page]:bg-act-soft flex min-h-11 items-center justify-between gap-3 rounded-[9px] px-3"
          >
            <b className="truncate">{row.name}</b>
            <span className="text-muted text-sm">{count(row.repos, 'repo')}</span>
          </Link>
        ))}
        {me?.admin && (
          <Link
            to="/p/$project/settings"
            params={{ project: project.key }}
            hash="projects-section"
            onClick={close}
            className="hover:bg-act-soft text-act flex min-h-11 items-center rounded-[9px] px-3 font-bold"
          >
            New project
          </Link>
        )}
      </div>
    </>
  )
}

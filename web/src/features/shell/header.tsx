import { Link } from '@tanstack/react-router'
import { GitPullRequest, type LucideIcon, Map, Rows3, Settings } from 'lucide-react'
import { type Project } from '@/api/types'
import { ProjectMenu } from './project-menu'

const VIEWS: {
  to: '/p/$project' | '/p/$project/parallel' | '/p/$project/changes' | '/p/$project/settings'
  name: string
  icon: LucideIcon
}[] = [
  { to: '/p/$project', name: 'Map', icon: Map },
  { to: '/p/$project/parallel', name: 'Side by side', icon: Rows3 },
  { to: '/p/$project/changes', name: 'Open changes', icon: GitPullRequest },
  { to: '/p/$project/settings', name: 'Settings', icon: Settings },
]

export function Header({ project }: { project: Project }) {
  return (
    <header className="relative z-20 flex items-center gap-1 pt-[calc(8px+env(safe-area-inset-top))] pr-2 pb-1.5 pl-[18px] min-[820px]:pr-5 min-[820px]:pl-6">
      <h1 className="text-xl">Canopy</h1>
      <ProjectMenu project={project} />
      <nav aria-label="Views" className="ml-auto flex min-[820px]:gap-1">
        {VIEWS.map(({ to, name, icon: Icon }) => (
          <Link
            key={to}
            to={to}
            params={{ project: project.key }}
            activeOptions={{ exact: true, includeSearch: false }}
            aria-label={name}
            title={name}
            className="hover:bg-act-soft aria-[current=page]:bg-act-soft flex h-11 items-center gap-2 rounded-[10px] px-3 max-[819px]:w-11 max-[819px]:justify-center max-[819px]:px-0"
          >
            <Icon size={20} strokeWidth={1.75} aria-hidden />
            <span className="text-[15px] max-[819px]:hidden">{name}</span>
          </Link>
        ))}
      </nav>
    </header>
  )
}

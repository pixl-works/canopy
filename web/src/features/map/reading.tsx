import { type Project } from '@/api/types'
import { AddRepo } from '@/features/start/add-repo'
import { SourceRow } from '@/features/start/source-row'

/** Before the first repo is read there is no map to show. */
export function Reading({ project }: { project: Project }) {
  const some = project.sources.length > 0
  return (
    <main className="overflow-auto">
      <div className="page max-w-[760px]">
        <h2 className="text-2xl">{some ? 'Reading your code' : 'This project has no repos yet'}</h2>
        <p className="text-muted mt-2 max-w-[60ch]">
          {some ? 'The map appears as soon as the first repo is done.' : 'Add the first one and the map appears here.'}
        </p>
        <ul className="my-6">
          {project.sources.map((source) => (
            <SourceRow key={source.key} project={project.key} source={source} />
          ))}
        </ul>
        <AddRepo project={() => Promise.resolve(project.key)} />
      </div>
    </main>
  )
}

import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { askQuery, explainQuery, mapQuery } from '@/api/queries'
import { type MapData, type Project } from '@/api/types'
import { AskBox } from '@/features/ask/ask-box'
import { examplesFor } from '@/lib/examples'
import { useWide } from '@/lib/use-wide'
import { MapView } from '@/map/map-view'
import { type Insets } from '@/map/stage'
import { Failure } from '@/ui/notice'
import { Legend } from './legend'
import { Reading } from './reading'
import { Sheet } from './sheet'

/** What the address bar says: a question, a file as repo:path, or a repo. */
export interface Looking {
  q?: string
  file?: string
  repo?: string
}

interface Props {
  project: Project
  looking: Looking
  onLook: (looking: Looking) => void
}

export function MapPage({ project, looking, onLook }: Props) {
  const { data: map, error, refetch } = useQuery(mapQuery(project.key, project.version))
  if (error) return <Failure error={error} onRetry={() => void refetch()} />
  if (!map?.repos.length) return <Reading project={project} />
  return <LoadedMap project={project} map={map} looking={looking} onLook={onLook} />
}

const nameOf = (map: MapData, file: number) => `${map.repos[map.files[file]?.repo ?? 0]?.name}:${map.files[file]?.path}`

function LoadedMap({ project, map, looking, onLook }: Props & { map: MapData }) {
  const wide = useWide()
  const [focus, setFocus] = useState<ReadonlySet<number> | null>(null)
  const question = looking.q ?? ''
  const { data: answer = null, error } = useQuery(askQuery(project.key, project.version, question))
  // Only listens. The panel is what asks the model.
  const { data: told } = useQuery(explainQuery(project.key, project.version, question, false))
  const look = (next: Looking) => {
    setFocus(null)
    onLook(next)
  }
  const ask = (q: string) => look({ q })
  const pickFile = (file: number) => look({ file: nameOf(map, file) })
  const open = Boolean(question || looking.file || looking.repo)
  const insets = (_: number, height: number): Insets => (wide ? [46, 40, 96, 460] : [70, 14, open ? height * 0.56 + 14 : 150, 14])
  const examples = (
    <div className="flex gap-2 max-[819px]:-mx-3 max-[819px]:mb-2.5 max-[819px]:[scrollbar-width:none] max-[819px]:overflow-x-auto max-[819px]:px-3 min-[820px]:mt-3 min-[820px]:flex-wrap">
      {examplesFor(map).map((example) => (
        <button key={example} type="button" className="chip shadow-lift max-[819px]:shrink-0" onClick={() => ask(example)}>
          {example}
        </button>
      ))}
    </div>
  )
  return (
    <main className="relative min-h-0 overflow-hidden">
      <div className="absolute inset-0">
        <MapView
          map={map}
          answer={question ? answer : null}
          told={question && answer?.loose ? told : undefined}
          focus={focus}
          insets={insets}
          tall={!wide}
          onFile={pickFile}
          onRepo={(repo) => look({ repo })}
          label={`Map of ${map.files.length} files in ${map.repos.length} repos. Ask a question to light up the files it touches.`}
        />
      </div>
      {(wide || !open) && <Legend />}
      {open && (
        <Sheet
          project={project}
          map={map}
          looking={looking}
          answer={answer}
          error={error}
          onLook={look}
          onFocus={setFocus}
          pickFile={pickFile}
        />
      )}
      <div className="absolute z-20 max-[819px]:inset-x-3 max-[819px]:bottom-[calc(12px+env(safe-area-inset-bottom))] min-[820px]:top-3 min-[820px]:left-6 min-[820px]:w-[400px]">
        {!wide && !open && examples}
        <AskBox project={project.key} version={project.version} question={question} onAsk={ask} />
        {wide && !open && examples}
      </div>
    </main>
  )
}

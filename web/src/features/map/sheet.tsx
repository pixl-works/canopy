import { X } from 'lucide-react'
import { type Answer, type MapData, type Project } from '@/api/types'
import { AnswerView } from '@/features/ask/answer-view'
import { Explain } from '@/features/ask/explain'
import { FileCard } from '@/features/cards/file-card'
import { RepoCard } from '@/features/cards/repo-card'
import { IconButton } from '@/ui/icon-button'
import { Failure } from '@/ui/notice'
import { type Looking } from './map-page'

interface Props {
  project: Project
  map: MapData
  looking: Looking
  answer: Answer | null
  error: Error | null
  onLook: (looking: Looking) => void
  onFocus: (files: ReadonlySet<number> | null) => void
  pickFile: (file: number) => void
}

/** What was asked or picked: a panel beside the map, or a sheet from below on a phone. */
export function Sheet({ onLook, ...rest }: Props) {
  return (
    <section
      aria-label="Answer"
      className="bg-panel shadow-lift absolute z-10 overflow-auto overscroll-contain max-[819px]:inset-x-0 max-[819px]:bottom-0 max-[819px]:h-[56%] max-[819px]:rounded-t-[18px] max-[819px]:p-[18px] max-[819px]:pb-[calc(86px+env(safe-area-inset-bottom))] min-[820px]:top-[80px] min-[820px]:left-6 min-[820px]:max-h-[calc(100%-104px)] min-[820px]:w-[400px] min-[820px]:rounded-[14px] min-[820px]:px-5 min-[820px]:py-[18px]"
    >
      <div className="float-right -mt-2 -mr-2.5 ml-1">
        <IconButton label="Close" icon={X} onClick={() => onLook({})} />
      </div>
      <Content onLook={onLook} {...rest} />
    </section>
  )
}

function Content({ project, map, looking, answer, error, onLook, onFocus, pickFile }: Props) {
  const ask = (q: string) => onLook({ q })
  if (looking.q) {
    if (error) return <Failure error={error} />
    if (!answer) return <p className="text-muted">Looking it up</p>
    const words = project.model && (
      <Explain
        key={looking.q}
        project={project.key}
        version={project.version}
        question={looking.q}
        model={project.model}
        first={answer.loose}
        onAsk={ask}
      />
    )
    return (
      <>
        {answer.loose && words}
        <AnswerView key={answer.q} project={project.key} answer={answer} onAsk={ask} onFocus={onFocus} />
        {!answer.loose && words}
      </>
    )
  }
  if (looking.file) {
    const split = looking.file.indexOf(':')
    const repo = map.repos.findIndex((row) => row.name === looking.file?.slice(0, split))
    const file = map.files.findIndex((row) => row.repo === repo && row.path === looking.file?.slice(split + 1))
    if (file < 0) return <p className="text-muted">This file is not in the map any more.</p>
    return <FileCard project={project.key} version={project.version} file={file} onAsk={ask} />
  }
  return <RepoCard map={map} name={looking.repo ?? ''} onAsk={ask} onFile={pickFile} />
}

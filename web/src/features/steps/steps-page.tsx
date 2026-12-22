import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { useState } from 'react'
import { askQuery, mapQuery } from '@/api/queries'
import { type Answer, type Project } from '@/api/types'
import { AnswerView } from '@/features/ask/answer-view'
import { AskBox } from '@/features/ask/ask-box'
import { Ripple } from '@/features/ripple/ripple'
import { filesOnTrail } from '@/lib/trail'
import { MapView } from '@/map/map-view'
import { Failure, Notice } from '@/ui/notice'

interface Props {
  project: Project
  question: string
  onAsk: (question: string) => void
}

/** One change, step by step: who uses it, who uses those, across repos. */
export function StepsPage({ project, question, onAsk }: Props) {
  const { data: answer, error } = useQuery(askQuery(project.key, project.version, question))
  return (
    <main className="relative overflow-auto">
      <div className="mx-auto max-w-[1500px] px-[18px] pb-20 min-[900px]:px-8">
        <div className="max-w-[640px] pt-2">
          <AskBox
            project={project.key}
            version={project.version}
            question={question}
            onAsk={onAsk}
            placeholder="What are you about to change?"
          />
        </div>
        {error && <Failure error={error} />}
        {!question && <Notice title="Name a change to follow it">Try a route, a function, a file, or a line such as src/app.py:40.</Notice>}
        {answer && <Steps key={answer.q} project={project} answer={answer} onAsk={onAsk} />}
      </div>
    </main>
  )
}

function Steps({ project, answer, onAsk }: { project: Project; answer: Answer; onAsk: (question: string) => void }) {
  const [picked, setPicked] = useState<number | null>(null)
  const { data: map } = useQuery(mapQuery(project.key, project.version))
  if (!answer.hits.length)
    return (
      <div className="max-w-[640px] pt-7">
        <AnswerView project={project.key} answer={answer} onAsk={onAsk} />
      </div>
    )
  return (
    <>
      <section className="grid items-center gap-4 pt-7 pb-6 min-[900px]:grid-cols-[minmax(0,1fr)_420px]">
        <div aria-live="polite">
          <h2 className="text-[23px] wrap-anywhere">{answer.title}</h2>
          <p className="text-muted mt-1.5 max-w-[65ch] wrap-anywhere">{answer.text}</p>
          <Link to="/p/$project" params={{ project: project.key }} search={{ q: answer.q }} className="btn mt-4">
            Show on the map
          </Link>
        </div>
        {map && (
          <div className="h-[190px] min-[900px]:h-[210px]">
            <MapView
              map={map}
              answer={answer}
              focus={picked === null ? null : filesOnTrail(answer, picked)}
              insets={() => [26, 10, 8, 10]}
              label="Where these files sit in the project"
            />
          </div>
        )}
      </section>
      <Ripple answer={answer} picked={picked} onPick={setPicked} />
    </>
  )
}

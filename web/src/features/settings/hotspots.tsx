import { useState } from 'react'
import { useSetHotspots } from '@/api/queries'
import { type Project } from '@/api/types'

export function Hotspots({ project }: { project: Project }) {
  const [text, setText] = useState(project.hotspots.join('\n'))
  const save = useSetHotspots(project.key)
  const send = (hotspots: string[] | null) => save.mutate(hotspots, { onSuccess: (now) => setText(now.hotspots.join('\n')) })
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        send(text.split('\n'))
      }}
    >
      <label>
        <span className="text-muted mb-2 block max-w-[65ch]">
          Two changes in the same one of these places count as a clash, even in different files. One pattern per line.
        </span>
        <textarea className="field code" rows={5} value={text} onChange={(event) => setText(event.target.value)} spellCheck={false} />
      </label>
      <div className="mt-3 flex flex-wrap items-center gap-2.5">
        <button type="submit" className="btn go" disabled={save.isPending}>
          Save
        </button>
        <button type="button" className="btn" disabled={save.isPending} onClick={() => send(null)}>
          Use the defaults
        </button>
        <span role="status">{save.isSuccess ? 'Saved' : save.error?.message}</span>
      </div>
    </form>
  )
}

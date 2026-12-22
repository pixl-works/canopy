import { RefreshCw, Trash2 } from 'lucide-react'
import { useReadRepo, useRemoveRepo } from '@/api/queries'
import { type Source } from '@/api/types'
import { moment } from '@/lib/words'
import { IconButton } from '@/ui/icon-button'

const WORDS: Record<string, string> = { waiting: 'Waiting', reading: 'Reading', ready: 'Ready', failed: 'Failed' }

export function SourceRow({ project, source, manage }: { project: string; source: Source; manage: boolean }) {
  const read = useReadRepo(project)
  const remove = useRemoveRepo(project)
  const busy = source.state === 'waiting' || source.state === 'reading'
  return (
    <li className="border-line flex items-center gap-x-3 py-3 not-first:border-t">
      <div className="min-w-0 flex-1">
        <b className="block wrap-anywhere">{source.name}</b>
        <span className="code text-muted block">{source.address}</span>
        <span
          className={source.state === 'failed' ? 'text-root block text-sm wrap-anywhere whitespace-pre-wrap' : 'text-muted block text-sm'}
        >
          {WORDS[source.state] ?? source.state}
          {source.state === 'ready'
            ? `, read ${moment(source.read_at ?? '')}. ${source.note ?? ''}`
            : source.note
              ? `: ${source.note}`
              : ''}
        </span>
      </div>
      {manage && (
        <>
          <IconButton
            icon={RefreshCw}
            label={`Read ${source.name} again`}
            disabled={busy}
            className={busy ? 'iconbtn animate-pulse' : 'iconbtn'}
            onClick={() => read.mutate(source.key)}
          />
          <IconButton
            icon={Trash2}
            label={`Remove ${source.name} from this project`}
            onClick={() => {
              if (confirm(`Remove ${source.name} from this project? The repo itself stays as it is.`)) remove.mutate(source.key)
            }}
          />
        </>
      )}
    </li>
  )
}

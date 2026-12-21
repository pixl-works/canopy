import { type Suggestion } from '@/api/types'

interface Props {
  id: string
  rows: Suggestion[]
  at: number
  onPick: (row: Suggestion) => void
}

/** Opens upwards on phones, where the ask box sits at the bottom. */
export function SuggestionList({ id, rows, at, onPick }: Props) {
  return (
    <ul
      id={id}
      role="listbox"
      aria-label="Matches"
      hidden={!rows.length}
      className="bg-raise shadow-lift absolute inset-x-0 z-30 max-h-[min(440px,50dvh)] overflow-auto rounded-[14px] p-1.5 max-[819px]:bottom-[calc(100%+8px)] min-[820px]:top-[calc(100%+8px)]"
    >
      {rows.map((row, i) => (
        <li
          key={row.target}
          id={`${id}-${i}`}
          role="option"
          aria-selected={i === at}
          onPointerDown={(event) => event.preventDefault()}
          onClick={() => onPick(row)}
          className="hover:bg-act-soft aria-selected:bg-act-soft cursor-pointer rounded-[9px] px-2.5 py-2"
        >
          <b className="block leading-tight wrap-anywhere">{row.label}</b>
          <span className="text-muted text-[13px] wrap-anywhere">
            {row.repo}, {row.path}
          </span>
        </li>
      ))}
    </ul>
  )
}

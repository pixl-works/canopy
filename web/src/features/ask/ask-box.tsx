import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { ArrowUp } from 'lucide-react'
import { type KeyboardEvent, useDeferredValue, useId, useRef, useState } from 'react'
import { searchQuery } from '@/api/queries'
import { type Suggestion } from '@/api/types'
import { SuggestionList } from './suggestion-list'
import { complete, lastName } from './suggest'

interface Props {
  project: string
  version: string
  question: string
  onAsk: (question: string) => void
  placeholder?: string
}

export function AskBox({ project, version, question, onAsk, placeholder = 'Ask about a route, a function or a file' }: Props) {
  const [text, setText] = useState(question)
  const [shown, setShown] = useState(question)
  const [open, setOpen] = useState(false)
  const [at, setAt] = useState(-1)
  const input = useRef<HTMLInputElement>(null)
  const listId = useId()
  if (shown !== question) {
    // A new question came from somewhere else: a link, an example, the back button.
    setShown(question)
    setText(question)
  }
  const last = useDeferredValue(open ? lastName(text) : '')
  const { data } = useQuery({ ...searchQuery(project, version, last), placeholderData: keepPreviousData })
  const found = last && data ? data.slice(0, 7) : []

  const go = (wanted: string) => {
    setOpen(false)
    setAt(-1)
    if (!wanted.trim()) return input.current?.focus()
    setText(wanted)
    input.current?.blur()
    onAsk(wanted.trim())
  }
  const pick = (row: Suggestion) => go(complete(text, last, row, found))
  const keys = (event: KeyboardEvent) => {
    const step = event.key === 'ArrowDown' ? 1 : event.key === 'ArrowUp' ? -1 : 0
    if (event.key === 'Escape') setOpen(false)
    const row = found[at]
    if (event.key === 'Enter' && row) {
      event.preventDefault()
      pick(row)
    }
    if (!step || !found.length) return
    event.preventDefault()
    setAt((at + step + found.length) % found.length)
  }

  return (
    <form
      role="search"
      className="bg-raise shadow-lift focus-within:outline-act relative flex items-center rounded-[14px] p-1 focus-within:outline-2 focus-within:outline-offset-1"
      onSubmit={(event) => {
        event.preventDefault()
        go(text)
      }}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false)
      }}
    >
      <input
        ref={input}
        value={text}
        onChange={(event) => {
          setText(event.target.value)
          setOpen(true)
          setAt(-1)
        }}
        onKeyDown={keys}
        placeholder={placeholder}
        aria-label="Ask about the code"
        role="combobox"
        aria-expanded={found.length > 0}
        aria-controls={listId}
        aria-activedescendant={at >= 0 ? `${listId}-${at}` : undefined}
        autoComplete="off"
        autoCapitalize="off"
        spellCheck={false}
        enterKeyHint="send"
        className="caret-act placeholder:text-muted h-[46px] w-0 flex-1 bg-transparent pr-2 pl-3.5 text-base outline-none"
      />
      <button
        type="submit"
        aria-label="Ask"
        className="bg-act text-on-act grid size-[46px] place-items-center rounded-[11px] hover:brightness-110"
      >
        <ArrowUp size={20} aria-hidden />
      </button>
      <SuggestionList id={listId} rows={found} at={at} onPick={pick} />
    </form>
  )
}

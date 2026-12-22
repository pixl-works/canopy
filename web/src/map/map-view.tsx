import { Maximize, Minus, Plus } from 'lucide-react'
import { useEffect, useMemo, useRef } from 'react'
import { type Answer, type MapData, type Told } from '@/api/types'
import { THEME_EVENT } from '@/lib/theme'
import { IconButton } from '@/ui/icon-button'
import { listen } from './gestures'
import { layOut } from './layout'
import { lightPlaces, lightUp } from './scene'
import { type Insets, Stage } from './stage'

interface Props {
  map: MapData
  answer: Answer | null
  /** What a model said, when the answer itself points nowhere. */
  told?: Told | undefined
  focus?: ReadonlySet<number> | null
  insets: (width: number, height: number) => Insets
  label: string
  tall?: boolean
  /** Leave these out for a small picture that only shows. */
  onFile?: (file: number) => void
  onRepo?: (name: string) => void
}

export function MapView({ map, answer, told, focus = null, insets, label, tall = false, onFile, onRepo }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const stage = useRef<Stage | null>(null)
  const room = useRef(insets)
  const picks = useRef({ file: onFile, repo: onRepo })
  const layout = useMemo(() => layOut(map, tall), [map, tall])
  const lit = useMemo(() => (told ? lightPlaces(told.places.map((place) => place.file ?? -1)) : lightUp(answer)), [answer, told])
  const active = Boolean(onFile)

  useEffect(() => {
    room.current = insets
    picks.current = { file: onFile, repo: onRepo }
  })

  useEffect(() => {
    const element = canvas.current
    if (!element) return
    const made = new Stage(element, { quiet: !active, insets: (w, h) => room.current(w, h) })
    stage.current = made
    const size = new ResizeObserver(() => made.resize())
    size.observe(element)
    const recolour = () => made.recolour()
    addEventListener(THEME_EVENT, recolour)
    void document.fonts?.ready.then(() => made.draw())
    const pick = () => ({ file: (i: number) => picks.current.file?.(i), repo: (name: string) => picks.current.repo?.(name) })
    const unlisten = active ? listen(element, made, pick) : undefined
    return () => {
      made.stop()
      size.disconnect()
      removeEventListener(THEME_EVENT, recolour)
      unlisten?.()
    }
  }, [active])

  const drawn = useRef<unknown[]>([])
  useEffect(() => {
    const now = [layout, lit]
    const refit = now.some((x, i) => x !== drawn.current[i])
    drawn.current = now
    stage.current?.show({ map, layout, lit, focus }, refit)
  }, [map, layout, lit, focus])

  return (
    <>
      <canvas ref={canvas} role="img" aria-label={label} className="block size-full" />
      {active && (
        <div className="bg-panel shadow-lift absolute right-6 bottom-6 z-4 hidden rounded-xl min-[820px]:flex">
          <IconButton label="Zoom out" icon={Minus} onClick={() => stage.current?.zoom(1 / 1.4)} />
          <IconButton label="Zoom in" icon={Plus} onClick={() => stage.current?.zoom(1.4)} />
          <IconButton label="Show everything" icon={Maximize} onClick={() => stage.current?.fit()} />
        </div>
      )}
    </>
  )
}

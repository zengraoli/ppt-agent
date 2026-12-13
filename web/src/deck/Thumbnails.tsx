import { Copy, Plus, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from '@/api/client'
import type { LayoutName } from '@/api/types'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/overlay'
import { cn, renumber, uid } from '@/lib/utils'
import { useDeck } from '@/store/deck'
import { LAYOUT_ZH } from './layouts'
import { SlideView } from './SlideView'

const MENU: LayoutName[] = ['bullets', 'cards', 'image_text', 'flow', 'timeline', 'table', 'compare', 'phases', 'icon_cards', 'stats',
  'big_image', 'statement', 'section', 'toc', 'cover', 'end']
export const LAYOUTS: { value: LayoutName; label: string }[] = MENU.map((value) => ({ value, label: LAYOUT_ZH[value] }))

export function Thumbnails({ locked }: { locked: boolean }) {
  const { deck, preview, current, setCurrent, commit } = useDeck()
  const [drag, setDrag] = useState<number | null>(null)
  const [over, setOver] = useState<number | null>(null)
  const items = useRef<(HTMLDivElement | null)[]>([])
  const shown = preview ?? deck
  useEffect(() => { items.current[current]?.scrollIntoView({ block: 'nearest' }) }, [current, shown?.slides.length])
  if (!shown) return null

  const addSlide = async (layout: LayoutName) => {
    if (!deck) return
    const slide = await api.layoutSlide(deck.id, layout)
    commit((d) => { d.slides.splice(current + 1, 0, slide); return renumber(d) })
    setCurrent(current + 1)
  }
  const duplicate = (i: number) => commit((d) => {
    const copy = structuredClone(d.slides[i])
    copy.id = uid()
    copy.elements = copy.elements.map((e) => ({ ...e, id: uid() }))
    d.slides.splice(i + 1, 0, copy)
    return renumber(d)
  })
  const remove = (i: number) => {
    if (shown.slides.length <= 1) return
    commit((d) => { d.slides.splice(i, 1); return renumber(d) })
    setCurrent(Math.max(0, Math.min(current, shown.slides.length - 2)))
  }
  const drop = (to: number) => {
    if (drag === null || drag === to) return
    commit((d) => { const [s] = d.slides.splice(drag, 1); d.slides.splice(to, 0, s); return renumber(d) })
    setCurrent(to)
  }

  return (
    <aside data-testid="thumbnails" className="scrollbar-thin w-[132px] shrink-0 overflow-y-auto border-r border-line bg-chalk py-3 pl-2 pr-3">
      {shown.slides.map((s, i) => (
        <div key={s.id} ref={(el) => { items.current[i] = el }} draggable={!locked} onDragStart={() => setDrag(i)} onDragEnd={() => { setDrag(null); setOver(null) }}
          onDragOver={(e) => { e.preventDefault(); setOver(i) }} onDrop={() => drop(i)}
          className={cn('group mb-3 flex scroll-my-1 gap-1.5', over === i && drag !== null && drag !== i && 'border-t-2 border-primary pt-1')}>
          <span className={cn('w-4 pt-0.5 text-right text-[11px]', i === current ? 'font-bold text-select' : 'text-mist')}>{i + 1}</span>
          <div className="relative">
            <button onClick={() => setCurrent(i)} className={cn('block overflow-hidden rounded border cursor-pointer', i === current ? 'border-chalk ring-2 ring-select ring-offset-1 ring-offset-chalk' : 'border-line hover:border-mist')}>
              <SlideView slide={s} width={96} />
            </button>
            {!locked && (
              <div className="absolute right-0.5 top-0.5 hidden gap-0.5 group-hover:flex">
                <button title="复制" onClick={() => duplicate(i)} className="rounded bg-chalk/90 p-0.5 text-graphite shadow hover:text-ink cursor-pointer"><Copy size={11} /></button>
                <button title="删除" onClick={() => remove(i)} className="rounded bg-chalk/90 p-0.5 text-graphite shadow hover:text-laser cursor-pointer"><Trash2 size={11} /></button>
              </div>
            )}
          </div>
        </div>
      ))}
      <DropdownMenu>
        <DropdownMenuTrigger disabled={locked} className="ml-5 flex items-center gap-1 text-[12px] text-graphite outline-none hover:text-ink disabled:opacity-40 cursor-pointer">
          <Plus size={13} /> 新增页面
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start">
          {LAYOUTS.map((l) => <DropdownMenuItem key={l.value} onSelect={() => addSlide(l.value)}>{l.label}</DropdownMenuItem>)}
        </DropdownMenuContent>
      </DropdownMenu>
    </aside>
  )
}

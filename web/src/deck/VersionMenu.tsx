import { ChevronDown, Clock } from 'lucide-react'
import { useState } from 'react'
import { api } from '@/api/client'
import type { DeckVersion } from '@/api/types'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/overlay'
import { cn, timeOfDay } from '@/lib/utils'
import { useChat } from '@/store/chat'
import { useDeck } from '@/store/deck'

export function VersionMenu() {
  const { deckId, versionSeq, saveNow, load, setPreview, preview } = useDeck()
  const streaming = useChat((s) => s.streaming)
  const [items, setItems] = useState<DeckVersion[]>([])
  const [open, setOpen] = useState(false)
  if (!deckId) return null

  const refresh = async () => { await saveNow(); setItems(await api.listVersions(deckId)) }
  const view = async (v: DeckVersion) => { setPreview(v.current ? null : await api.getVersion(deckId, v.id)); setOpen(false) }
  const restore = async (v: DeckVersion) => {
    if (!confirm(`回退到版本 ${v.seq}？当前内容会保留为历史版本。`)) return
    await api.restoreVersion(deckId, v.id)
    setPreview(null)
    await load(deckId, true)
    setOpen(false)
  }

  return (
    <Popover open={open} onOpenChange={(o) => { setOpen(o); if (o) refresh() }}>
      <PopoverTrigger className={cn('flex h-8 items-center gap-1.5 rounded-md px-2.5 text-[13px] hover:bg-paper cursor-pointer', preview && 'bg-paper')}>
        <Clock size={15} /> <span className="hidden @[30rem]:inline">版本</span> {versionSeq} <ChevronDown size={13} />
      </PopoverTrigger>
      <PopoverContent className="w-[300px] p-2">
        <div className="px-2 pb-2 pt-1 text-[13px] font-medium">版本历史</div>
        <div className="scrollbar-thin max-h-[360px] overflow-y-auto">
          {items.map((v) => (
            <div key={v.id} className={cn('rounded-lg px-2 py-2', v.current && 'bg-paper')}>
              <div className="flex items-center text-[13px]">
                <span className="font-medium">版本 {v.seq}</span>
                {v.current && <span className="ml-1.5 text-xs text-graphite">当前</span>}
                <span className="ml-auto text-xs text-mist">{timeOfDay(v.created_at)}</span>
              </div>
              <div className="mt-0.5 text-xs text-graphite">{v.author === 'agent' ? 'agent' : '手动'}：{v.label}</div>
              {!v.current && (
                <div className="mt-1 flex gap-3 text-xs font-medium">
                  <button onClick={() => view(v)} className="hover:underline cursor-pointer">查看</button>
                  <button disabled={streaming} onClick={() => restore(v)} className="hover:underline disabled:opacity-40 cursor-pointer">回退到这一版</button>
                </div>
              )}
            </div>
          ))}
        </div>
      </PopoverContent>
    </Popover>
  )
}

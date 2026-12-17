import { Search } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { filterByTitle, highlightParts } from '@/lib/searchTitles'
import { cn, relativeDay } from '@/lib/utils'
import { useConversations } from '@/store/chat'
import { Dialog, DialogContent } from './ui/overlay'

const LIMIT = 50

/** Search conversations by title (v0.3.2 16.2): Ctrl+K / Cmd+K or the magnifier in the sidebar. */
export function SearchDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (v: boolean) => void }) {
  const items = useConversations((s) => s.items)
  const [query, setQuery] = useState('')
  const [sel, setSel] = useState(0)
  const navigate = useNavigate()
  const list = useRef<HTMLDivElement>(null)
  const found = useMemo(() => filterByTitle(items, query), [items, query])
  const shown = found.slice(0, LIMIT)

  useEffect(() => {
    if (!open) return
    setQuery('')
    setSel(0)
    useConversations.getState().load().catch(() => undefined)
  }, [open])
  useEffect(() => setSel(0), [query])
  useEffect(() => { list.current?.querySelector(`[data-index="${sel}"]`)?.scrollIntoView({ block: 'nearest' }) }, [sel])

  const pick = (id: string) => { onOpenChange(false); navigate(`/c/${id}`) }
  const onKey = (e: React.KeyboardEvent) => {
    if (e.nativeEvent.isComposing) return
    if (e.key === 'ArrowDown') { e.preventDefault(); setSel((i) => Math.min(shown.length - 1, i + 1)) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setSel((i) => Math.max(0, i - 1)) }
    else if (e.key === 'Enter' && shown[sel]) { e.preventDefault(); pick(shown[sel].id) }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title="搜索对话" data-testid="search-dialog" className="top-[18%] w-[min(92vw,600px)] translate-y-0 p-4"
        onOpenAutoFocus={(e) => { e.preventDefault(); (e.currentTarget as HTMLElement).querySelector('input')?.focus() }}>
        <div className="flex items-center gap-2 rounded-lg border border-line bg-paper px-3">
          <Search size={16} className="shrink-0 text-graphite" />
          <input data-testid="search-input" value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={onKey}
            placeholder="按标题搜索对话" className="h-10 min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-mist" />
        </div>
        <div ref={list} className="scrollbar-thin mt-2 max-h-[50vh] overflow-y-auto">
          {!query.trim() && shown.length > 0 && <div className="px-3 pb-1 pt-1 text-xs text-graphite">最近的对话</div>}
          {shown.map((c, i) => (
            <button key={c.id} data-testid="search-item" data-index={i} data-id={c.id} onMouseMove={() => setSel(i)} onClick={() => pick(c.id)}
              className={cn('flex h-9 w-full items-center gap-3 rounded-md px-3 text-left text-[13px] cursor-pointer', i === sel ? 'bg-paper text-ink' : 'text-ink/90')}>
              <span className="min-w-0 flex-1 truncate">
                {highlightParts(c.title, query).map((p, k) => (p.hit ? <mark key={k} className="rounded-sm bg-primary/25 text-ink">{p.text}</mark> : <span key={k}>{p.text}</span>))}
              </span>
              <span className="shrink-0 text-xs text-graphite">{relativeDay(c.updated_at)}</span>
            </button>
          ))}
          {found.length > LIMIT && <div data-testid="search-more" className="px-3 py-2 text-xs text-mist">还有 {found.length - LIMIT} 个，再多输入几个字</div>}
          {!found.length && (
            <div data-testid="search-empty" className="px-3 py-6 text-center text-[13px] text-graphite">
              {query.trim() ? `没有标题里带"${query.trim()}"的对话` : '还没有对话'}
            </div>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}

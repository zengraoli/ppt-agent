import { Minus, MousePointer2, MessageSquare, Play, Plus, Redo2, Undo2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { cn } from '@/lib/utils'
import { useChat } from '@/store/chat'
import { useDeck } from '@/store/deck'
import { Canvas } from './Canvas'
import { ExportMenu } from './ExportMenu'
import { MoreMenu } from './MoreMenu'
import { Thumbnails } from './Thumbnails'
import { VersionMenu } from './VersionMenu'

function NotesBar() {
  const { deck, current, readonly, commit, preview } = useDeck()
  const slide = (preview ?? deck)?.slides[current]
  const [draft, setDraft] = useState(slide?.notes ?? '')
  useEffect(() => setDraft(slide?.notes ?? ''), [slide?.id, slide?.notes])
  if (!slide) return null
  const save = () => {
    if (draft === slide.notes || preview) return
    commit((d) => { d.slides[current].notes = draft; return d })
  }
  return (
    <div className="h-[118px] shrink-0 border-t border-line bg-chalk px-5 py-3">
      <div className="mb-1 text-xs text-graphite">演讲备注</div>
      <textarea value={draft} onChange={(e) => setDraft(e.target.value)} onBlur={save} readOnly={readonly || !!preview}
        placeholder="这一页还没有备注" className="scrollbar-thin h-[72px] w-full resize-none bg-transparent text-[13px] leading-5 outline-none placeholder:text-mist" />
    </div>
  )
}

/** Edits are saved automatically 2 s after the last change; this tells the user where that stands. */
function SaveStatus({ streaming }: { streaming: boolean }) {
  const { saving, dirty, saveError, savedAt, saveNow } = useDeck()
  if (streaming) return <span title="agent 正在修改，暂时只读" className="save-status ml-3 min-w-0 truncate text-xs text-mist">agent 正在修改，暂时只读</span>
  if (saveError) {
    return (
      <span data-testid="save-status" title={`保存失败：${saveError}`} className="save-status ml-3 flex min-w-0 items-center gap-2 text-xs text-laser">
        <span className="min-w-0 truncate">保存失败：{saveError}</span>
        <button onClick={() => saveNow()} className="shrink-0 whitespace-nowrap rounded border border-laser/60 px-1.5 py-0.5 hover:bg-laser/10 cursor-pointer">重试</button>
      </span>
    )
  }
  const text = saving ? '保存中…' : dirty ? '有修改，2 秒后自动保存' : savedAt ? `已自动保存 ${new Date(savedAt).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })}` : '修改会自动保存'
  return <span data-testid="save-status" title={text} className="save-status ml-3 min-w-0 truncate text-xs text-mist">{text}</span>
}

export function DeckPanel() {
  const { deck, readonly, mode, setMode, undo, redo, past, future, preview, setPreview } = useDeck()
  const streaming = useChat((s) => s.streaming)
  const [zoom, setZoom] = useState(1)

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement).tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA' || (e.target as HTMLElement).isContentEditable) return
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') { e.preventDefault(); e.shiftKey ? redo() : undo() }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'y') { e.preventDefault(); redo() }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [undo, redo])

  if (!deck) return null
  const locked = readonly || streaming || !!preview
  return (
    <section className="flex min-w-0 flex-1 flex-col bg-screen">
      <header className="@container flex h-[52px] shrink-0 items-center gap-1 whitespace-nowrap border-b border-line bg-chalk px-4 [&>*]:shrink-0 [&>.save-status]:shrink">
        <button title="撤销 (Ctrl+Z)" disabled={locked || !past.length} onClick={undo} className="rounded p-1.5 text-graphite hover:bg-paper disabled:opacity-35 cursor-pointer"><Undo2 size={16} /></button>
        <button title="重做 (Ctrl+Y)" disabled={locked || !future.length} onClick={redo} className="rounded p-1.5 text-graphite hover:bg-paper disabled:opacity-35 cursor-pointer"><Redo2 size={16} /></button>
        <div className="mx-2 h-4 w-px bg-line" />
        <button title="缩小" onClick={() => setZoom(Math.max(0.5, +(zoom - 0.1).toFixed(2)))} className="rounded p-1 text-graphite hover:bg-paper cursor-pointer"><Minus size={14} /></button>
        <span className="w-10 text-center text-[13px] text-graphite">{Math.round(zoom * 100)}%</span>
        <button title="放大" onClick={() => setZoom(Math.min(2, +(zoom + 0.1).toFixed(2)))} className="rounded p-1 text-graphite hover:bg-paper cursor-pointer"><Plus size={14} /></button>
        <SaveStatus streaming={streaming} />
        <div className="ml-auto flex shrink-0 items-center gap-1">
          <VersionMenu />
          <button title="放映" onClick={() => window.open(`/present/${deck.id}`, '_blank')} className="flex h-8 items-center gap-1.5 rounded-md px-2.5 text-[13px] hover:bg-paper cursor-pointer">
            <Play size={15} /> <span className="hidden @[30rem]:inline">放映</span>
          </button>
          <ExportMenu disabled={mode === 'annotate' || streaming} />
          <MoreMenu disabled={streaming || readonly || !!preview} />
        </div>
      </header>
      {preview && (
        <div className="flex items-center gap-3 border-b border-line bg-paper px-4 py-2 text-[13px]">
          正在预览历史版本（只读）
          <button className="font-medium underline cursor-pointer" onClick={() => setPreview(null)}>返回当前版本</button>
        </div>
      )}
      <div className="flex min-h-0 flex-1">
        <Thumbnails locked={locked || mode === 'annotate'} />
        <div className="relative flex min-w-0 flex-1 flex-col">
          <Canvas zoom={zoom} locked={locked} />
          <div className="pointer-events-none absolute inset-x-0 bottom-4 flex justify-center">
            <div className="pointer-events-auto inline-flex rounded-full border border-line bg-chalk p-1 shadow-sm">
              <button onClick={() => setMode('edit')} className={cn('flex h-8 items-center gap-1.5 rounded-full px-3.5 text-[13px] cursor-pointer', mode === 'edit' ? 'bg-primary text-on-primary' : 'hover:bg-paper')}>
                <MousePointer2 size={14} /> 编辑
              </button>
              <button onClick={() => setMode('annotate')} disabled={!!preview} className={cn('flex h-8 items-center gap-1.5 rounded-full px-3.5 text-[13px] cursor-pointer', mode === 'annotate' ? 'bg-primary text-on-primary' : 'hover:bg-paper')}>
                <MessageSquare size={14} /> 标注
              </button>
            </div>
          </div>
        </div>
      </div>
      <NotesBar />
    </section>
  )
}

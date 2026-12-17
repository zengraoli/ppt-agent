import { MoreHorizontal, PanelRightClose, PanelRightOpen } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router-dom'
import { api } from '@/api/client'
import { Composer } from '@/chat/Composer'
import { MessageList } from '@/chat/Messages'
import { SkillBar } from '@/chat/SkillBar'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/overlay'
import { AnnotationTray } from '@/deck/AnnotationTray'
import { DeckPanel } from '@/deck/DeckPanel'
import { usePanel } from '@/deck/panel'
import { useChat, useConversations } from '@/store/chat'
import { useDeck } from '@/store/deck'
import { uiZoom } from '@/store/ui'

const CHAT_MIN = 320
const PANEL_MIN = 420

export default function ConversationPage() {
  const { id } = useParams<{ id: string }>()
  const loc = useLocation()
  const navigate = useNavigate()
  const { conv, messages, live, pending, streaming, error, open, send } = useChat()
  const hasDeck = useDeck((s) => !!s.deck)
  const annotations = useDeck((s) => s.annotations.length)
  const panelOpen = usePanel((s) => s.open)
  const [chatWidth, setChatWidth] = useState(400)
  const scroller = useRef<HTMLDivElement>(null)
  const root = useRef<HTMLDivElement>(null)
  const [rootW, setRootW] = useState(0)
  useEffect(() => {
    const el = root.current
    if (!el) return
    const ro = new ResizeObserver(() => setRootW(el.clientWidth))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  const sentInitial = useRef(false)

  useEffect(() => {
    if (!id) return
    open(id).then(() => {
      const initial = (loc.state as any)?.initial
      if (initial && !sentInitial.current) {
        sentInitial.current = true
        navigate(loc.pathname, { replace: true, state: null })
        send(initial, { kind: 'text', content: { text: initial.text, files: initial.files } })
      }
    }).catch(() => navigate('/'))
  }, [id]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const el = scroller.current
    if (el && el.scrollHeight - el.scrollTop - el.clientHeight < 240) el.scrollTop = el.scrollHeight
  }, [messages, live, pending])
  useEffect(() => { const el = scroller.current; if (el) el.scrollTop = el.scrollHeight }, [id, conv?.id])

  const rename = async () => {
    const t = prompt('对话名称', conv?.title)
    if (t && id) { await api.renameConversation(id, t); await useChat.getState().refresh() }
  }
  const remove = async () => {
    if (!id || !confirm('删除这个对话？')) return
    await api.deleteConversation(id)
    useConversations.getState().load()
    navigate('/')
  }

  const startDrag = (e: React.MouseEvent) => {
    const x0 = e.clientX, w0 = chatW, z = uiZoom()
    const move = (ev: MouseEvent) => setChatWidth(Math.max(CHAT_MIN, Math.min(720, w0 + (ev.clientX - x0) / z)))
    const up = () => { window.removeEventListener('mousemove', move); window.removeEventListener('mouseup', up) }
    window.addEventListener('mousemove', move)
    window.addEventListener('mouseup', up)
  }

  const split = hasDeck && panelOpen
  // chat >= 320, PPT panel keeps >= 420 while there is room; below that the PPT panel keeps shrinking (never a horizontal scrollbar)
  const chatW = rootW ? Math.max(CHAT_MIN, Math.min(chatWidth, rootW - 4 - PANEL_MIN)) : chatWidth
  return (
    <div ref={root} className="flex h-full overflow-hidden">
      <section className="flex min-w-0 flex-col bg-screen" style={split ? { width: chatW, flex: 'none' } : { flex: 1 }}>
        <header className="flex h-[52px] shrink-0 items-center gap-2 border-b border-line bg-chalk px-5">
          <h1 className="min-w-0 flex-1 truncate font-serif text-base font-semibold">{conv?.title ?? ''}</h1>
          {hasDeck && (
            <button title={panelOpen ? '收起 PPT' : '展开 PPT'} onClick={() => usePanel.setState({ open: !panelOpen })} className="rounded p-1.5 text-graphite hover:bg-paper cursor-pointer">
              {panelOpen ? <PanelRightClose size={16} /> : <PanelRightOpen size={16} />}
            </button>
          )}
          <DropdownMenu>
            <DropdownMenuTrigger className="rounded p-1.5 text-graphite outline-none hover:bg-paper cursor-pointer"><MoreHorizontal size={16} /></DropdownMenuTrigger>
            <DropdownMenuContent>
              <DropdownMenuItem onSelect={rename}>重命名</DropdownMenuItem>
              <DropdownMenuItem onSelect={remove} className="text-laser">删除对话</DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </header>
        <div ref={scroller} className="scrollbar-thin min-h-0 flex-1 overflow-y-auto">
          <div className={split ? 'px-5 py-5' : 'mx-auto w-[760px] max-w-[calc(100%-40px)] py-6'}>
            <MessageList messages={messages} live={live} pending={pending} streaming={streaming} error={error} />
          </div>
        </div>
        <div className={split ? 'px-4 pb-4' : 'mx-auto w-[760px] max-w-[calc(100%-40px)] pb-5'}>
          {annotations > 0 ? <AnnotationTray /> : <><SkillBar /><Composer /></>}
        </div>
      </section>
      {split && (
        <>
          <div onMouseDown={startDrag} className="w-1 shrink-0 cursor-col-resize border-l border-line bg-chalk hover:bg-line" />
          <DeckPanel />
        </>
      )}
    </div>
  )
}

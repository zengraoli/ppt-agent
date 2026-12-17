import { ALargeSmall, BookOpen, Clock, LayoutTemplate, PanelLeftClose, PanelLeftOpen, Plus, Search, Star, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { api } from '@/api/client'
import { cn, relativeDay } from '@/lib/utils'
import { useChat, useConversations } from '@/store/chat'
import { SIDEBAR_DEFAULT, useSidebar } from '@/store/sidebar'
import { UI_SCALES, uiZoom, useUi } from '@/store/ui'
import { SearchDialog } from './SearchDialog'
import { Popover, PopoverContent, PopoverTrigger } from './ui/overlay'

export function Logo({ compact }: { compact?: boolean }) {
  return (
    <Link to="/" className="flex items-center gap-2.5 px-2 py-1 text-on-board">
      <svg width="26" height="18" viewBox="0 0 26 18" aria-hidden>
        <rect x="1" y="1" width="24" height="16" rx="2.5" fill="none" stroke="currentColor" strokeWidth="1.6" />
        <circle cx="20" cy="12.5" r="2" fill="var(--color-laser)" />
      </svg>
      {!compact && <span className="text-[15px] font-medium leading-6">ppt-agent</span>}
    </Link>
  )
}

function History({ onPick }: { onPick?: () => void }) {
  const { items } = useConversations()
  const navigate = useNavigate()
  const loc = useLocation()
  const remove = async (id: string) => {
    if (!confirm('删除这个对话？对话里的 PPT 也会一起删除。')) return
    await api.deleteConversation(id)
    useConversations.getState().load()
    if (loc.pathname === `/c/${id}`) navigate('/')
  }
  if (!items.length) return <div className="px-3 py-2 text-xs text-on-board-muted/70">还没有对话</div>
  return (
    <>
      {items.map((c) => (
        <NavLink key={c.id} to={`/c/${c.id}`} onClick={onPick} title={c.title}
          className={({ isActive }) => cn('group flex h-[34px] items-center gap-2 rounded-md px-3 text-[13px] leading-5',
            isActive ? 'bg-board-raised text-on-board' : 'text-on-board/90 hover:bg-board-raised/60')}>
          <span className="min-w-0 flex-1 truncate">{c.title}</span>
          <span className="text-xs text-on-board-muted group-hover:hidden">{relativeDay(c.updated_at)}</span>
          <button onClick={(e) => { e.preventDefault(); remove(c.id) }} title="删除"
            className="hidden text-on-board-muted hover:text-on-board group-hover:block cursor-pointer"><Trash2 size={14} /></button>
        </NavLink>
      ))}
    </>
  )
}

function ResizeHandle() {
  const setWidth = useSidebar((s) => s.setWidth)
  const [dragging, setDragging] = useState(false)
  const startDrag = (e: React.MouseEvent) => {
    e.preventDefault()
    const x0 = e.clientX, w0 = useSidebar.getState().width
    setDragging(true)
    document.body.style.userSelect = 'none'
    const z = uiZoom()
    const move = (ev: MouseEvent) => setWidth(w0 + (ev.clientX - x0) / z)
    const up = () => {
      setDragging(false)
      document.body.style.userSelect = ''
      window.removeEventListener('mousemove', move)
      window.removeEventListener('mouseup', up)
    }
    window.addEventListener('mousemove', move)
    window.addEventListener('mouseup', up)
  }
  return (
    <div role="separator" aria-orientation="vertical" aria-label="拖动调整侧栏宽度" title="拖动调整宽度，双击恢复默认"
      onMouseDown={startDrag} onDoubleClick={() => setWidth(SIDEBAR_DEFAULT)} data-testid="sidebar-resize"
      className="group absolute -right-[3px] top-0 z-20 flex h-full w-[6px] cursor-col-resize justify-center">
      <div className={cn('h-full w-[2px] transition-colors', dragging ? 'bg-select' : 'group-hover:bg-select')} />
    </div>
  )
}

function ScalePicker() {
  const { scale, setScale } = useUi()
  return (
    <div role="radiogroup" aria-label="界面字号" className="flex rounded-md bg-board-raised/60 p-0.5">
      {UI_SCALES.map((s) => (
        <button key={s.value} role="radio" aria-checked={scale === s.value} title={`${Math.round(s.value * 100)}%`} onClick={() => setScale(s.value)}
          className={cn('flex-1 rounded px-2 py-0.5 text-xs cursor-pointer', scale === s.value ? 'bg-board-raised text-on-board' : 'text-on-board-muted hover:text-on-board')}>{s.label}</button>
      ))}
    </div>
  )
}

function FullSidebar({ onSearch }: { onSearch: () => void }) {
  const width = useSidebar((s) => s.width)
  const setCollapsed = useSidebar((s) => s.setCollapsed)
  return (
    <aside data-testid="sidebar" style={{ width }} className="relative flex shrink-0 flex-col border-r border-line bg-board px-3 pb-4 pt-5 text-on-board">
      <div className="flex items-center justify-between">
        <Logo />
        <div className="flex-1" />
        <button title="搜索 Ctrl K" aria-label="搜索对话" data-testid="search-button" onClick={onSearch}
          className="rounded-md p-1.5 text-on-board-muted hover:bg-board-raised hover:text-on-board cursor-pointer"><Search size={16} /></button>
        <button title="收起侧栏" aria-label="收起侧栏" onClick={() => setCollapsed(true)}
          className="rounded-md p-1.5 text-on-board-muted hover:bg-board-raised hover:text-on-board cursor-pointer"><PanelLeftClose size={16} /></button>
      </div>
      <Link to="/" className="mt-1 flex h-[38px] items-center gap-2 rounded-lg border border-board-raised px-3 text-[13px] font-medium hover:bg-board-raised">
        <Plus size={16} /> 新对话
      </Link>
      <NavLink to="/templates" className={({ isActive }) => cn('mt-1 flex h-[38px] items-center gap-2 rounded-lg px-3 text-[13px] font-medium',
        isActive ? 'bg-board-raised' : 'hover:bg-board-raised/60')}>
        <LayoutTemplate size={16} /> 模板库
      </NavLink>
      <NavLink to="/skills" className={({ isActive }) => cn('mt-1 flex h-[38px] items-center gap-2 rounded-lg px-3 text-[13px] font-medium',
        isActive ? 'bg-board-raised' : 'hover:bg-board-raised/60')}>
        <BookOpen size={16} /> 技能库
      </NavLink>
      <NavLink to="/showcase" className={({ isActive }) => cn('mt-1 flex h-[38px] items-center gap-2 rounded-lg px-3 text-[13px] font-medium',
        isActive ? 'bg-board-raised' : 'hover:bg-board-raised/60')}>
        <Star size={16} /> 精品示例
      </NavLink>
      <div className="mt-4 px-3 pb-1 text-xs text-on-board-muted">最近的对话</div>
      <nav className="scrollbar-thin -mr-2 min-h-0 flex-1 space-y-1 overflow-y-auto pr-2"><History /></nav>
      <div className="flex items-center gap-2 px-3 pt-2" data-testid="ui-scale">
        <span className="shrink-0 text-xs text-on-board-muted">界面字号</span>
        <div className="min-w-0 flex-1"><ScalePicker /></div>
      </div>
      <div className="px-3 pt-2 text-xs text-on-board-muted/70">本机单用户版 v0.3.2</div>
      <ResizeHandle />
    </aside>
  )
}

function Rail({ onSearch }: { onSearch: () => void }) {
  const setCollapsed = useSidebar((s) => s.setCollapsed)
  return (
    <aside data-testid="sidebar-rail" className="flex w-16 shrink-0 flex-col items-center gap-2 border-r border-line bg-board py-4 text-on-board">
      <Logo compact />
      <button title="展开侧栏" aria-label="展开侧栏" onClick={() => setCollapsed(false)} className="mt-3 rounded-lg p-2 hover:bg-board-raised cursor-pointer"><PanelLeftOpen size={18} /></button>
      <button title="搜索 Ctrl K" aria-label="搜索对话" data-testid="search-button" onClick={onSearch} className="rounded-lg p-2 hover:bg-board-raised cursor-pointer"><Search size={18} /></button>
      <Link to="/" title="新对话" className="rounded-lg p-2 hover:bg-board-raised"><Plus size={18} /></Link>
      <Link to="/templates" title="模板库" className="rounded-lg p-2 hover:bg-board-raised"><LayoutTemplate size={18} /></Link>
      <Link to="/skills" title="技能库" className="rounded-lg p-2 hover:bg-board-raised"><BookOpen size={18} /></Link>
      <Link to="/showcase" title="精品示例" className="rounded-lg p-2 hover:bg-board-raised"><Star size={18} /></Link>
      <Popover>
        <PopoverTrigger title="历史对话" className="rounded-lg p-2 hover:bg-board-raised cursor-pointer"><Clock size={18} /></PopoverTrigger>
        <PopoverContent side="right" align="start" className="w-64 space-y-1 border-board-raised bg-board p-2 text-on-board">
          <div className="px-3 pb-1 text-xs text-on-board-muted">最近的对话</div>
          <div className="scrollbar-thin max-h-[60vh] space-y-1 overflow-y-auto"><History /></div>
        </PopoverContent>
      </Popover>
      <Popover>
        <PopoverTrigger title="界面字号" aria-label="界面字号" className="mt-auto rounded-lg p-2 hover:bg-board-raised cursor-pointer"><ALargeSmall size={18} /></PopoverTrigger>
        <PopoverContent side="right" align="end" className="w-56 border-board-raised bg-board p-2 text-on-board">
          <div className="px-1 pb-1.5 text-xs text-on-board-muted">界面字号</div>
          <ScalePicker />
        </PopoverContent>
      </Popover>
    </aside>
  )
}

export function AppShell() {
  const loc = useLocation()
  const inConversation = loc.pathname.startsWith('/c/')
  const collapsed = useSidebar((s) => s.collapsed)
  const scale = useUi((s) => s.scale)
  useEffect(() => { useConversations.getState().load() }, [loc.pathname])
  useEffect(() => { if (!inConversation) useChat.setState({ convId: null }) }, [inConversation])
  const [search, setSearch] = useState(false)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === 'k') { e.preventDefault(); setSearch(true) }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])
  return (
    <div data-testid="app-shell" className="flex h-full overflow-hidden" style={{ zoom: scale }}>
      {collapsed ? <Rail onSearch={() => setSearch(true)} /> : <FullSidebar onSearch={() => setSearch(true)} />}
      <SearchDialog open={search} onOpenChange={setSearch} />
      <main className="min-w-0 flex-1"><Outlet /></main>
    </div>
  )
}

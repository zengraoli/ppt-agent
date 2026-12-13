import { Clock, LayoutTemplate, Plus, Trash2 } from 'lucide-react'
import { useEffect } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { api } from '@/api/client'
import { cn, relativeDay } from '@/lib/utils'
import { useChat, useConversations } from '@/store/chat'
import { Popover, PopoverContent, PopoverTrigger } from './ui/overlay'

export function Logo({ compact }: { compact?: boolean }) {
  return (
    <Link to="/" className="flex items-center gap-2.5 px-2 py-1 text-on-board">
      <svg width="26" height="18" viewBox="0 0 26 18" aria-hidden>
        <rect x="1" y="1" width="24" height="16" rx="2.5" fill="none" stroke="currentColor" strokeWidth="1.6" />
        <circle cx="20" cy="12.5" r="2" fill="#e2382c" />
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
        <NavLink key={c.id} to={`/c/${c.id}`} onClick={onPick}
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

function FullSidebar() {
  return (
    <aside className="flex w-[240px] shrink-0 flex-col bg-board px-3 pb-4 pt-5 text-on-board">
      <Logo />
      <Link to="/" className="mt-1 flex h-[38px] items-center gap-2 rounded-lg border border-board-raised px-3 text-[13px] font-medium hover:bg-board-raised">
        <Plus size={16} /> 新对话
      </Link>
      <NavLink to="/templates" className={({ isActive }) => cn('mt-1 flex h-[38px] items-center gap-2 rounded-lg px-3 text-[13px] font-medium',
        isActive ? 'bg-board-raised' : 'hover:bg-board-raised/60')}>
        <LayoutTemplate size={16} /> 模板库
      </NavLink>
      <div className="mt-4 px-3 pb-1 text-xs text-on-board-muted">最近的对话</div>
      <nav className="scrollbar-thin -mr-2 min-h-0 flex-1 space-y-1 overflow-y-auto pr-2"><History /></nav>
      <div className="px-3 pt-2 text-xs text-on-board-muted/70">本机单用户版 v0.1</div>
    </aside>
  )
}

function Rail() {
  return (
    <aside className="flex w-16 shrink-0 flex-col items-center gap-2 bg-board py-4 text-on-board">
      <Logo compact />
      <Link to="/" title="新对话" className="mt-3 rounded-lg p-2 hover:bg-board-raised"><Plus size={18} /></Link>
      <Link to="/templates" title="模板库" className="rounded-lg p-2 hover:bg-board-raised"><LayoutTemplate size={18} /></Link>
      <Popover>
        <PopoverTrigger title="历史对话" className="rounded-lg p-2 hover:bg-board-raised cursor-pointer"><Clock size={18} /></PopoverTrigger>
        <PopoverContent side="right" align="start" className="w-64 space-y-1 border-board-raised bg-board p-2 text-on-board">
          <div className="px-3 pb-1 text-xs text-on-board-muted">最近的对话</div>
          <div className="scrollbar-thin max-h-[60vh] space-y-1 overflow-y-auto"><History /></div>
        </PopoverContent>
      </Popover>
    </aside>
  )
}

export function AppShell() {
  const loc = useLocation()
  const inConversation = loc.pathname.startsWith('/c/')
  useEffect(() => { useConversations.getState().load() }, [loc.pathname])
  useEffect(() => { if (!inConversation) useChat.setState({ convId: null }) }, [inConversation])
  return (
    <div className="flex h-full">
      {inConversation ? <Rail /> : <FullSidebar />}
      <main className="min-w-0 flex-1"><Outlet /></main>
    </div>
  )
}

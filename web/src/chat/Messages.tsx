import { AlertCircle, Check, ChevronDown, ChevronRight, Loader2, MessageSquare, Play, RotateCcw, Undo2, X } from 'lucide-react'
import { useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type { UIMessage } from '@/api/types'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { type LiveSegment, useChat } from '@/store/chat'
import { DeckCard } from './DeckCard'
import { FileChip } from './FileChip'
import { OutlineCard } from './OutlineCard'
import { QuestionsCard } from './QuestionsCard'

export function Markdown({ text }: { text: string }) {
  return (
    <div className="markdown text-sm leading-[22px]">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={{ a: (p) => <a {...p} target="_blank" rel="noreferrer" /> }}>{text}</ReactMarkdown>
    </div>
  )
}

function UserBubble({ children }: { children: React.ReactNode }) {
  return <div className="ml-auto w-fit max-w-[85%] rounded-xl border border-line bg-chalk px-3.5 py-2.5 text-sm">{children}</div>
}

type Step = { label: string; ok?: boolean }

export function ToolSteps({ steps, live }: { steps: Step[]; live?: boolean }) {
  const [open, setOpen] = useState(false)
  const collapsible = steps.length > 3 && !live
  const shown = collapsible && !open ? steps.slice(-1) : steps
  return (
    <div className="space-y-1 text-[13px] text-graphite">
      {collapsible && (
        <button onClick={() => setOpen(!open)} className="flex items-center gap-1 hover:text-ink cursor-pointer">
          {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />} {open ? '收起步骤' : `执行了 ${steps.length} 个步骤`}
        </button>
      )}
      {shown.map((s, i) => (
        <div key={i} className="flex items-center gap-2">
          {s.ok === undefined ? <Loader2 size={14} className="animate-spin" /> : s.ok ? <Check size={14} /> : <X size={14} className="text-laser" />}
          <span className="truncate">{s.label}</span>
        </div>
      ))}
    </div>
  )
}

function answeredLater(messages: UIMessage[], idx: number, kinds: string[]) {
  return messages.slice(idx + 1).some((m) => m.role === 'user' && kinds.includes(m.kind))
}

function renderUser(m: UIMessage) {
  const c = m.content
  if (m.kind === 'text') {
    return (
      <UserBubble>
        {c.text && <div className="whitespace-pre-wrap">{c.text}</div>}
        {c.files?.length > 0 && <div className="mt-2 flex flex-wrap gap-2">{c.files.map((f: any) => <FileChip key={f.id} name={f.name} kind={f.kind} className="h-7 bg-paper" />)}</div>}
      </UserBubble>
    )
  }
  if (m.kind === 'answers') return <UserBubble>{c.answers.map((a: any) => a.answer).join('，')}{c.text ? `。${c.text}` : ''}</UserBubble>
  if (m.kind === 'outline_approval') {
    const pages = typeof c.outline?.page_count === 'number' ? c.outline.page_count : c.outline?.sections?.reduce((n: number, s: any) => n + (s.slides?.length ?? 0), 0)
    return <UserBubble>确认大纲，开始生成（{pages} 页）</UserBubble>
  }
  if (m.kind === 'approval_withdrawn') return <UserBubble>撤回确认，修改大纲</UserBubble>
  if (m.kind === 'annotations') {
    return (
      <UserBubble>
        <div className="mb-1 flex items-center gap-1.5 text-xs text-graphite"><MessageSquare size={13} /> {c.items.length} 条标注</div>
        {c.items.map((a: any, i: number) => <div key={i}>第 {a.slide_index} 页：{a.text}</div>)}
        {c.text && <div className="mt-1 text-graphite">{c.text}</div>}
      </UserBubble>
    )
  }
  return null
}

export function MessageList({ messages, live, pending, streaming, error }: {
  messages: UIMessage[]; live: LiveSegment[]; pending: UIMessage | null; streaming: boolean; error: string | null
}) {
  const send = useChat((s) => s.send)
  const conv = useChat((s) => s.conv)
  const withdraw = useChat((s) => s.withdraw)
  // v0.3.2 15.2 item 2: only the last outline card is editable, while the conversation waits for an approval
  const lastOutline = messages.reduce((k, m, i) => (m.kind === 'outline' ? i : k), -1)
  const blocks: React.ReactNode[] = []
  let steps: Step[] = []
  const flush = (key: string) => {
    if (steps.length) blocks.push(<ToolSteps key={key} steps={steps} />)
    steps = []
  }
  messages.forEach((m, i) => {
    if (m.kind === 'tool_step') { steps.push({ label: m.content.label, ok: m.content.ok }); return }
    flush(`s${m.id}`)
    if (m.role === 'user') blocks.push(<div key={m.id}>{renderUser(m)}</div>)
    else if (m.kind === 'text') blocks.push(<Markdown key={m.id} text={m.content.text} />)
    else if (m.kind === 'questions') blocks.push(<QuestionsCard key={m.id} questions={m.content.questions} intro={m.content.intro}
      answered={answeredLater(messages, i, ['answers', 'text', 'outline_approval']) || streaming} />)
    else if (m.kind === 'outline') {
      // after a withdrawn approval the card shows what the user approved last, not what the agent proposed
      const approved = messages.slice(i + 1).filter((x) => x.kind === 'outline_approval' && x.content?.outline).pop()
      blocks.push(<OutlineCard key={`${m.id}-${approved?.seq ?? 0}`} initial={approved ? approved.content.outline : m.content.outline}
        active={!streaming && i === lastOutline && conv?.stage === 'outline'} />)
    }
    else if (m.kind === 'deck_card') blocks.push(<DeckCard key={m.id} {...m.content} />)
    else if (m.kind === 'error') {
      const last = i === messages.length - 1
      blocks.push(
        <div key={m.id} className="flex items-start gap-2 rounded-lg border border-laser/30 bg-laser/5 px-3 py-2.5 text-[13px] text-laser">
          <AlertCircle size={16} className="mt-0.5 shrink-0" />
          <div className="flex-1">{m.content.message}</div>
          {last && m.content.retryable && !streaming && (
            <Button size="sm" variant="secondary" onClick={() => send({ retry: true })}><RotateCcw size={12} /> 重试</Button>
          )}
        </div>,
      )
    }
  })
  flush('tail')
  // v0.3.2 15.2 item 3: stopped (or failed) after the approval and before there is a deck
  if (conv && conv.stage === 'generating' && !conv.deck_id && !streaming && !conv.running && !pending) {
    const lastMsg = messages[messages.length - 1]
    const retryCard = lastMsg?.kind === 'error' && lastMsg.content?.retryable
    blocks.push(
      <div key="stopped-actions" data-testid="stopped-actions" className="flex flex-wrap items-center gap-2">
        {!retryCard && <Button size="sm" variant="secondary" data-testid="continue-generate"
          onClick={() => send({ text: '继续' }, { kind: 'text', content: { text: '继续' } })}><Play size={12} /> 继续生成</Button>}
        <Button size="sm" variant="secondary" data-testid="withdraw-approval" onClick={withdraw}><Undo2 size={12} /> 撤回确认</Button>
        <span className="text-xs text-mist">撤回后可以改大纲卡片上的选择和技能，再重新确认</span>
      </div>,
    )
  }
  if (pending) blocks.push(<div key="pending">{renderUser(pending)}</div>)
  live.forEach((seg, i) => {
    if (seg.type === 'text') blocks.push(<Markdown key={`l${i}`} text={seg.text} />)
    else {
      const run: Step[] = []
      let j = i
      while (j < live.length && live[j].type === 'step') { const s = live[j] as Extract<LiveSegment, { type: 'step' }>; run.push({ label: s.label, ok: s.ok }); j++ }
      if (i === 0 || live[i - 1].type !== 'step') blocks.push(<ToolSteps key={`ls${i}`} steps={run} live />)
    }
  })
  if (streaming && !live.length) blocks.push(<div key="thinking" className="flex items-center gap-2 text-[13px] text-graphite"><Loader2 size={14} className="animate-spin" /> 思考中…</div>)
  if (error && !messages.some((m) => m.kind === 'error' && m.content.message === error)) {
    blocks.push(<div key="err" className="text-[13px] text-laser">{error}</div>)
  }
  return <div className={cn('space-y-4', conv ? '' : 'opacity-60')}>{blocks}</div>
}

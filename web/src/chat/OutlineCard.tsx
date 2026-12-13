import { Globe, Minus, Pencil, Plus, Sparkles, Trash2, Upload, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '@/api/client'
import type { Outline, TemplateInfo } from '@/api/types'
import { Button } from '@/components/ui/button'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/overlay'
import { cn } from '@/lib/utils'
import { useChat } from '@/store/chat'
import { TemplateThumb } from '@/templates/TemplateThumb'

const MODES = [
  { value: 'ai', label: 'AI 生成', icon: Sparkles },
  { value: 'news', label: '从相关新闻里找图', icon: Globe },
  { value: 'none', label: '不配图', icon: X },
]

function EditableText({ value, onChange, className, disabled }: { value: string; onChange: (v: string) => void; className?: string; disabled?: boolean }) {
  const [editing, setEditing] = useState(false)
  if (editing && !disabled) {
    return <input autoFocus defaultValue={value} className={cn('w-full rounded border border-board/40 bg-chalk px-1 outline-none', className)}
      onBlur={(e) => { onChange(e.target.value.trim() || value); setEditing(false) }}
      onKeyDown={(e) => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur(); if (e.key === 'Escape') setEditing(false) }} />
  }
  return <span className={cn(className, !disabled && 'cursor-text')} onDoubleClick={() => setEditing(true)}>{value}</span>
}

export function OutlineCard({ initial, active }: { initial: Outline; active: boolean }) {
  const [o, setO] = useState<Outline>(() => structuredClone(initial))
  const [templates, setTemplates] = useState<TemplateInfo[]>([])
  const [editingTitle, setEditingTitle] = useState(false)
  const send = useChat((s) => s.send)
  useEffect(() => { api.listTemplates().then(setTemplates).catch(() => undefined) }, [])

  const total = o.sections.reduce((n, s) => n + s.slides.length, 0)
  const pageCount = o.page_count ?? total
  const tpl = templates.find((t) => t.id === o.template_id) ?? templates[0]
  const update = (fn: (d: Outline) => void) => setO((prev) => { const d = structuredClone(prev); fn(d); return d })
  const modes = o.has_user_images ? [{ value: 'user', label: '用我上传的图片', icon: Upload }, ...MODES] : MODES
  let n = 0

  const approve = () => {
    const outline = { ...o, page_count: pageCount, template_id: o.template_id ?? tpl?.id, image_mode: o.image_mode ?? 'ai' }
    send({ outline_approval: outline }, { kind: 'outline_approval', content: { outline } })
  }

  return (
    <div className={cn('overflow-hidden rounded-xl border border-line bg-chalk', !active && 'opacity-75')}>
      <div className="border-b border-line px-5 pb-4 pt-5">
        <div className="flex items-center gap-2">
          {editingTitle && active
            ? <input autoFocus defaultValue={o.title} className="w-full font-serif text-xl outline-none" onBlur={(e) => { update((d) => { d.title = e.target.value || d.title }); setEditingTitle(false) }}
                onKeyDown={(e) => e.key === 'Enter' && (e.target as HTMLInputElement).blur()} />
            : <h3 className="font-serif text-xl leading-8">{o.title}</h3>}
          {active && <button onClick={() => setEditingTitle(true)} className="text-mist hover:text-ink cursor-pointer"><Pencil size={14} /></button>}
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-x-8 gap-y-3 text-[13px]">
          <div className="flex items-center gap-3">
            <span className="text-graphite">页数</span>
            <div className="flex h-8 items-center rounded-md border border-line">
              <button disabled={!active} onClick={() => update((d) => { d.page_count = Math.max(3, pageCount - 1) })} className="px-2 text-graphite cursor-pointer"><Minus size={13} /></button>
              <span className="w-7 text-center">{pageCount}</span>
              <button disabled={!active} onClick={() => update((d) => { d.page_count = Math.min(40, pageCount + 1) })} className="px-2 text-graphite cursor-pointer"><Plus size={13} /></button>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <span className="text-graphite">模板</span>
            {tpl && <TemplateThumb t={tpl} width={64} label="" />}
            <span className="font-medium">{tpl?.name ?? '纯色简约'}</span>
            {active && (
              <Popover>
                <PopoverTrigger className="font-medium hover:underline cursor-pointer">更换</PopoverTrigger>
                <PopoverContent className="grid w-[420px] grid-cols-3 gap-3" align="start">
                  {templates.map((t) => (
                    <button key={t.id} className="text-left text-xs cursor-pointer" onClick={() => update((d) => { d.template_id = t.id })}>
                      <TemplateThumb t={t} width={120} className={t.id === tpl?.id ? 'ring-2 ring-board' : ''} />
                      <div className="mt-1">{t.name}</div>
                    </button>
                  ))}
                </PopoverContent>
              </Popover>
            )}
          </div>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-3 text-[13px]">
          <span className="text-graphite">配图</span>
          <div className="inline-flex rounded-lg border border-line bg-paper p-0.5">
            {modes.map((m) => (
              <button key={m.value} disabled={!active} onClick={() => update((d) => { d.image_mode = m.value })}
                className={cn('inline-flex h-7 items-center gap-1.5 rounded-md px-2.5 cursor-pointer', (o.image_mode ?? 'ai') === m.value ? 'bg-board text-on-board' : 'hover:bg-chalk')}>
                <m.icon size={13} /> {m.label}
              </button>
            ))}
          </div>
          {!o.has_user_images && <span className="text-xs text-mist">你没有上传图片，所以需要选一种。</span>}
        </div>
      </div>
      <div className="px-5 py-3">
        {o.sections.map((sec, si) => (
          <div key={si} className="py-1">
            {sec.title && <div className="group flex items-center py-1.5 text-[13px] text-graphite">
              <EditableText value={sec.title} disabled={!active} onChange={(v) => update((d) => { d.sections[si].title = v })} />
            </div>}
            {sec.slides.map((sl, pi) => {
              n += 1
              return (
                <div key={pi} className="group flex h-8 items-center gap-4 text-sm">
                  <span className="w-5 text-xs text-mist">{String(n).padStart(2, '0')}</span>
                  <EditableText className="min-w-0 flex-1 truncate" value={sl.title} disabled={!active} onChange={(v) => update((d) => { d.sections[si].slides[pi].title = v })} />
                  {active && (
                    <span className="hidden gap-2 text-mist group-hover:flex">
                      <button title="双击标题也可以修改" onClick={(e) => (e.currentTarget.parentElement!.previousElementSibling as HTMLElement)?.dispatchEvent(new MouseEvent('dblclick', { bubbles: true }))} className="hover:text-ink cursor-pointer"><Pencil size={13} /></button>
                      <button title="删除这一页" onClick={() => update((d) => { d.sections[si].slides.splice(pi, 1); if (d.page_count) d.page_count -= 1 })} className="hover:text-ink cursor-pointer"><Trash2 size={13} /></button>
                    </span>
                  )}
                </div>
              )
            })}
          </div>
        ))}
      </div>
      {active && (
        <div className="flex items-center gap-2 border-t border-line px-5 py-3">
          <button className="flex items-center gap-1.5 text-[13px] hover:underline cursor-pointer" onClick={() => update((d) => {
            const last = d.sections[d.sections.length - 1]
            const slide = { title: '新的一页', points: [] }
            const endIdx = last.slides.findIndex((s) => /结束|谢谢/.test(s.title))
            if (endIdx >= 0) last.slides.splice(endIdx, 0, slide); else last.slides.push(slide)
            d.page_count = (d.page_count ?? total) + 1
          })}><Plus size={14} /> 加一页</button>
          <Button variant="ghost" className="ml-auto text-graphite" onClick={() => send({ text: '请重新规划大纲' }, { kind: 'text', content: { text: '请重新规划大纲' } })}>重新规划</Button>
          <Button onClick={approve}>确认并生成</Button>
        </div>
      )}
    </div>
  )
}

import { BookOpen, Check, ChevronDown, ExternalLink, Globe, LayoutTemplate, Minus, Pencil, Plus, Sparkles, Trash2, Upload, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from '@/api/client'
import type { LayoutName, Outline, OutlineSlide, PictureSource, TemplateInfo } from '@/api/types'
import { GenModeGuide, HelpButton } from '@/components/GenModeGuide'
import { Button } from '@/components/ui/button'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger, Popover, PopoverContent, PopoverTrigger } from '@/components/ui/overlay'
import { FRAME_LAYOUTS, LAYOUT_ZH, OUTLINE_LAYOUTS } from '@/deck/layouts'
import { cn } from '@/lib/utils'
import { useChat } from '@/store/chat'
import { TemplateThumb } from '@/templates/TemplateThumb'

const SOURCES: { value: PictureSource; label: string; icon: typeof Globe }[] = [
  { value: 'user', label: '我上传的图片', icon: Upload },
  { value: 'web', label: '网上找图', icon: Globe },
  { value: 'ai', label: 'AI 生成', icon: Sparkles },
]
const MODE_SOURCES: Record<string, PictureSource[]> = { user: ['user'], news: ['web'], ai: ['ai'], none: [] }

/** image_sources of an outline; old outlines only have image_mode (v0.3.1 round 7). */
export function outlineSources(o: Outline): PictureSource[] {
  if (Array.isArray(o.image_sources)) return SOURCES.map((s) => s.value).filter((v) => o.image_sources!.includes(v))
  if (o.image_mode && o.image_mode in MODE_SOURCES) return [...MODE_SOURCES[o.image_mode]]
  return o.has_user_images ? ['user'] : []
}

const GEN_MODES = [
  { value: 'template', label: '模板', icon: LayoutTemplate },
  { value: 'html', label: 'HTML 自由设计', icon: Sparkles },
] as const

function EditableText({ value, onChange, className, disabled, placeholder, startEditing, allowEmpty }: {
  value: string; onChange: (v: string) => void; className?: string; disabled?: boolean; placeholder?: string; startEditing?: boolean; allowEmpty?: boolean
}) {
  const [editing, setEditing] = useState(!!startEditing)
  if (editing && !disabled) {
    return <input autoFocus defaultValue={value} placeholder={placeholder} className={cn('w-full min-w-0 rounded border border-primary/40 bg-chalk px-1 outline-none', className)}
      onBlur={(e) => { const v = e.target.value.trim(); onChange(v || (allowEmpty ? '' : value)); setEditing(false) }}
      onKeyDown={(e) => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur(); if (e.key === 'Escape') { setEditing(false); if (startEditing) onChange('') } }} />
  }
  return <span data-editable className={cn(className, !disabled && 'cursor-text', !value && 'text-mist')} title={disabled ? undefined : '双击修改'}
    onDoubleClick={() => setEditing(true)}>{value || placeholder}</span>
}

function LayoutTag({ layout, editable, onChange }: { layout?: LayoutName; editable: boolean; onChange: (l: LayoutName) => void }) {
  const cls = 'inline-flex h-6 shrink-0 items-center gap-1 rounded border border-line bg-paper px-2 text-xs text-graphite'
  if (!editable) return layout ? <span data-testid="layout-tag" className={cls}>{LAYOUT_ZH[layout] ?? layout}</span> : null
  return (
    <DropdownMenu>
      <DropdownMenuTrigger data-testid="layout-tag" className={cn(cls, 'outline-none hover:text-ink cursor-pointer')} title="更换版式">
        {layout ? LAYOUT_ZH[layout] ?? layout : '选版式'} <ChevronDown size={12} />
      </DropdownMenuTrigger>
      <DropdownMenuContent className="max-h-[320px] overflow-y-auto">
        {OUTLINE_LAYOUTS.map((l) => (
          <DropdownMenuItem key={l} onSelect={() => onChange(l)} className={l === layout ? 'font-medium text-ink' : 'text-graphite'}>{LAYOUT_ZH[l]}</DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  )
}

function MetaField({ label, value, active, onChange }: { label: string; value?: string; active: boolean; onChange: (v: string) => void }) {
  if (!value && !active) return null
  return (
    <span className="flex min-w-0 items-baseline gap-2">
      <span className="shrink-0 text-graphite">{label}</span>
      <EditableText value={value ?? ''} placeholder="双击填写" allowEmpty disabled={!active} onChange={onChange} />
    </span>
  )
}

export function OutlineCard({ initial, active }: { initial: Outline; active: boolean }) {
  // old or malformed outlines: a section without slides counts as one slide (the backend normalises new ones, clean_outline)
  const [o, setO] = useState<Outline>(() => {
    const d = structuredClone(initial)
    d.sections = (d.sections ?? []).map((s) => (Array.isArray(s.slides) ? s : { title: '', slides: [s as unknown as OutlineSlide] }))
    d.image_sources = outlineSources(d)
    delete d.image_mode
    return d
  })
  const [templates, setTemplates] = useState<TemplateInfo[]>([])
  const [editingTitle, setEditingTitle] = useState(false)
  const [newPoint, setNewPoint] = useState<string | null>(null)
  const [guide, setGuide] = useState(false)
  const send = useChat((s) => s.send)
  const skill = useChat((s) => s.conv?.skill)
  // v0.3.2 F6: a skill picked above the input that hasn't been sent yet; approving now would silently drop it
  const skillPending = useChat((s) => s.nextSkill !== undefined && (s.nextSkill?.id ?? null) !== (s.conv?.skill?.id ?? null))
  useEffect(() => { api.listTemplates().then(setTemplates).catch(() => undefined) }, [])

  const total = o.sections.reduce((n, s) => n + s.slides.length, 0)
  const pageCount = o.page_count ?? total
  const tpl = templates.find((t) => t.id === o.template_id) ?? templates[0]
  const update = (fn: (d: Outline) => void) => setO((prev) => { const d = structuredClone(prev); fn(d); return d })
  const genMode = o.gen_mode ?? 'template'
  const sources = o.image_sources ?? []
  const shownSources = SOURCES.filter((s) => s.value !== 'user' || o.has_user_images)
  const toggleSource = (v: PictureSource) => update((d) => {
    const cur = d.image_sources ?? []
    d.image_sources = SOURCES.map((s) => s.value).filter((x) => (x === v ? !cur.includes(v) : cur.includes(x)))
  })
  let n = 0

  const approve = () => {
    const outline = { ...o, page_count: pageCount, template_id: o.template_id ?? tpl?.id, image_sources: sources, gen_mode: genMode }
    send({ outline_approval: outline }, { kind: 'outline_approval', content: { outline } })
  }
  // typing "继续" in the input approves the card as it is now (v0.3.2 15.2 item 4): same function as the button
  const approveRef = useRef(approve)
  approveRef.current = approve
  const setApprover = useChat((s) => s.setApprover)
  useEffect(() => {
    if (!active) return
    const fn = () => approveRef.current()
    setApprover(fn)
    return () => { if (useChat.getState().approver === fn) setApprover(null) }
  }, [active, setApprover])
  // v0.3.2 17.2: the page count differs from the pages listed below
  const diff = pageCount - total
  const replanText = diff ? `请按 ${pageCount} 页重新规划大纲` : '请重新规划大纲'

  return (
    <div data-testid="outline-card" className={cn('overflow-hidden rounded-xl border border-line bg-chalk', !active && 'opacity-75')}>
      <div className="border-b border-line px-5 pb-4 pt-5">
        <div className="flex items-center gap-2">
          {editingTitle && active
            ? <input autoFocus defaultValue={o.title} className="w-full bg-transparent font-serif text-xl outline-none" onBlur={(e) => { update((d) => { d.title = e.target.value || d.title }); setEditingTitle(false) }}
                onKeyDown={(e) => e.key === 'Enter' && (e.target as HTMLInputElement).blur()} />
            : <h3 className="font-serif text-xl leading-8">{o.title}</h3>}
          {active && <button onClick={() => setEditingTitle(true)} className="text-mist hover:text-ink cursor-pointer"><Pencil size={14} /></button>}
        </div>
        <div data-testid="outline-meta" className="mt-2 flex flex-wrap gap-x-6 gap-y-1 text-[13px] leading-5">
          <MetaField label="听众" value={o.audience} active={active} onChange={(v) => update((d) => { d.audience = v })} />
          <MetaField label="目标" value={o.goal} active={active} onChange={(v) => update((d) => { d.goal = v })} />
          <MetaField label="主线" value={o.storyline} active={active} onChange={(v) => update((d) => { d.storyline = v })} />
        </div>
        {skill && (
          <div data-testid="skill-row" className="mt-3 flex items-center gap-3 text-[13px]">
            <span className="text-graphite">技能</span>
            <span className="flex items-center gap-1.5 font-medium"><BookOpen size={13} /> {skill.name}</span>
          </div>
        )}
        <div className="mt-3 flex flex-wrap items-center gap-x-8 gap-y-3 text-[13px]">
          <div className="flex items-center gap-3">
            <span className="text-graphite">页数</span>
            <div className="flex h-8 items-center rounded-md border border-line">
              <button disabled={!active} onClick={() => update((d) => { d.page_count = Math.max(3, pageCount - 1) })} className="px-2 text-graphite cursor-pointer"><Minus size={13} /></button>
              <span className="w-7 text-center">{pageCount}</span>
              <button disabled={!active} onClick={() => update((d) => { d.page_count = Math.min(40, pageCount + 1) })} className="px-2 text-graphite cursor-pointer"><Plus size={13} /></button>
            </div>
          </div>
        </div>
        {active && diff !== 0 && (
          <div data-testid="page-count-hint" className="mt-1.5 text-xs text-mist">
            {diff > 0
              ? `比下面的大纲多 ${diff} 页。直接确认的话，这 ${diff} 页由 agent 在生成时自己补；想先看到补的是什么，点"按 ${pageCount} 页重新规划"。`
              : `比下面的大纲少 ${-diff} 页。直接确认的话，由 agent 在生成时合并或删掉 ${-diff} 页；想自己定删哪一页，用每页右边的删除按钮。`}
          </div>
        )}
        <div className="mt-3 flex flex-wrap items-center gap-3 text-[13px]">
          <span className="text-graphite">生成方式</span>
          <div data-testid="gen-mode" className="inline-flex min-w-0 max-w-full flex-wrap gap-0.5 rounded-lg border border-line bg-paper p-0.5">
            {GEN_MODES.map((m) => (
              <button key={m.value} disabled={!active} data-value={m.value} aria-pressed={genMode === m.value} onClick={() => update((d) => { d.gen_mode = m.value })}
                className={cn('inline-flex h-7 items-center gap-1.5 whitespace-nowrap rounded-md px-2.5 cursor-pointer disabled:cursor-default', genMode === m.value ? 'bg-primary text-on-primary' : 'hover:bg-chalk')}>
                <m.icon size={13} /> {m.label}
              </button>
            ))}
          </div>
          <HelpButton testId="gen-mode-help" onClick={() => setGuide(true)} />
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-x-8 gap-y-3 text-[13px]">
          {genMode === 'html' ? (
            <div data-testid="style-row" className="flex min-w-0 flex-1 flex-col gap-1">
              <div className="flex min-w-0 items-baseline gap-3">
                <span className="shrink-0 text-graphite">风格</span>
                <EditableText className="min-w-0 flex-1" value={o.style_brief ?? ''} placeholder="留空由模型决定" allowEmpty disabled={!active}
                  onChange={(v) => update((d) => { d.style_brief = v })} />
              </div>
              <span className="text-xs text-mist">由模型逐页设计，大约多等 1–2 分钟；排不好的页面会自动改用固定版式。</span>
            </div>
          ) : (
          <div data-testid="template-row" className="flex items-center gap-3">
            <span className="text-graphite">模板</span>
            {tpl && <TemplateThumb t={tpl} width={64} label="" />}
            <span className="font-medium">{tpl?.name ?? '纯色简约'}</span>
            {active && (
              <Popover>
                <PopoverTrigger className="font-medium hover:underline cursor-pointer">更换</PopoverTrigger>
                <PopoverContent className="grid w-[420px] grid-cols-3 gap-3" align="start">
                  {templates.map((t) => (
                    <button key={t.id} className="text-left text-xs cursor-pointer" onClick={() => update((d) => { d.template_id = t.id })}>
                      <TemplateThumb t={t} width={120} className={t.id === tpl?.id ? 'ring-2 ring-primary' : ''} />
                      <div className="mt-1">{t.name}</div>
                    </button>
                  ))}
                </PopoverContent>
              </Popover>
            )}
          </div>
          )}
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-3 text-[13px]">
          <span className="text-graphite">配图</span>
          <div data-testid="image-sources" className="inline-flex min-w-0 max-w-full flex-wrap gap-0.5 rounded-lg border border-line bg-paper p-0.5">
            {shownSources.map((m) => {
              const on = sources.includes(m.value)
              return (
                <button key={m.value} disabled={!active} data-value={m.value} aria-pressed={on} onClick={() => toggleSource(m.value)}
                  className={cn('inline-flex h-7 items-center gap-1.5 whitespace-nowrap rounded-md px-2.5 cursor-pointer disabled:cursor-default', on ? 'bg-primary text-on-primary' : 'hover:bg-chalk')}>
                  {on ? <Check size={13} /> : <m.icon size={13} />} {m.label}
                </button>
              )
            })}
          </div>
          {!sources.length && <span data-testid="no-images" className="whitespace-nowrap text-xs text-graphite">不配图</span>}
        </div>
        {(sources.includes('web') || sources.includes('ai')) && (
          <div className="mt-1.5 space-y-0.5 pl-[39px] text-xs text-mist">
            {sources.includes('web') && <div data-testid="web-hint">网上找图：大约 1–1.5 分钟，图下会标注来源；官方图表、对比表也会用上。</div>}
            {sources.includes('ai') && <div data-testid="ai-hint">AI 生成：给示意类的页面画图，每份最多 4 张。</div>}
          </div>
        )}
      </div>
      <div className="px-5 py-3">
        {o.sections.map((sec, si) => (
          <div key={si} className="py-1">
            {sec.title && <div className="group flex items-center py-1.5 text-[13px] text-graphite">
              <EditableText value={sec.title} disabled={!active} onChange={(v) => update((d) => { d.sections[si].title = v })} />
            </div>}
            {sec.slides.map((sl, pi) => {
              n += 1
              const frame = !!sl.layout && FRAME_LAYOUTS.includes(sl.layout)
              const points = sl.points ?? []
              const key = `${si}-${pi}`
              const setPoints = (fn: (p: string[]) => string[]) => update((d) => { const s = d.sections[si].slides[pi]; s.points = fn(s.points ?? []) })
              return (
                <div key={pi} data-testid="outline-slide" className="group py-1.5 text-sm">
                  <div className="flex min-h-7 items-center gap-4">
                    <span className="w-5 shrink-0 text-xs text-mist">{String(n).padStart(2, '0')}</span>
                    <EditableText className="min-w-0 flex-1 truncate font-medium" value={sl.title} disabled={!active} onChange={(v) => update((d) => { d.sections[si].slides[pi].title = v })} />
                    {active && (
                      <span className="hidden gap-2 text-mist group-hover:flex">
                        <button title="双击标题也可以修改" onClick={(e) => (e.currentTarget.closest('[data-testid=outline-slide]')?.querySelector('[data-editable]') as HTMLElement | null)?.dispatchEvent(new MouseEvent('dblclick', { bubbles: true }))} className="hover:text-ink cursor-pointer"><Pencil size={13} /></button>
                        <button title="删除这一页" onClick={() => update((d) => { d.sections[si].slides.splice(pi, 1); if (d.page_count) d.page_count -= 1 })} className="hover:text-ink cursor-pointer"><Trash2 size={13} /></button>
                      </span>
                    )}
                    <LayoutTag layout={sl.layout} editable={active && !frame} onChange={(l) => update((d) => { d.sections[si].slides[pi].layout = l })} />
                  </div>
                  {!frame && (points.length > 0 || !!sl.visual || active) && (
                    <ul className="ml-9 mt-0.5 space-y-0.5 text-[13px] leading-5 text-graphite">
                      {points.map((p, k) => (
                        <li key={k} data-testid="outline-point" className="group/pt flex items-baseline gap-2">
                          <span className="shrink-0 text-mist">•</span>
                          <EditableText className="min-w-0 flex-1" value={p} disabled={!active} onChange={(v) => setPoints((ps) => ps.map((x, j) => (j === k ? v : x)))} />
                          {active && <button title="删除这条要点" onClick={() => setPoints((ps) => ps.filter((_, j) => j !== k))}
                            className="hidden text-mist hover:text-ink group-hover/pt:block cursor-pointer"><X size={12} /></button>}
                        </li>
                      ))}
                      {sl.visual && <li className="flex items-baseline gap-2"><span className="shrink-0 text-mist">•</span><span>配图：{sl.visual}</span></li>}
                      {active && (newPoint === key
                        ? <li className="flex items-baseline gap-2"><span className="shrink-0 text-mist">•</span>
                            <EditableText startEditing value="" placeholder="写一条要点，回车保存" allowEmpty onChange={(v) => { if (v) setPoints((ps) => [...ps, v]); setNewPoint(null) }} /></li>
                        : <li><button onClick={() => setNewPoint(key)} className="hidden items-center gap-1 text-xs text-mist hover:text-ink group-hover:inline-flex cursor-pointer"><Plus size={12} /> 加一条要点</button></li>)}
                    </ul>
                  )}
                </div>
              )
            })}
          </div>
        ))}
      </div>
      {!!o.sources?.length && (
        <div data-testid="outline-sources" className="border-t border-line px-5 py-3 text-[13px] leading-6">
          <div className="mb-1 text-xs text-graphite">参考来源</div>
          {o.sources.map((src, i) => (
            <div key={i} className="flex min-w-0 items-baseline gap-2">
              {src.url
                ? <a href={src.url} target="_blank" rel="noreferrer" className="inline-flex min-w-0 items-center gap-1 truncate hover:underline">{src.title || src.url}<ExternalLink size={11} className="shrink-0 text-mist" /></a>
                : <span className="truncate">{src.title}</span>}
              {src.site_name && <span className="shrink-0 text-xs text-mist">{src.site_name}</span>}
            </div>
          ))}
        </div>
      )}
      {active && (
        <div className="flex items-center gap-2 border-t border-line px-5 py-3">
          <button className="flex items-center gap-1.5 text-[13px] hover:underline cursor-pointer" onClick={() => update((d) => {
            const last = d.sections[d.sections.length - 1]
            const slide = { title: '新的一页', layout: 'bullets' as LayoutName, points: [] as string[] }
            const endIdx = last.slides.findIndex((s) => s.layout === 'end' || /结束|谢谢/.test(s.title))
            if (endIdx >= 0) last.slides.splice(endIdx, 0, slide); else last.slides.push(slide)
            d.page_count = (d.page_count ?? total) + 1
          })}><Plus size={14} /> 加一页</button>
          <Button data-testid="replan-outline" variant="ghost" className="ml-auto text-graphite" onClick={() => send({ text: replanText }, { kind: 'text', content: { text: replanText } })}>
            {diff ? `按 ${pageCount} 页重新规划` : '重新规划'}</Button>
          {skillPending && <span data-testid="skill-pending-hint" className="text-xs text-mist">技能换了，先点重新规划</span>}
          <Button data-testid="approve-outline" onClick={approve} disabled={skillPending}>确认并生成</Button>
        </div>
      )}
      <GenModeGuide open={guide} onOpenChange={setGuide} />
    </div>
  )
}

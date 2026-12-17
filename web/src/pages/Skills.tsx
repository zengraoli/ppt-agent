import { BookOpen, Copy, FileUp, Pencil, Plus, Search, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '@/api/client'
import type { ParsedSkill, SkillDetail, SkillFields, SkillList, SkillSummary } from '@/api/types'
import { Button, Spinner } from '@/components/ui/button'
import { Dialog, DialogContent } from '@/components/ui/overlay'
import { SkillEditor, blankSkill } from '@/skills/SkillEditor'
import { groupSkills } from '@/skills/SkillPicker'

const MODE = { template: '模板', html: 'HTML 自由设计' } as const

function fieldsOf(s: SkillDetail): SkillFields {
  return { name: s.name, description: s.description, category: s.category, scenarios: s.scenarios, markdown: s.markdown, config: s.config }
}

/** Skill detail: everything about one skill; the rule text is shown as plain text (never rendered as HTML). */
function SkillDetailDialog({ id, onClose, onEdit, onChanged }: {
  id: string; onClose: () => void; onEdit: (s: SkillDetail) => void; onChanged: () => void
}) {
  const [s, setS] = useState<SkillDetail | null>(null)
  const [err, setErr] = useState('')
  const navigate = useNavigate()
  useEffect(() => { api.getSkill(id).then(setS).catch((e) => setErr((e as Error).message)) }, [id])
  const copy = async () => {
    if (!s) return
    const c = await api.copySkill(s.id)
    onChanged()
    onEdit(c)
  }
  const remove = async () => {
    if (!s || !confirm(`删除技能“${s.name}”？已经用它做的 PPT 不受影响。`)) return
    await api.deleteSkill(s.id)
    onChanged()
    onClose()
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={s?.name ?? '技能'} className="w-[min(92vw,820px)]">
        {!s && !err && <div className="py-10 text-center"><Spinner /></div>}
        {err && <p className="text-[13px] text-laser">{err}</p>}
        {s && (
          <div data-testid="skill-detail" className="scrollbar-thin max-h-[70vh] overflow-y-auto pr-1 text-[13px]">
            <p className="text-ink">{s.description}</p>
            <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-xs text-graphite">
              <span>{s.category_name}</span>
              <span>{s.source === 'builtin' ? '内置' : '我的技能'} · 版本 {s.version}</span>
              {s.config.gen_mode && <span>建议：{MODE[s.config.gen_mode]}</span>}
              {s.config.page_count.default && <span>默认 {s.config.page_count.default} 页</span>}
              {s.config.density === 'sparse' && <span>每页字少</span>}
            </div>
            {s.scenarios && <p className="mt-3"><span className="text-graphite">适用场景：</span>{s.scenarios}</p>}
            {s.config.questions.length > 0 && (
              <div className="mt-3"><div className="text-graphite">开工前可能会问</div>
                <ul className="mt-1 list-disc pl-5">{s.config.questions.map((q) => <li key={q}>{q}</li>)}</ul></div>
            )}
            <div className="mt-3 text-graphite">规则正文</div>
            <pre data-testid="skill-markdown-view" className="mt-1 whitespace-pre-wrap break-words rounded-md border border-line bg-paper p-3 font-sans text-[13px] leading-6 text-ink">{s.markdown}</pre>
            <div className="mt-3 text-graphite">方法来源与许可</div>
            {s.config.upstream.length
              ? <ul className="mt-1 space-y-0.5">{s.config.upstream.map((u) => (
                  <li key={u.name}>借鉴 {u.name}（{u.license || '许可未注明'}）<span className="ml-1 break-all text-xs text-mist">{u.url}</span></li>))}</ul>
              : <p className="mt-1 text-graphite">{s.source === 'builtin' ? '本产品自己编写。' : '用户自己的技能。'}</p>}
            {s.config.checked_at && <p className="mt-1 text-xs text-mist">核对日期 {s.config.checked_at}</p>}
            <div className="mt-3 text-graphite">用它做的示例</div>
            {s.demos.length
              ? <ul className="mt-1 space-y-0.5">{s.demos.map((d) => <li key={d.id}><button className="hover:underline cursor-pointer" onClick={() => navigate(`/showcase/${d.id}`)}>{d.title}</button></li>)}</ul>
              : <p className="mt-1 text-xs text-mist">还没有示例。</p>}
          </div>
        )}
        {s && (
          <div className="mt-4 flex flex-wrap justify-end gap-2">
            {s.source === 'custom' && <Button variant="ghost" className="text-laser" onClick={remove} data-testid="skill-delete"><Trash2 size={14} /> 删除</Button>}
            {s.source === 'custom' && <Button variant="secondary" onClick={() => onEdit(s)} data-testid="skill-edit"><Pencil size={14} /> 编辑</Button>}
            <Button variant="secondary" onClick={copy} data-testid="skill-copy"><Copy size={14} /> 复制后修改</Button>
            <Button onClick={() => navigate('/', { state: { skillId: s.id } })} data-testid="skill-use">使用这个技能</Button>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}

type Editing = { title: string; initial: SkillFields; id?: string; parsed?: ParsedSkill }

export default function Skills() {
  const [list, setList] = useState<SkillList | null>(null)
  const [query, setQuery] = useState('')
  const [detail, setDetail] = useState<string | null>(null)
  const [editing, setEditing] = useState<Editing | null>(null)
  const [err, setErr] = useState('')
  const file = useRef<HTMLInputElement>(null)
  const load = () => api.listSkills().then(setList).catch((e) => setErr((e as Error).message))
  useEffect(() => { load() }, [])
  const groups = groupSkills(list, query)
  const hasCustom = !!list?.skills.some((s) => s.source === 'custom')

  const upload = async (f: File | undefined) => {
    if (!f) return
    setErr('')
    try {
      const p = await api.parseSkill(f)
      setEditing({ title: `上传的技能：${f.name}`, initial: p.skill, parsed: p })
    } catch (e) { setErr((e as Error).message) }
  }

  const card = (s: SkillSummary) => (
    <button key={s.id} onClick={() => setDetail(s.id)} data-skill-card={s.id}
      className="flex h-full flex-col rounded-lg border border-line bg-chalk p-4 text-left hover:border-mist cursor-pointer">
      <div className="flex items-center gap-2">
        <BookOpen size={15} className="shrink-0 text-graphite" />
        <span className="min-w-0 flex-1 truncate font-medium">{s.name}</span>
        {s.source === 'custom' && <span className="shrink-0 rounded bg-paper px-1.5 text-xs text-graphite">我的</span>}
      </div>
      <p className="mt-2 line-clamp-2 text-[13px] text-graphite">{s.description || '（没有简述）'}</p>
      <div className="mt-auto flex gap-3 pt-3 text-xs text-mist">
        {s.gen_mode && <span>{MODE[s.gen_mode]}</span>}
        {s.page_count && <span>{s.page_count} 页</span>}
      </div>
    </button>
  )

  return (
    <div className="scrollbar-thin h-full overflow-y-auto">
      <div className="mx-auto max-w-[1100px] px-10 pb-16 pt-12">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="font-serif text-[36px] font-semibold leading-[48px]">技能库</h1>
            <p className="mt-2 text-sm text-graphite">技能是一类 PPT 的做法：问什么、有哪些页、每页怎么写、什么风格。在首页选一个，agent 就按它来做。</p>
          </div>
          <div className="flex gap-2">
            <Button variant="secondary" onClick={() => file.current?.click()} data-testid="skill-upload"><FileUp size={15} /> 上传 Markdown</Button>
            <input ref={file} type="file" accept=".md,.markdown,.txt" hidden onChange={(e) => { upload(e.target.files?.[0]); e.target.value = '' }} />
            <Button onClick={() => setEditing({ title: '新建技能', initial: blankSkill() })} data-testid="skill-new"><Plus size={15} /> 新建技能</Button>
          </div>
        </div>
        <div className="mt-6 flex max-w-[360px] items-center gap-2 rounded-md border border-line bg-chalk px-2.5">
          <Search size={15} className="text-mist" />
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="搜索名称、简述、场景" data-testid="skill-search"
            className="h-9 min-w-0 flex-1 bg-transparent text-[13px] outline-none placeholder:text-mist" />
        </div>
        {err && <p className="mt-3 text-[13px] text-laser">{err}</p>}
        {!list && !err && <div className="mt-10 text-center"><Spinner /></div>}
        {groups.map((g) => (
          <section key={g.id || 'other'} className="mt-8" data-testid="skill-group" data-group={g.id}>
            <h2 className="text-[13px] font-medium text-graphite">{g.name}<span className="ml-2 text-mist">{g.skills.length}</span></h2>
            <div className="mt-3 grid grid-cols-[repeat(auto-fill,minmax(240px,1fr))] gap-4">{g.skills.map(card)}</div>
          </section>
        ))}
        {list && !groups.length && <p className="mt-10 text-center text-[13px] text-mist">{query ? `没有找到“${query}”相关的技能` : '还没有技能'}</p>}
        {list && !hasCustom && !query && (
          <p className="mt-8 text-xs text-mist">你自己的技能会出现在这里：新建、上传 Markdown，或者打开一个内置技能“复制后修改”。自己的技能只存在本机。</p>
        )}
      </div>
      {detail && <SkillDetailDialog id={detail} onClose={() => setDetail(null)} onChanged={load}
        onEdit={(s) => { setDetail(null); setEditing({ title: `编辑：${s.name}`, initial: fieldsOf(s), id: s.id }) }} />}
      {editing && list && (
        <SkillEditor title={editing.title} initial={editing.initial} skillId={editing.id} categories={list.categories}
          warnings={editing.parsed?.warnings} warningText={editing.parsed?.warning_text} problems={editing.parsed?.problems}
          onClose={() => setEditing(null)} onSaved={(s) => { setEditing(null); load(); setDetail(s.id) }} />
      )}
    </div>
  )
}

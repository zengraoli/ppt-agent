import { AlertTriangle, Plus, Wand2, X } from 'lucide-react'
import { useState } from 'react'
import { api } from '@/api/client'
import type { GenMode, SkillConfig, SkillDetail, SkillFields, SkillInput } from '@/api/types'
import { Button, Segmented, Spinner } from '@/components/ui/button'
import { Dialog, DialogContent } from '@/components/ui/overlay'
import { cn } from '@/lib/utils'

export const LIMITS = { name: 40, description: 200, scenarios: 500, question: 200, markdown: 20000 }
export const SECTIONS = ['目标', '需要询问的信息', '内容规则', '页面结构', '视觉规则', '检查清单', '方法来源与许可']

export const EMPTY_CONFIG: SkillConfig = {
  gen_mode: null, template_id: null, page_count: { default: null, min: null, max: null }, questions: [], upstream: [], checked_at: null, density: null,
}

export function blankSkill(): SkillFields {
  return { name: '', description: '', category: '', scenarios: '', markdown: SECTIONS.map((s) => `## ${s}\n\n`).join('\n'), config: { ...EMPTY_CONFIG } }
}

function toInput(f: SkillFields): SkillInput {
  const c = f.config
  return {
    name: f.name.trim(), description: f.description.trim(), category: f.category.trim(), scenarios: f.scenarios.trim(), markdown: f.markdown,
    gen_mode: c.gen_mode, template_id: c.template_id, page_count: c.page_count.default, min_pages: c.page_count.min, max_pages: c.page_count.max,
    questions: c.questions.filter((q) => q.trim()), density: c.density, upstream: c.upstream, checked_at: c.checked_at,
  }
}

/** Problems found before sending (the server checks the same limits and answers in Chinese too). */
export function localProblems(f: SkillFields): string[] {
  const out: string[] = []
  if (!f.name.trim()) out.push('名称不能为空')
  if (f.name.length > LIMITS.name) out.push(`名称最多 ${LIMITS.name} 字，现在 ${f.name.length} 字`)
  if (f.description.length > LIMITS.description) out.push(`简述最多 ${LIMITS.description} 字，现在 ${f.description.length} 字`)
  if (f.scenarios.length > LIMITS.scenarios) out.push(`适用场景最多 ${LIMITS.scenarios} 字`)
  if (f.markdown.length > LIMITS.markdown) out.push(`规则正文最多 20,000 字，现在 ${f.markdown.length.toLocaleString()} 字`)
  if (f.config.questions.filter((q) => q.trim()).length > 3) out.push('开工前要问的问题最多 3 个')
  if (/[/\\]/.test(f.category)) out.push('分类名不能含 / 和 \\')
  return out
}

const input = 'h-8 w-full rounded-md border border-line bg-paper px-2.5 text-[13px] outline-none focus:border-primary/50'

function Field({ label, count, max, children, className }: { label: string; count?: number; max?: number; children: React.ReactNode; className?: string }) {
  return (
    <label className={cn('block', className)}>
      <span className="mb-1 flex items-baseline text-xs text-graphite">
        <span>{label}</span>
        {max !== undefined && <span className={cn('ml-auto', (count ?? 0) > max ? 'text-laser' : 'text-mist')}>{count ?? 0} / {max.toLocaleString()}</span>}
      </span>
      {children}
    </label>
  )
}

/** Create / edit a custom skill. Also the preview of an uploaded Markdown file (with its warnings) and of a skill draft. */
export function SkillEditor({ title, initial, skillId, categories, warnings, warningText, problems, onSaved, onClose }: {
  title: string; initial: SkillFields; skillId?: string; categories: { id: string; name: string }[]
  warnings?: { line: number; text: string }[]; warningText?: string; problems?: string[]
  onSaved: (s: SkillDetail) => void; onClose: () => void
}) {
  const [f, setF] = useState<SkillFields>(() => structuredClone(initial))
  const [errors, setErrors] = useState<string[]>(problems ?? [])
  const [saving, setSaving] = useState(false)
  const [tidying, setTidying] = useState(false)
  const [tidied, setTidied] = useState(false)
  const set = (fn: (d: SkillFields) => void) => setF((p) => { const d = structuredClone(p); fn(d); return d })
  const known = categories.some((c) => c.id === f.category)
  const [newCat, setNewCat] = useState(!!f.category && !known)
  const qs = f.config.questions.length ? f.config.questions : ['']

  const save = async () => {
    const p = localProblems(f)
    setErrors(p)
    if (p.length) return
    setSaving(true)
    try {
      onSaved(skillId ? await api.updateSkill(skillId, toInput(f)) : await api.createSkill(toInput(f)))
    } catch (e) {
      setErrors([(e as Error).message])
    } finally { setSaving(false) }
  }
  const tidy = async () => {
    setTidying(true)
    setErrors([])
    try {
      const r = await api.tidySkill(f.markdown)
      set((d) => { d.markdown = r.markdown })
      setTidied(true)
    } catch (e) { setErrors([`整理失败：${(e as Error).message}`]) } finally { setTidying(false) }
  }

  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={title} className="w-[min(92vw,820px)]">
        <div data-testid="skill-editor" className="scrollbar-thin max-h-[72vh] space-y-3 overflow-y-auto pr-1">
          {warnings && warnings.length > 0 && (
            <div data-testid="skill-warnings" className="rounded-md border border-line bg-paper px-3 py-2 text-xs">
              <div className="flex items-center gap-1.5 font-medium text-ink"><AlertTriangle size={13} /> {warningText || '这些内容不会执行'}</div>
              <ul className="mt-1 space-y-0.5 text-graphite">
                {warnings.slice(0, 8).map((w) => <li key={w.line}>第 {w.line} 行：{w.text}</li>)}
                {warnings.length > 8 && <li>……共 {warnings.length} 处</li>}
              </ul>
            </div>
          )}
          <div className="grid grid-cols-2 gap-3">
            <Field label="名称" count={f.name.length} max={LIMITS.name}>
              <input data-testid="skill-name" className={input} value={f.name} onChange={(e) => set((d) => { d.name = e.target.value })} />
            </Field>
            <Field label="分类">
              <div className="flex gap-2">
                {newCat
                  ? <input data-testid="skill-category-new" className={input} value={f.category} placeholder="新分类的名称" onChange={(e) => set((d) => { d.category = e.target.value })} />
                  : <select data-testid="skill-category" className={input} value={f.category} onChange={(e) => set((d) => { d.category = e.target.value })}>
                      <option value="">未分类</option>
                      {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                    </select>}
                <Button variant="ghost" size="sm" className="h-8 shrink-0" onClick={() => { setNewCat(!newCat); set((d) => { d.category = '' }) }}>
                  {newCat ? '选已有的' : '新起一个'}
                </Button>
              </div>
            </Field>
          </div>
          <Field label="简述" count={f.description.length} max={LIMITS.description}>
            <input data-testid="skill-description" className={input} value={f.description} onChange={(e) => set((d) => { d.description = e.target.value })} />
          </Field>
          <Field label="适用场景" count={f.scenarios.length} max={LIMITS.scenarios}>
            <input className={input} value={f.scenarios} placeholder="例如：季度汇报、项目复盘" onChange={(e) => set((d) => { d.scenarios = e.target.value })} />
          </Field>
          <div className="flex flex-wrap items-end gap-x-6 gap-y-3">
            <div>
              <div className="mb-1 text-xs text-graphite">建议的生成方式</div>
              <Segmented<'' | GenMode> value={f.config.gen_mode ?? ''} onChange={(v) => set((d) => { d.config.gen_mode = v || null })}
                options={[{ value: '', label: '不指定' }, { value: 'template', label: '模板' }, { value: 'html', label: 'HTML 自由设计' }]} />
            </div>
            <Field label="默认页数" className="w-28">
              <input type="number" min={3} max={40} className={input} value={f.config.page_count.default ?? ''}
                onChange={(e) => set((d) => { d.config.page_count.default = e.target.value ? Number(e.target.value) : null })} />
            </Field>
            <label className="flex h-8 items-center gap-2 text-[13px] text-graphite">
              <input type="checkbox" checked={f.config.density === 'sparse'} onChange={(e) => set((d) => { d.config.density = e.target.checked ? 'sparse' : null })} />
              每页字少（字放大、不提示内容太少）
            </label>
          </div>
          <div>
            <div className="mb-1 text-xs text-graphite">开工前要问的问题（最多 3 个，能推断的 agent 不会问）</div>
            <div className="space-y-1.5">
              {qs.map((q, i) => (
                <div key={i} className="flex items-center gap-2">
                  <input className={input} value={q} maxLength={LIMITS.question} placeholder={`问题 ${i + 1}`}
                    onChange={(e) => set((d) => { d.config.questions = [...qs]; d.config.questions[i] = e.target.value })} />
                  {qs.length > 1 && <button title="删除这个问题" onClick={() => set((d) => { d.config.questions = qs.filter((_, j) => j !== i) })}
                    className="text-mist hover:text-laser cursor-pointer"><X size={14} /></button>}
                </div>
              ))}
              {qs.length < 3 && <button onClick={() => set((d) => { d.config.questions = [...qs, ''] })}
                className="flex items-center gap-1 text-xs text-graphite hover:text-ink cursor-pointer"><Plus size={13} /> 再加一个问题</button>}
            </div>
          </div>
          <Field label="规则正文（Markdown，只当文字交给模型参考，不会执行）" count={f.markdown.length} max={LIMITS.markdown}>
            <textarea data-testid="skill-markdown" value={f.markdown} onChange={(e) => set((d) => { d.markdown = e.target.value })}
              className="scrollbar-thin h-[280px] w-full resize-y rounded-md border border-line bg-paper p-2.5 font-mono text-xs leading-5 outline-none focus:border-primary/50" />
          </Field>
          <div className="flex items-center gap-2 text-xs text-mist">
            <Button variant="secondary" size="sm" onClick={tidy} disabled={tidying || !f.markdown.trim()} data-testid="skill-tidy">
              {tidying ? <Spinner /> : <Wand2 size={13} />} 整理成标准格式
            </Button>
            <span>{tidied ? '已整理成 7 节，请检查后再保存。' : '让 AI 把规则归到 7 节里（调用一次模型），你看过再保存。'}</span>
          </div>
        </div>
        {errors.length > 0 && <div data-testid="skill-errors" className="mt-3 text-[13px] text-laser">{errors.join('；')}</div>}
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>取消</Button>
          <Button data-testid="skill-save" onClick={save} disabled={saving}>{saving && <Spinner />} 保存</Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}

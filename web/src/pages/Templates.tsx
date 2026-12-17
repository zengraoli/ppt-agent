import { FileUp, Loader2, Plus, RefreshCw, Sparkles, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '@/api/client'
import type { CheckKind, Slide, TemplateCheck, TemplateInfo } from '@/api/types'
import { displayFont, useFonts } from '@/components/FontLoader'
import { Button, Chip } from '@/components/ui/button'
import { Dialog, DialogContent } from '@/components/ui/overlay'
import { SlideView } from '@/deck/SlideView'
import { TemplateThumb } from '@/templates/TemplateThumb'

const SOURCE = { builtin: '内置', generated: '自己生成', from_image: '按图片生成', imported: '导入的' } as const
const FILTERS = [{ v: 'all', l: '全部' }, { v: 'builtin', l: '内置' }, { v: 'generated', l: '自己生成的' }, { v: 'from_image', l: '按图片生成的' }, { v: 'imported', l: '导入的' }] as const

export function Swatches({ t }: { t: TemplateInfo }) {
  return (
    <div className="flex gap-1">
      {(['bg', 'primary', 'secondary', 'accent', 'text'] as const).map((k) => (
        <span key={k} title={k} className="h-2.5 w-2.5 rounded-full border border-line" style={{ background: t.palette[k] }} />
      ))}
    </div>
  )
}

const KIND_CN: Record<CheckKind, string> = { cover: '封面', toc: '目录', section: '章节页', end: '结束页' }

/** One line with the template check result (v0.3.2) and, for imported / generated templates, a re-check button. */
export function CheckRow({ t, onChecked }: { t: TemplateInfo; onChecked: (c: TemplateCheck) => void }) {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const c = t.check
  const kinds = (Object.keys(KIND_CN) as CheckKind[]).filter((k) => c?.pages[k])
  const fixed = kinds.filter((k) => c!.pages[k]!.status === 'fixed')
  const bad = kinds.filter((k) => c!.pages[k]!.status === 'problem')
  const notes = kinds.flatMap((k) => (c!.pages[k]!.status === 'fixed' ? c!.pages[k]!.problems : []))
  const run = async () => {
    setBusy(true)
    setErr('')
    try { onChecked(await api.checkTemplate(t.id)) } catch (e) { setErr(e instanceof Error ? e.message : String(e)) } finally { setBusy(false) }
  }
  if (t.source === 'builtin' && !c) return null
  return (
    <div data-testid="template-check" className="mt-3 rounded border border-line px-3 py-2 text-xs text-graphite">
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1 space-y-1">
          {busy && <p>正在检查封面、目录、章节页和结束页……</p>}
          {!busy && !c && <p>还没检查过封面和目录的文字有没有压到装饰、看不看得清。</p>}
          {!busy && c?.error && <p className="text-laser">{c.error}</p>}
          {!busy && c && !c.error && !fixed.length && !bad.length && <p>体检通过：封面、目录、章节页和结束页的文字不压装饰、看得清。</p>}
          {!busy && fixed.length > 0 && <p>体检已调整{fixed.map((k) => KIND_CN[k]).join('、')}的文字区域，避开背景上的装饰。</p>}
          {!busy && bad.map((k) => <p key={k} className="text-laser">{KIND_CN[k]}仍有问题：{c!.pages[k]!.problems.join('；')}</p>)}
          {!busy && notes.map((n) => <p key={n}>{n}</p>)}
          {!busy && (fixed.length > 0 || bad.length > 0) && (
            <p className="text-mist">体检只保证文字不压装饰、看得清，不会让文字对齐背景上的装饰（比如给编号留的圆点）；文字区域窄时字号会变小。</p>
          )}
          {err && <p className="text-laser">检查失败：{err}</p>}
        </div>
        {t.source !== 'builtin' && (
          <Button variant="secondary" disabled={busy} onClick={run} className="shrink-0 whitespace-nowrap">
            {busy ? <Loader2 size={13} className="animate-spin" /> : <RefreshCw size={13} />} 重新检查
          </Button>
        )}
      </div>
    </div>
  )
}

export function TemplatePreview({ t: initial, onClose, onDelete, onChanged }: {
  t: TemplateInfo; onClose: () => void; onDelete?: () => void; onChanged?: () => void
}) {
  const [samples, setSamples] = useState<Slide[]>([])
  const [t, setT] = useState(initial)
  const fonts = useFonts((s) => s.fonts)
  const navigate = useNavigate()
  const loadSamples = () => api.templateSamples(t.id).then(setSamples).catch(() => undefined)
  useEffect(() => { loadSamples() }, [t.id])  // eslint-disable-line react-hooks/exhaustive-deps
  const checked = (c: TemplateCheck) => {
    setT({ ...t, check: c })
    loadSamples()
    onChanged?.()
  }
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent title={t.name}>
        <p className="text-[13px] text-graphite">{t.style_brief}</p>
        <div className="mt-2 flex items-center gap-4 text-xs text-graphite">
          <Swatches t={t} />
          <span>标题 {displayFont(fonts, t.fonts.title)} · 正文 {displayFont(fonts, t.fonts.body)}</span>
          <span>{SOURCE[t.source]}</span>
        </div>
        {t.source === 'imported' && t.origin_file && <p className="mt-1 text-xs text-mist">导入自 {t.origin_file}，只取了风格；字体已换成开源字体。</p>}
        <CheckRow t={t} onChecked={checked} />
        <div className="mt-4 grid grid-cols-3 gap-3">
          {samples.map((s) => <SlideView key={s.id} slide={s} width={292} className="rounded border border-line" />)}
        </div>
        <div className="mt-5 flex justify-end gap-2">
          {onDelete && t.source !== 'builtin' && <Button variant="ghost" className="text-laser" onClick={onDelete}><Trash2 size={14} /> 删除</Button>}
          <Button onClick={() => navigate('/', { state: { templateId: t.id } })}>用这个模板做 PPT</Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}

export default function Templates() {
  const [items, setItems] = useState<TemplateInfo[]>([])
  const [filter, setFilter] = useState<(typeof FILTERS)[number]['v']>('all')
  const [preview, setPreview] = useState<TemplateInfo | null>(null)
  const fonts = useFonts((s) => s.fonts)
  const load = () => api.listTemplates().then(setItems)
  useEffect(() => { load() }, [])
  const shown = items.filter((t) => filter === 'all' || t.source === filter)

  const remove = async (t: TemplateInfo) => {
    if (!confirm(`删除模板“${t.name}”？`)) return
    await api.deleteTemplate(t.id)
    setPreview(null)
    load()
  }

  return (
    <div className="scrollbar-thin h-full overflow-y-auto">
      <div className="mx-auto max-w-[1100px] px-10 pb-16 pt-12">
        <div className="flex items-end justify-between">
          <div>
            <h1 className="font-serif text-[36px] font-semibold leading-[48px]">模板库</h1>
            <p className="mt-2 text-sm text-graphite">一套模板包含背景、部件（外框、标题框、页码、装饰图）、配色和字体。生成 PPT 时在大纲卡上选择。</p>
          </div>
          <div className="flex gap-2">
            <Link to="/templates/import"><Button variant="secondary"><FileUp size={15} /> 导入 PPTX</Button></Link>
            <Link to="/templates/new"><Button><Sparkles size={15} /> 生成新模板</Button></Link>
          </div>
        </div>
        <div className="mt-6 flex gap-2">
          {FILTERS.map((f) => <Chip key={f.v} selected={filter === f.v} onClick={() => setFilter(f.v)}>{f.l}</Chip>)}
        </div>
        <div className="mt-6 grid grid-cols-[repeat(auto-fill,minmax(220px,1fr))] gap-x-6 gap-y-8">
          <Link to="/templates/new" className="flex aspect-video flex-col items-center justify-center rounded-md border border-dashed border-mist text-[13px] text-graphite hover:border-graphite hover:text-ink">
            <Plus size={20} /> <span className="mt-1 font-medium">生成新模板</span>
            <span className="mt-1 text-xs text-mist">描述风格，或者上传一张参考图。</span>
          </Link>
          {shown.map((t) => (
            <div key={t.id} className="group">
              <button onClick={() => setPreview(t)} className="block w-full cursor-pointer">
                <TemplateThumb t={t} width={240} className="!w-full !h-auto aspect-video" />
              </button>
              <div className="mt-2 flex items-center text-[13px]">
                <span className="font-medium">{t.name}</span>
                <span className="ml-auto text-xs text-graphite">{SOURCE[t.source]}</span>
              </div>
              <div className="mt-1 flex items-center">
                <Swatches t={t} />
                <span className="ml-auto truncate text-xs text-mist">{displayFont(fonts, t.fonts.title)}{t.fonts.body !== t.fonts.title ? ` + ${displayFont(fonts, t.fonts.body)}` : ''}</span>
                {t.source !== 'builtin' && (
                  <button title="删除" onClick={() => remove(t)} className="ml-2 hidden text-mist hover:text-laser group-hover:block cursor-pointer"><Trash2 size={13} /></button>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
      {preview && <TemplatePreview t={preview} onClose={() => setPreview(null)} onDelete={() => remove(preview)} onChanged={load} />}
    </div>
  )
}

import { FileUp, Plus, Sparkles, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '@/api/client'
import type { Slide, TemplateInfo } from '@/api/types'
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

export function TemplatePreview({ t, onClose, onDelete }: { t: TemplateInfo; onClose: () => void; onDelete?: () => void }) {
  const [samples, setSamples] = useState<Slide[]>([])
  const fonts = useFonts((s) => s.fonts)
  const navigate = useNavigate()
  useEffect(() => { api.templateSamples(t.id).then(setSamples).catch(() => undefined) }, [t.id])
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
      {preview && <TemplatePreview t={preview} onClose={() => setPreview(null)} onDelete={() => remove(preview)} />}
    </div>
  )
}

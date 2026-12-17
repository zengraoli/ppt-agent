import { ArrowLeft, Download, Trash2, Wand2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { api } from '@/api/client'
import type { Deck, ShowcaseEntry } from '@/api/types'
import { Button, Spinner } from '@/components/ui/button'
import { SlideView } from '@/deck/SlideView'
import { cn, downloadBlob } from '@/lib/utils'
import { MODE_CN } from './Showcase'

/** One showcase entry, read-only: thumbnails, a large page, "照这个做", export, delete (local ones only). */
export default function ShowcaseView() {
  const { id } = useParams<{ id: string }>()
  const [data, setData] = useState<{ demo: ShowcaseEntry; deck: Deck } | null>(null)
  const [cur, setCur] = useState(0)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const [w, setW] = useState(800)
  const navigate = useNavigate()
  useEffect(() => { if (id) api.getShowcase(id).then(setData).catch((e) => setErr((e as Error).message)) }, [id])
  useEffect(() => {
    const el = box.current
    if (!el) return
    const ro = new ResizeObserver(() => setW(Math.max(320, el.clientWidth)))
    ro.observe(el)
    return () => ro.disconnect()
  }, [data])
  if (err) return <p className="p-10 text-[13px] text-laser">{err}</p>
  if (!data) return <div className="p-10 text-center"><Spinner /></div>
  const { demo, deck } = data
  const follow = () => navigate('/', {
    state: { skillId: demo.skill?.id, genMode: demo.gen_mode, templateId: demo.gen_mode === 'html' ? undefined : demo.template_id ?? undefined,
      styleHint: demo.style_brief || undefined },
  })
  const exportPptx = async () => {
    setBusy(true)
    try {
      const r = await fetch(`/api/showcase/${demo.id}/export.pptx`)
      if (!r.ok) throw new Error(`导出失败（${r.status}）`)
      downloadBlob(await r.blob(), `${(demo.title || 'presentation').replace(/[\\/:*?"<>|]/g, '_')}.pptx`)
    } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  const remove = async () => {
    if (!confirm(`从精品示例里删除“${demo.title}”？原来的 PPT 不受影响。`)) return
    await api.deleteShowcase(demo.id)
    navigate('/showcase')
  }
  return (
    <div className="flex h-full flex-col">
      <header className="flex shrink-0 flex-wrap items-center gap-2 border-b border-line bg-chalk px-5 py-2.5">
        <button title="返回精品示例" onClick={() => navigate('/showcase')} className="rounded p-1.5 text-graphite hover:bg-paper cursor-pointer"><ArrowLeft size={16} /></button>
        <div className="min-w-0 flex-1">
          <h1 className="truncate font-serif text-base font-semibold">{demo.title}</h1>
          <div className="flex flex-wrap gap-x-3 text-xs text-graphite">
            {demo.source === 'local' && <span className="text-ink">本机</span>}
            <span>{demo.skill?.name ?? '没用技能'}</span><span>{MODE_CN[demo.gen_mode] ?? demo.gen_mode}</span><span>{demo.pages} 页</span>
          </div>
        </div>
        {demo.source === 'local' && <Button variant="ghost" className="text-laser" onClick={remove} data-testid="showcase-delete"><Trash2 size={14} /> 删除</Button>}
        <Button variant="secondary" onClick={exportPptx} disabled={busy} data-testid="showcase-export">{busy ? <Spinner /> : <Download size={14} />} 导出 PPTX</Button>
        <Button onClick={follow} data-testid="showcase-follow"><Wand2 size={14} /> 照这个做</Button>
      </header>
      {demo.note && <div data-testid="showcase-note" className="shrink-0 border-b border-line bg-paper px-5 py-1.5 text-xs text-graphite">{demo.note}</div>}
      <div className="flex min-h-0 flex-1">
        <div className="scrollbar-thin w-[200px] shrink-0 space-y-2 overflow-y-auto border-r border-line p-3">
          {deck.slides.map((s, i) => (
            <button key={s.id} onClick={() => setCur(i)} className={cn('block w-full rounded border cursor-pointer', i === cur ? 'border-select' : 'border-line hover:border-mist')}>
              <SlideView slide={s} width={172} />
            </button>
          ))}
        </div>
        <div className="scrollbar-thin min-w-0 flex-1 overflow-y-auto bg-screen p-6">
          <div ref={box} className="mx-auto max-w-[1100px]">
            <SlideView slide={deck.slides[cur]} width={w} className="rounded shadow-[0_10px_40px_rgba(0,0,0,0.5)]" />
            {deck.slides[cur]?.notes && <p className="mt-4 whitespace-pre-wrap text-[13px] text-graphite">{deck.slides[cur].notes}</p>}
          </div>
        </div>
      </div>
    </div>
  )
}

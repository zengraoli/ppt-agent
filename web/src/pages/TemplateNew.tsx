import { Check, Info, Loader2, Upload, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, postSSE } from '@/api/client'
import type { Slide, TemplateInfo } from '@/api/types'
import { displayFont, useFonts } from '@/components/FontLoader'
import { Button, Spinner } from '@/components/ui/button'
import { SlideView } from '@/deck/SlideView'
import { cn } from '@/lib/utils'

const STEPS = [['spec', '提炼风格'], ['cover', '绘制封面背景'], ['section', '绘制章节页背景'], ['content', '绘制内容页背景'], ['safe', '识别留白区域'], ['check', '检查封面和目录']] as const
const BG_LABEL = { cover: '封面和结束页', section: '章节页', content: '内容页和目录' } as const

export default function TemplateNew() {
  const [style, setStyle] = useState('')
  const [name, setName] = useState('')
  const [refFile, setRefFile] = useState<{ file: File; url: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState<Record<string, boolean>>({})
  const [active, setActive] = useState<string | null>(null)
  const [result, setResult] = useState<{ template: TemplateInfo & { seconds?: number }; samples: Slide[] } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [elapsed, setElapsed] = useState(0)
  const input = useRef<HTMLInputElement>(null)
  const fonts = useFonts((s) => s.fonts)
  const navigate = useNavigate()

  useEffect(() => {
    if (!busy) return
    const t0 = Date.now()
    const timer = setInterval(() => setElapsed(Math.round((Date.now() - t0) / 1000)), 1000)
    return () => clearInterval(timer)
  }, [busy])

  const run = async () => {
    setBusy(true); setError(null); setResult(null); setDone({}); setActive(null)
    try {
      let reference_file_id: string | undefined
      if (refFile) {
        reference_file_id = (await api.uploadLooseFile(refFile.file)).id
      }
      await postSSE('/api/templates/generate', { style_text: style, reference_file_id, name: name || undefined }, (ev, data) => {
        if (ev === 'progress') {
          if (data.state === 'start') setActive(data.step)
          else setDone((d) => ({ ...d, [data.step]: true }))
        } else if (ev === 'done') {
          setResult(data); setName(data.template.name)
        } else if (ev === 'error') setError(data.message)
      })
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false); setActive(null)
    }
  }

  const save = async () => {
    if (!result) return
    if (name && name !== result.template.name) await api.renameTemplate(result.template.id, name)
    navigate('/templates')
  }

  const t = result?.template
  return (
    <div className="flex h-full">
      <div className="flex w-[400px] shrink-0 flex-col border-r border-line px-10 pb-6 pt-10">
        <div className="text-xs text-graphite"><Link to="/templates" className="hover:underline">模板库</Link> <span className="mx-1">›</span> 模板工坊</div>
        <h1 className="mt-4 font-serif text-[36px] font-semibold leading-[48px]">模板工坊</h1>
        <label className="mt-6 text-[13px] font-medium">想要什么风格</label>
        <textarea value={style} onChange={(e) => setStyle(e.target.value)} rows={5}
          placeholder="例如：莫兰迪色系的清新水彩，米白纸纹底色，四角有灰粉和灰绿的笔触，中间留白，配一圈细金线。"
          className="mt-2 resize-none rounded-md border border-line bg-chalk p-3 text-sm outline-none focus:border-mist" />
        <label className="mt-5 text-[13px] font-medium">参考图，可以不传</label>
        <div className="mt-2 flex gap-3">
          {refFile && (
            <div className="relative">
              <img src={refFile.url} alt="" className="h-[72px] w-32 rounded border border-line object-cover" />
              <button onClick={() => setRefFile(null)} className="absolute -right-2 -top-2 rounded-full bg-chalk p-0.5 shadow cursor-pointer"><X size={12} /></button>
            </div>
          )}
          <button onClick={() => input.current?.click()} className="flex h-[72px] w-32 flex-col items-center justify-center rounded border border-dashed border-mist text-xs text-graphite hover:text-ink cursor-pointer">
            <Upload size={16} /> 上传图片
          </button>
          <input ref={input} type="file" accept="image/png,image/jpeg" hidden onChange={(e) => {
            const f = e.target.files?.[0]; if (f) setRefFile({ file: f, url: URL.createObjectURL(f) }); e.target.value = ''
          }} />
        </div>
        <p className="mt-2 text-xs text-mist">只学习风格，不会照搬图里的文字和 logo。</p>
        <label className="mt-5 text-[13px] font-medium">模板名称</label>
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="不填会自动取名"
          className="mt-2 h-9 rounded-md border border-line bg-chalk px-3 text-sm outline-none focus:border-mist" />
        <div className="mt-auto flex items-center pt-6">
          <span className="text-xs text-graphite">生成一次大约需要 1–2 分钟。</span>
          <Button className="ml-auto" onClick={run} disabled={busy || (!style.trim() && !refFile)}>{busy && <Spinner />} {result ? '重新生成' : '开始生成'}</Button>
        </div>
      </div>
      <div className="scrollbar-thin min-w-0 flex-1 overflow-y-auto px-10 pb-8 pt-10">
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-[13px] text-graphite">
          {STEPS.map(([k, l]) => (
            <span key={k} className={cn('flex items-center gap-1.5', done[k] && 'text-ink')}>
              {done[k] ? <Check size={14} /> : active === k ? <Loader2 size={14} className="animate-spin" /> : <span className="h-3.5 w-3.5 rounded-full border border-mist" />} {l}
            </span>
          ))}
          {(busy || t?.seconds) && <span className="text-xs text-mist">用时 {busy ? elapsed : Math.round(t?.seconds ?? 0)} 秒</span>}
        </div>
        {error && <p className="mt-4 text-[13px] text-laser">{error}</p>}
        {!t && !busy && !error && <p className="mt-16 text-center text-sm text-mist">在左边描述风格或上传参考图，然后点"开始生成"。</p>}
        {t && (
          <>
            <h2 className="mt-8 text-[13px] font-medium">三张背景</h2>
            <div className="mt-3 grid grid-cols-3 gap-4">
              {(['cover', 'section', 'content'] as const).map((k) => {
                const bg = t.backgrounds![k]
                return (
                  <div key={k}>
                    <div className="relative aspect-video overflow-hidden rounded border border-line" style={{ backgroundImage: `url("${t.previews[k]}")`, backgroundSize: '100% 100%' }}>
                      <div className="absolute border border-dashed border-ink/50" style={{ left: `${bg.safe_area.x * 100}%`, top: `${bg.safe_area.y * 100}%`, width: `${bg.safe_area.w * 100}%`, height: `${bg.safe_area.h * 100}%` }} />
                    </div>
                    <div className="mt-1.5 text-xs text-graphite">{BG_LABEL[k]}</div>
                  </div>
                )
              })}
            </div>
            <p className="mt-2 flex items-center gap-1.5 text-xs text-graphite"><Info size={13} /> 虚线框是程序识别出的留白区域，文字只会排在这里面。</p>
            <h2 className="mt-8 text-[13px] font-medium">配色和字体</h2>
            <div className="mt-3 flex items-center gap-10">
              <div className="flex gap-4">
                {(['bg', 'primary', 'secondary', 'accent', 'text', 'text_muted'] as const).map((k) => (
                  <div key={k} className="flex flex-col items-center gap-1 text-[11px] text-graphite">
                    <span className="h-7 w-7 rounded-full border border-line" style={{ background: t.palette[k] }} />
                    {{ bg: '背景', primary: '主色', secondary: '辅色', accent: '强调', text: '文字', text_muted: '次要文字' }[k]}
                  </div>
                ))}
              </div>
              <div className="text-sm leading-7">
                <div><span className="mr-3 text-xs text-graphite">标题</span><span style={{ fontFamily: `'${t.fonts.title}'`, fontWeight: 700 }} className="text-lg">{displayFont(fonts, t.fonts.title)}</span></div>
                <div><span className="mr-3 text-xs text-graphite">正文</span><span style={{ fontFamily: `'${t.fonts.body}'` }}>{displayFont(fonts, t.fonts.body)}</span></div>
              </div>
            </div>
            <h2 className="mt-8 text-[13px] font-medium">样例页面</h2>
            <div className="mt-3 grid grid-cols-3 gap-4">
              {result!.samples.map((s) => <SlideView key={s.id} slide={s} width={260} className="rounded border border-line" />)}
            </div>
            <div className="mt-8 flex items-center">
              <span className="text-xs text-graphite">已存进模板库，之后在大纲卡上就能选到。</span>
              <Button className="ml-auto" onClick={save}>保存到模板库</Button>
            </div>
          </>
        )}
      </div>
    </div>
  )
}

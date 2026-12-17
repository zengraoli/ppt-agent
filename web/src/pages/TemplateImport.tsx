import { Check, FileUp, Info, Loader2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, postSSE } from '@/api/client'
import type { ImportReport, Slide, TemplateInfo } from '@/api/types'
import { displayFont, useFonts } from '@/components/FontLoader'
import { Button, Spinner } from '@/components/ui/button'
import { SlideView } from '@/deck/SlideView'
import { cn, formatSize } from '@/lib/utils'

const STEPS = [['read', '读取文件'], ['classify', '识别页面类型'], ['extract', '提取部件'], ['preview', '生成预览'], ['check', '检查封面和目录']] as const
const KINDS = [['cover', '封面'], ['toc', '目录'], ['section', '章节页'], ['content', '内容页'], ['end', '结束页']] as const
const PALETTE = { bg: '背景', primary: '主色', secondary: '辅色', accent: '强调', text: '文字', text_muted: '次要文字' } as const

type Result = { template: TemplateInfo; samples: Slide[]; report: ImportReport }

/** Import a .pptx as a template (Figma 19:258). Only the style is kept; cancelling deletes the imported template. */
export default function TemplateImport() {
  const [file, setFile] = useState<File | null>(null)
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState<Record<string, boolean>>({})
  const [active, setActive] = useState<string | null>(null)
  const [result, setResult] = useState<Result | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [elapsed, setElapsed] = useState(0)
  const [dragOver, setDragOver] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const fonts = useFonts((s) => s.fonts)
  const navigate = useNavigate()

  useEffect(() => {
    if (!busy) return
    const t0 = Date.now()
    const timer = setInterval(() => setElapsed(Math.round((Date.now() - t0) / 1000)), 1000)
    return () => clearInterval(timer)
  }, [busy])

  // a reused template (same file imported before) belongs to the library already: never delete it here
  const discard = async (r: Result | null) => { if (r && !r.report.reused) await api.deleteTemplate(r.template.id).catch(() => undefined) }

  const run = async (f: File | null = file, force = false) => {
    if (!f) return
    await discard(result)
    setBusy(true); setError(null); setResult(null); setDone({}); setActive(null)
    const form = new FormData()
    form.append('file', f)
    if (force) form.append('force', '1')
    try {
      await postSSE('/api/templates/import', form, (ev, data) => {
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

  const pick = (f: File | undefined) => {
    if (!f) return
    if (!/\.pptx$/i.test(f.name)) { setError(/\.(ppt|pptm)$/i.test(f.name) ? '只支持 .pptx：请另存为 .pptx 后再导入' : '只支持 .pptx 文件'); return }
    setFile(f)
    run(f)
  }

  const save = async () => {
    if (!result) return
    if (name.trim() && name !== result.template.name) await api.renameTemplate(result.template.id, name.trim())
    navigate('/templates')
  }
  const cancel = async () => {
    await discard(result)
    setResult(null); setFile(null); setDone({}); setName('')
  }

  const t = result?.template
  const rep = result?.report
  const body = t?.slots?.content?.body
  const fontMap = Object.entries(rep?.font_map ?? {}).filter(([a, b]) => a !== b)
  return (
    <div className="flex h-full">
      <div className="flex w-[420px] shrink-0 flex-col border-r border-line px-10 pb-6 pt-10">
        <div className="text-xs text-graphite"><Link to="/templates" className="hover:underline">模板库</Link> <span className="mx-1">›</span> 导入 PPTX</div>
        <h1 className="mt-4 font-serif text-[36px] font-semibold leading-[48px]">导入 PPTX 模板</h1>
        <label className="mt-6 text-[13px] font-medium">模板文件</label>
        <button data-testid="import-drop" onClick={() => input.current?.click()}
          onDragOver={(e) => { e.preventDefault(); setDragOver(true) }} onDragLeave={() => setDragOver(false)}
          onDrop={(e) => { e.preventDefault(); setDragOver(false); pick(e.dataTransfer.files?.[0]) }}
          className={cn('mt-2 flex min-h-[64px] flex-col justify-center rounded-md border bg-chalk px-4 py-3 text-left text-sm cursor-pointer',
            dragOver ? 'border-select' : file ? 'border-line' : 'border-dashed border-mist hover:border-graphite')}>
          {file
            ? <><span className="truncate">{file.name}</span><span className="mt-0.5 text-xs text-graphite">{formatSize(file.size)}{rep?.slide_count ? `，共 ${rep.slide_count} 页` : ''}</span></>
            : <span className="flex items-center gap-2 text-graphite"><FileUp size={16} /> 选择或拖入一个 .pptx 文件（不超过 50 MB）</span>}
        </button>
        <input ref={input} type="file" accept=".pptx,application/vnd.openxmlformats-officedocument.presentationml.presentation" hidden
          onChange={(e) => { pick(e.target.files?.[0]); e.target.value = '' }} />
        <p className="mt-2 text-xs text-mist">也可以在对话里上传 PPTX，并说"用这个模板"。</p>
        <label className="mt-6 text-[13px] font-medium">从文件里取什么</label>
        <ul className="mt-2 space-y-1.5 text-[13px] text-graphite">
          <li className="flex gap-2"><Check size={14} className="mt-0.5 shrink-0 text-ink" /> 背景图：封面、目录、章节页</li>
          <li className="flex gap-2"><Check size={14} className="mt-0.5 shrink-0 text-ink" /> 部件：外框、标题框、页码、装饰图</li>
          <li className="flex gap-2"><Check size={14} className="mt-0.5 shrink-0 text-ink" /> 配色：从形状和文字的颜色里统计</li>
          <li className="flex gap-2"><Check size={14} className="mt-0.5 shrink-0 text-ink" /> 字体：换成最接近的开源字体</li>
        </ul>
        <p className="mt-2 text-xs leading-5 text-mist">只取风格，不复刻模板里每一页的图示，示例照片不会保留。没有 Office 的电脑上装饰可能取不全。导入的模板只存在这台电脑上。</p>
        <label className="mt-6 text-[13px] font-medium">模板名称</label>
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="导入后自动取名" disabled={!result}
          className="mt-2 h-9 rounded-md border border-line bg-chalk px-3 text-sm outline-none focus:border-mist disabled:opacity-50" />
        <div className="mt-auto flex items-center pt-6">
          <span className="text-xs text-graphite">读取一个文件不到 1 分钟，不调用绘图模型。</span>
          <Button variant="secondary" className="ml-auto" onClick={() => run(file, true)} disabled={busy || !file}>{busy && <Spinner />} 重新识别</Button>
        </div>
      </div>
      <div className="scrollbar-thin min-w-0 flex-1 overflow-y-auto px-10 pb-8 pt-10">
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-[13px] text-graphite">
          {STEPS.map(([k, l]) => (
            <span key={k} className={cn('flex items-center gap-1.5', done[k] && 'text-ink')}>
              {done[k] ? <Check size={14} /> : active === k ? <Loader2 size={14} className="animate-spin" /> : <span className="h-3.5 w-3.5 rounded-full border border-mist" />} {l}
            </span>
          ))}
          {busy ? <span className="text-xs text-mist">用时 {elapsed} 秒</span>
            : rep && <span className="text-xs text-mist">{rep.reused ? '复用之前的导入结果' : `用时 ${Math.max(1, Math.round(rep.seconds ?? 0))} 秒`}</span>}
        </div>
        {error && <p data-testid="import-error" className="mt-4 text-[13px] text-laser">{error}</p>}
        {!t && !busy && !error && <p className="mt-16 text-center text-sm text-mist">在左边选择一个 .pptx 模板文件。</p>}
        {t && rep && (
          <div data-testid="import-result">
            {rep.reused && (
              <p data-testid="import-reused" className="mt-6 rounded-md border border-line bg-paper px-3 py-2 text-[13px] text-graphite">
                这个文件之前导入过（模板"{t.name}"），直接用了原来的结果，没有重新识别。需要重新识别时点左下角的"重新识别"。
              </p>
            )}
            <h2 className="mt-8 text-[13px] font-medium">识别出的页面</h2>
            <div className="mt-3 grid grid-cols-5 gap-3">
              {KINDS.map(([k, label]) => {
                const page = rep.pages[k]
                const thumb = rep.thumbs?.[k]
                const borrowed = k === 'end' && page !== undefined && page === (rep.pages.section ?? rep.pages.cover) && rep.notes.some((n) => n.includes('结束页'))
                return (
                  <div key={k} data-testid={`import-page-${k}`}>
                    <div className="relative aspect-video overflow-hidden rounded border border-line bg-paper">
                      {thumb && <img src={thumb} alt="" className="h-full w-full object-cover" />}
                      {k === 'content' && body && (
                        <div className="absolute border-2 border-dashed border-select" style={{ left: `${body.x / 12.8}%`, top: `${body.y / 7.2}%`, width: `${body.w / 12.8}%`, height: `${body.h / 7.2}%` }} />
                      )}
                    </div>
                    <div className="mt-1.5 text-xs text-ink">{label}</div>
                    <div className="text-xs text-graphite">{page ? `${borrowed ? '借用' : '来自'}第 ${page} 页` : '没有找到'}</div>
                  </div>
                )
              })}
            </div>
            <p className="mt-3 flex items-start gap-1.5 text-xs text-graphite"><Info size={13} className="mt-0.5 shrink-0" />
              蓝色虚线框是正文区域。{rep.kept.map((k) => k.as).filter((v, i, a) => a.indexOf(v) === i).join('、')}会保留成部件，每一页都带上。
              识别方式：{rep.by === 'model' ? '模型看缩略图判断' : '按规则判断'}；缩略图来自{rep.renderer === 'com' ? '本机 Office 渲染' : '程序画的结构预览'}。</p>
            {rep.notes.length > 0 && (
              <ul data-testid="import-notes" className="mt-2 space-y-1 text-xs text-graphite">{rep.notes.map((n, i) => <li key={i}>· {n}</li>)}</ul>
            )}
            {rep.dropped.length > 0 && (
              <p className="mt-1 text-xs text-mist">丢掉了 {rep.dropped.length} 个元素：{Object.entries(rep.dropped.reduce<Record<string, number>>((m, d) => ({ ...m, [d.reason]: (m[d.reason] ?? 0) + 1 }), {})).map(([r, n]) => `${r} ${n} 个`).join('，')}。</p>
            )}
            <h2 className="mt-8 text-[13px] font-medium">配色和字体</h2>
            <div className="mt-3 flex flex-wrap items-center gap-10">
              <div className="flex gap-4">
                {(Object.keys(PALETTE) as (keyof typeof PALETTE)[]).map((k) => (
                  <div key={k} className="flex flex-col items-center gap-1 text-[11px] text-graphite">
                    <span className="h-7 w-7 rounded-full border border-line" style={{ background: t.palette[k] }} />{PALETTE[k]}
                  </div>
                ))}
              </div>
              <div className="text-sm leading-7">
                <div><span className="mr-3 text-xs text-graphite">标题</span><span style={{ fontFamily: `'${t.fonts.title}'`, fontWeight: 700 }} className="text-lg">{displayFont(fonts, t.fonts.title)}</span></div>
                <div><span className="mr-3 text-xs text-graphite">正文</span><span style={{ fontFamily: `'${t.fonts.body}'` }}>{displayFont(fonts, t.fonts.body)}</span></div>
                {fontMap.length > 0 && (
                  <div data-testid="import-fontmap" className="text-xs text-graphite">原文件用的 {fontMap.map(([a]) => a).join('、')} 不能随软件分发，已换成 {[...new Set(fontMap.map(([, b]) => displayFont(fonts, b)))].join('、')}</div>
                )}
              </div>
            </div>
            <h2 className="mt-8 text-[13px] font-medium">样例页面</h2>
            <div className="mt-3 grid grid-cols-3 gap-4">
              {result!.samples.map((s) => <SlideView key={s.id} slide={s} width={232} className="rounded border border-line" />)}
            </div>
            <div className="mt-8 flex items-center gap-2">
              <span className="text-xs text-graphite">保存后只存在这台电脑上，可以在大纲卡上选用。</span>
              <Button variant="ghost" className="ml-auto text-graphite" onClick={cancel}>{rep.reused ? '返回' : '取消'}</Button>
              <Button onClick={save}>保存到模板库</Button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

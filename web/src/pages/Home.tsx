import { ChevronDown, LayoutTemplate, Paperclip, Sparkles } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { api } from '@/api/client'
import type { TemplateInfo } from '@/api/types'
import { FileChip } from '@/chat/FileChip'
import { GUIDE_VERSION, GenModeGuide, HelpButton } from '@/components/GenModeGuide'
import { Button, Spinner } from '@/components/ui/button'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/overlay'
import { pastedFiles } from '@/lib/paste'
import { cn } from '@/lib/utils'
import { useUi } from '@/store/ui'
import { TemplateThumb } from '@/templates/TemplateThumb'

export const ACCEPT = '.pdf,.docx,.pptx,.xlsx,.csv,.md,.markdown,.txt,.png,.jpg,.jpeg,.doc,.ppt'

export default function Home() {
  const [text, setText] = useState('')
  const [files, setFiles] = useState<File[]>([])
  const [templates, setTemplates] = useState<TemplateInfo[]>([])
  const loc = useLocation()
  const [templateId, setTemplateId] = useState<string | null>((loc.state as { templateId?: string } | null)?.templateId ?? null)
  const [genMode, setGenMode] = useState<'template' | 'html'>('template')  // not remembered between visits (11.1)
  const guideSeen = useUi((s) => s.guideSeen)
  const [guide, setGuide] = useState(guideSeen < GUIDE_VERSION)
  const closeGuide = (v: boolean) => { setGuide(v); if (!v) useUi.getState().setGuideSeen(GUIDE_VERSION) }
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const input = useRef<HTMLInputElement>(null)
  const navigate = useNavigate()

  useEffect(() => { api.listTemplates().then(setTemplates).catch(() => undefined) }, [])

  const addFiles = (list: FileList | File[] | null) => {
    if (!list) return
    // copy now: the FileList is live and gets emptied when the input is reset right after this call
    const picked = [...list]
    const bad = picked.filter((f) => /\.(doc|ppt|xls)$/i.test(f.name))
    if (bad.length) setError(`不支持老格式：${bad.map((f) => f.name).join('、')}。请另存为 .docx / .pptx / .xlsx 后再上传。`)
    const good = picked.filter((f) => !bad.includes(f))
    setFiles((prev) => [...prev, ...good])
  }

  const start = async () => {
    if (!text.trim() && !files.length) return
    setBusy(true)
    setError(null)
    try {
      const conv = await api.createConversation()
      const uploaded = []
      for (const f of files) uploaded.push(await api.uploadFile(conv.id, f))
      navigate(`/c/${conv.id}`, { state: { initial: { text: text.trim(), file_ids: uploaded.map((u) => u.id), files: uploaded, gen_mode: genMode, template_id: genMode === 'html' ? null : templateId } } })
    } catch (e) {
      setError((e as Error).message)
      setBusy(false)
    }
  }

  const tplName = templates.find((t) => t.id === templateId)?.name ?? '自动选择'
  const pickTemplate = (id: string | null) => { setTemplateId(id); setGenMode('template') }
  const opt = (on: boolean) => cn('flex h-7 items-center gap-1.5 rounded-md border px-2.5 text-[13px] outline-none cursor-pointer',
    on ? 'border-primary/50 bg-primary/10 text-ink' : 'border-transparent text-mist hover:text-graphite')

  return (
    <div className="scrollbar-thin h-full overflow-y-auto" onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); addFiles(e.dataTransfer.files) }}>
      <div className="mx-auto w-[760px] max-w-[calc(100%-48px)] pb-16 pt-[84px]">
        <h1 className="font-serif text-[36px] font-semibold leading-[48px]">今天要讲什么？</h1>
        <p className="mt-2.5 text-sm text-graphite">写下主题，或者把大纲、资料、参考图拖进来。</p>
        <div className="mt-6 flex min-h-[428px] flex-col rounded-sm bg-chalk px-12 pb-5 pt-11 shadow-[0_10px_40px_rgba(0,0,0,0.5)]">
          <textarea value={text} onChange={(e) => setText(e.target.value)} autoFocus
            onPaste={(e) => { const fs = pastedFiles(e.clipboardData); if (fs) { e.preventDefault(); addFiles(fs) } }}
            onKeyDown={(e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) start() }}
            placeholder={'例如：根据大纲和代码，做一份《浮游花园》生成艺术课程汇报\n12 页左右，清新一点的风格，课堂汇报用。'}
            className="min-h-[200px] flex-1 resize-none bg-transparent font-serif text-[26px] leading-[44px] outline-none placeholder:text-[22px] placeholder:leading-[40px] placeholder:text-mist/80" />
          {files.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-2">
              {files.map((f, i) => <FileChip key={i} name={f.name} size={f.size} onRemove={() => setFiles(files.filter((_, j) => j !== i))} />)}
            </div>
          )}
          <div className="mt-3.5 flex items-center border-t border-line pt-3.5">
            <button onClick={() => input.current?.click()} className="flex items-center gap-1.5 text-[13px] text-graphite hover:text-ink cursor-pointer">
              <Paperclip size={16} /> 上传文件
            </button>
            <input ref={input} type="file" multiple accept={ACCEPT} hidden onChange={(e) => { addFiles(e.target.files); e.target.value = '' }} />
            <div role="radiogroup" aria-label="生成方式" className="ml-5 flex items-center gap-1 rounded-lg border border-line bg-paper p-0.5">
              <DropdownMenu>
                <DropdownMenuTrigger data-testid="gen-mode-template" role="radio" aria-checked={genMode === 'template'}
                  onPointerDown={() => setGenMode('template')} onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') setGenMode('template') }}
                  className={opt(genMode === 'template')}>
                  <LayoutTemplate size={15} /> 模板：{tplName} <ChevronDown size={13} />
                </DropdownMenuTrigger>
                <DropdownMenuContent align="start">
                  <DropdownMenuItem onSelect={() => pickTemplate(null)}>自动选择</DropdownMenuItem>
                  {templates.map((t) => <DropdownMenuItem key={t.id} onSelect={() => pickTemplate(t.id)}>{t.name}</DropdownMenuItem>)}
                </DropdownMenuContent>
              </DropdownMenu>
              <button type="button" data-testid="gen-mode-html" role="radio" aria-checked={genMode === 'html'} onClick={() => setGenMode('html')} className={opt(genMode === 'html')}>
                <Sparkles size={15} /> HTML 自由设计
              </button>
            </div>
            <HelpButton testId="gen-mode-help" onClick={() => setGuide(true)} className="ml-2" />
            <Button className="ml-auto" onClick={start} disabled={busy || (!text.trim() && !files.length)}>
              {busy && <Spinner />} 开始
            </Button>
          </div>
        </div>
        <p className="mt-3.5 text-xs text-mist">支持 PDF、Word、PPT、Excel、Markdown 和图片。</p>
        {error && <p className="mt-2 text-[13px] text-laser">{error}</p>}
        <div className="mt-11 flex items-center justify-between">
          <h2 className="text-[13px] font-medium">从模板开始</h2>
          <Link to="/templates" className="text-[13px] font-medium hover:underline">全部模板</Link>
        </div>
        <div className="mt-4 grid grid-cols-4 gap-5">
          {templates.slice(0, 4).map((t) => (
            <button key={t.id} onClick={() => pickTemplate(t.id)} className="text-left cursor-pointer">
              <TemplateThumb t={t} width={174} className={genMode === 'template' && templateId === t.id ? 'ring-2 ring-primary' : ''} />
              <div className="mt-2 text-[13px]">{t.name}</div>
            </button>
          ))}
        </div>
      </div>
      <GenModeGuide open={guide} onOpenChange={closeGuide} />
    </div>
  )
}

import { ArrowUp, Paperclip, Square } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from '@/api/client'
import type { UploadedFile } from '@/api/types'
import { useChat } from '@/store/chat'
import { ACCEPT } from '@/pages/Home'
import { pastedFiles } from '@/lib/paste'
import { isContinueWord } from '@/lib/continueWords'
import { FileChip } from './FileChip'

export function Composer() {
  const { convId, streaming, send, stop } = useChat()
  const [text, setText] = useState('')
  const [files, setFiles] = useState<UploadedFile[]>([])
  const [err, setErr] = useState<string | null>(null)
  const input = useRef<HTMLInputElement>(null)
  const area = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    if (!files.some((f) => f.status === 'parsing')) return
    const t = setInterval(async () => {
      const next = await Promise.all(files.map((f) => (f.status === 'parsing' ? api.getFile(f.id) : f)))
      setFiles(next)
    }, 1000)
    return () => clearInterval(t)
  }, [files])

  useEffect(() => {
    const el = area.current
    if (el) { el.style.height = 'auto'; el.style.height = Math.min(160, el.scrollHeight) + 'px' }
  }, [text])

  const upload = async (list: FileList | File[] | null) => {
    if (!list || !convId) return
    setErr(null)
    const picked = [...list]
    const bad = picked.filter((f) => /\.(doc|ppt|xls)$/i.test(f.name))  // same check as the home page
    if (bad.length) setErr(`不支持老格式：${bad.map((f) => f.name).join('、')}。请另存为 .docx / .pptx / .xlsx 后再上传。`)
    for (const f of picked.filter((x) => !bad.includes(x))) {
      try { const u = await api.uploadFile(convId, f); setFiles((p) => [...p, u]) } catch (e) { setErr((e as Error).message) }
    }
  }

  const submit = () => {
    if (streaming || (!text.trim() && !files.length)) return
    // "继续" approves an editable outline card with its current content, unless files are attached or a skill switch is pending
    const { approver, nextSkill, conv } = useChat.getState()
    const skillPending = nextSkill !== undefined && (nextSkill?.id ?? null) !== (conv?.skill?.id ?? null)
    if (approver && !files.length && !skillPending && isContinueWord(text)) {
      approver()
      setText('')
      return
    }
    const body = { text: text.trim(), file_ids: files.map((f) => f.id) }
    send(body, { kind: 'text', content: { text: body.text, files: files.map((f) => ({ id: f.id, name: f.name, kind: f.kind })) } })
    setText('')
    setFiles([])
  }

  return (
    <div className="rounded-xl border border-line bg-chalk px-3 py-2 shadow-[0_2px_10px_rgba(0,0,0,0.5)]"
      onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); upload(e.dataTransfer.files) }}>
      {files.length > 0 && <div className="mb-2 flex flex-wrap gap-2">{files.map((f) => (
        <FileChip key={f.id} name={f.name} size={f.size} kind={f.kind} status={f.status} error={f.error} onRemove={() => setFiles(files.filter((x) => x.id !== f.id))} />
      ))}</div>}
      {err && <div className="mb-1 text-xs text-laser">{err}</div>}
      <div className="flex items-end gap-2">
        <textarea ref={area} rows={1} value={text} onChange={(e) => setText(e.target.value)} placeholder="告诉 agent 下一步要做什么"
          onPaste={(e) => { const fs = pastedFiles(e.clipboardData); if (fs) { e.preventDefault(); upload(fs) } }}
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit() } }}
          className="max-h-40 min-h-[34px] flex-1 resize-none bg-transparent py-1.5 text-sm outline-none placeholder:text-mist" />
        <button title="上传文件" onClick={() => input.current?.click()} className="mb-1 p-1.5 text-graphite hover:text-ink cursor-pointer"><Paperclip size={18} /></button>
        <input ref={input} type="file" multiple accept={ACCEPT} hidden onChange={(e) => { upload(e.target.files); e.target.value = '' }} />
        {streaming
          ? <button title="停止" onClick={stop} className="mb-0.5 flex h-8 w-8 items-center justify-center rounded-full bg-primary text-on-primary cursor-pointer"><Square size={12} fill="currentColor" /></button>
          : <button title="发送" onClick={submit} disabled={!text.trim() && !files.length}
              className="mb-0.5 flex h-8 w-8 items-center justify-center rounded-full bg-primary text-on-primary disabled:opacity-40 cursor-pointer"><ArrowUp size={16} /></button>}
      </div>
    </div>
  )
}

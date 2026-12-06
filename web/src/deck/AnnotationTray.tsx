import { X } from 'lucide-react'
import { useState } from 'react'
import { Button, Spinner } from '@/components/ui/button'
import { useChat } from '@/store/chat'
import { useDeck } from '@/store/deck'
import { captureSlides } from './snapshot'

export function AnnotationTray() {
  const { annotations, removeAnnotation, clearAnnotations, deck, setMode } = useDeck()
  const { send, streaming } = useChat()
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async () => {
    if (!deck || !annotations.length) return
    setBusy(true)
    try {
      const ids = [...new Set(annotations.map((a) => a.slide_id))]
      const slides = ids.map((id) => deck.slides.find((s) => s.id === id)!).filter(Boolean)
      const pngs = await captureSlides(slides, { pixelRatio: 1, annotations })
      const snapshots = slides.map((s, i) => ({ slide_id: s.id, data_url: pngs[i] }))
      const items = annotations.map(({ id: _id, ...a }) => a)
      clearAnnotations()
      setMode('edit')
      setText('')
      await send({ annotations: items, snapshots, text: text.trim() || undefined }, { kind: 'annotations', content: { items, text: text.trim() } })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="rounded-xl border border-line bg-chalk p-3">
      <div className="mb-2 text-xs text-graphite">待发送的标注</div>
      <div className="scrollbar-thin max-h-40 space-y-1.5 overflow-y-auto">
        {annotations.map((a, i) => (
          <div key={a.id} className="flex items-center gap-2 text-[13px]">
            <span className="flex h-[18px] w-[18px] shrink-0 items-center justify-center rounded-full bg-laser text-[11px] text-white">{i + 1}</span>
            <span className="min-w-0 flex-1 truncate">第 {a.slide_index} 页：{a.text}</span>
            <button onClick={() => removeAnnotation(a.id)} className="text-mist hover:text-ink cursor-pointer"><X size={13} /></button>
          </div>
        ))}
      </div>
      <div className="mt-3 flex items-center gap-2 border-t border-line pt-3">
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="补充说明，可以不填" className="min-w-0 flex-1 text-[13px] outline-none placeholder:text-mist" />
        <Button onClick={submit} disabled={busy || streaming}>{busy && <Spinner />} 发送 {annotations.length} 条标注</Button>
      </div>
    </div>
  )
}

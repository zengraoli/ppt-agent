import { Download } from 'lucide-react'
import { useState } from 'react'
import { Button, Segmented, Spinner, Switch } from '@/components/ui/button'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/overlay'
import { downloadBlob } from '@/lib/utils'
import { useDeck } from '@/store/deck'
import { captureSlides } from './snapshot'

type Kind = 'pptx' | 'pdf' | 'image'

export function ExportMenu({ disabled }: { disabled?: boolean }) {
  const { deck, saveNow } = useDeck()
  const [kind, setKind] = useState<Kind>('pptx')
  const [embed, setEmbed] = useState(true)
  const [busy, setBusy] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  if (!deck) return null
  const name = (deck.title || 'presentation').replace(/[\\/:*?"<>|]/g, '_')

  const run = async () => {
    setErr(null)
    try {
      await saveNow()
      if (kind === 'pptx') {
        setBusy('正在生成 PPTX…')
        const r = await fetch(`/api/decks/${deck.id}/export.pptx?embed_fonts=${embed ? 1 : 0}`)
        if (!r.ok) throw new Error(`导出失败（${r.status}）`)
        downloadBlob(await r.blob(), `${name}.pptx`)
      } else {
        const pngs = await captureSlides(deck.slides, { format: kind === 'pdf' ? 'jpeg' : 'png', onProgress: (i) => setBusy(`正在渲染第 ${i}/${deck.slides.length} 页…`) })
        if (kind === 'pdf') {
          const { jsPDF } = await import('jspdf')
          const pdf = new jsPDF({ orientation: 'landscape', unit: 'px', format: [1920, 1080], hotfixes: ['px_scaling'] })
          pngs.forEach((p, i) => { if (i) pdf.addPage([1920, 1080], 'landscape'); pdf.addImage(p, 'JPEG', 0, 0, 1920, 1080) })
          downloadBlob(pdf.output('blob'), `${name}.pdf`)
        } else {
          const JSZip = (await import('jszip')).default
          const zip = new JSZip()
          pngs.forEach((p, i) => zip.file(`${String(i + 1).padStart(2, '0')}.png`, p.split(',')[1], { base64: true }))
          downloadBlob(await zip.generateAsync({ type: 'blob' }), `${name}.zip`)
        }
      }
    } catch (e) {
      setErr((e as Error).message)
    } finally {
      setBusy(null)
    }
  }

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button disabled={disabled} className="ml-1"><Download size={15} /> 导出</Button>
      </PopoverTrigger>
      <PopoverContent className="w-[300px]">
        <div className="mb-3 text-[13px] font-medium">导出</div>
        <Segmented value={kind} onChange={setKind} className="flex w-full [&>button]:flex-1 [&>button]:justify-center"
          options={[{ value: 'pptx', label: 'PPTX' }, { value: 'pdf', label: 'PDF' }, { value: 'image', label: '图片' }]} />
        {kind === 'pptx' && (
          <div className="mt-4">
            <div className="flex items-center justify-between text-[13px] font-medium">嵌入字体 <Switch checked={embed} onChange={setEmbed} label="嵌入字体" /></div>
            <p className="mt-1 text-xs leading-[18px] text-graphite">对方电脑没装这些字体也能正常显示。文件会大一些（每种字体约 1–2 MB）。</p>
          </div>
        )}
        {kind !== 'pptx' && <p className="mt-4 text-xs leading-[18px] text-graphite">每页渲染成 1920×1080 的图片{kind === 'pdf' ? '再合成 PDF，PDF 里的文字不能选中' : '，打包成 zip'}。</p>}
        {err && <p className="mt-2 text-xs text-laser">{err}</p>}
        <div className="mt-4 flex items-center border-t border-line pt-3">
          <span className="text-xs text-graphite">{busy ?? `${deck.slides.length} 页，含演讲备注`}</span>
          <Button className="ml-auto" onClick={run} disabled={!!busy}>{busy && <Spinner />} 下载 {kind === 'image' ? '图片' : kind.toUpperCase()}</Button>
        </div>
      </PopoverContent>
    </Popover>
  )
}

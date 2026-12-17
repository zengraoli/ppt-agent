import { AlignCenter, AlignLeft, AlignRight, Bold, ChevronDown, ImageUp, Minus, Plus, Trash2 } from 'lucide-react'
import { useRef } from 'react'
import { api } from '@/api/client'
import type { SlideElement, TextStyle } from '@/api/types'
import { displayFont, fontFamilies, useFonts } from '@/components/FontLoader'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger, Popover, PopoverContent, PopoverTrigger } from '@/components/ui/overlay'
import { isContentImage } from '@/lib/contentImage'
import { applyStyle } from '@/lib/richtext'
import { cn } from '@/lib/utils'
import { useDeck } from '@/store/deck'

const Btn = ({ active, className, ...p }: React.ButtonHTMLAttributes<HTMLButtonElement> & { active?: boolean }) => (
  <button type="button" className={cn('flex h-8 min-w-8 items-center justify-center rounded-md px-1.5 text-ink hover:bg-paper cursor-pointer', active && 'bg-paper', className)} {...p} />
)

export function FloatingToolbar({ el, slideId }: { el: SlideElement; slideId: string }) {
  const { deck, updateElement, commit, select, current } = useDeck()
  const fonts = useFonts((s) => s.fonts)
  const file = useRef<HTMLInputElement>(null)
  const patchText = (p: Partial<TextStyle>, key?: string) => updateElement(slideId, el.id, (x) => ({ ...x, text: { ...x.text!, ...p } }), key)
  // size / colour / bold / font apply to the whole box and override local styles (task doc 5.4)
  const styleText = (s: { size?: number; color?: string; bold?: boolean; font?: string }, key?: string) =>
    updateElement(slideId, el.id, (x) => ({ ...x, text: applyStyle(x.text!, s) }), key)
  const remove = () => { commit((d) => { const s = d.slides[current]; s.elements = s.elements.filter((x) => x.id !== el.id); return d }); select(null) }
  const palette = deck ? [...new Set(Object.values(deck.theme.palette))] : []
  const stop = (e: React.PointerEvent) => e.stopPropagation()

  const replaceImage = async (f: File | undefined) => {
    if (!f) return
    const a = await api.uploadAsset(f, f.name)
    commit((d) => {
      const s = d.slides.find((x) => x.id === slideId)
      const e = s?.elements.find((x) => x.id === el.id)
      if (!s || !e?.image) return d
      // the page's own picture: change the content too, so re-laying out the page later keeps the new picture (v0.3.2 F7)
      if (isContentImage(s, e)) s.content = { ...s.content, image: { ...(s.content.image as object), asset_id: a.asset_id } }
      e.image = { ...e.image, src: a.url, asset_id: a.asset_id, source: undefined }
      return d
    })
  }

  return (
    <div onPointerDown={stop} className="flex h-11 items-center gap-0.5 whitespace-nowrap rounded-xl border border-line bg-chalk px-2 shadow-[0_6px_24px_rgba(0,0,0,0.5)]">
      {el.type === 'text' && el.text && (
        <>
          <DropdownMenu>
            <DropdownMenuTrigger className="flex h-8 w-[112px] items-center justify-between gap-1 rounded-md px-2 text-[13px] outline-none hover:bg-paper cursor-pointer">
              <span className="truncate">{displayFont(fonts, el.text.font)}</span><ChevronDown size={13} />
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start" className="max-h-80 overflow-y-auto">
              {fontFamilies(fonts).map((f) => (
                <DropdownMenuItem key={f.family} onSelect={() => styleText({ font: f.family })} style={{ fontFamily: `'${f.family}'` }}>{f.display_name}</DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
          <div className="mx-1 h-5 w-px bg-line" />
          <Btn title="缩小字号" onClick={() => styleText({ size: Math.max(8, el.text!.size - 2) }, `size:${el.id}`)}><Minus size={13} /></Btn>
          <input aria-label="字号" className="h-8 w-10 rounded border border-transparent text-center text-[13px] outline-none hover:border-line focus:border-line"
            value={el.text.size} onChange={(e) => { const v = parseInt(e.target.value); if (v >= 6 && v <= 200) styleText({ size: v }, `size:${el.id}`) }} />
          <Btn title="放大字号" onClick={() => styleText({ size: Math.min(200, el.text!.size + 2) }, `size:${el.id}`)}><Plus size={13} /></Btn>
          <div className="mx-1 h-5 w-px bg-line" />
          <Popover>
            <PopoverTrigger title="颜色" className="flex h-8 items-center gap-1 rounded-md px-1.5 hover:bg-paper cursor-pointer">
              <span className="h-4 w-4 rounded-full border border-line" style={{ background: el.text.color }} /><ChevronDown size={13} />
            </PopoverTrigger>
            <PopoverContent align="start" className="w-auto p-3" onPointerDown={stop}>
              <div className="mb-2 text-xs text-graphite">模板配色</div>
              <div className="flex gap-2">
                {palette.map((c) => <button key={c} title={c} onClick={() => styleText({ color: c })} className={cn('h-6 w-6 rounded-full border border-line cursor-pointer', c === el.text!.color && 'ring-2 ring-primary ring-offset-1')} style={{ background: c }} />)}
                {['#FFFFFF', '#000000'].map((c) => <button key={c} title={c} onClick={() => styleText({ color: c })} className="h-6 w-6 rounded-full border border-line cursor-pointer" style={{ background: c }} />)}
              </div>
              <label className="mt-3 flex items-center gap-2 text-xs text-graphite">自定义 <input type="color" value={el.text.color.slice(0, 7)} onChange={(e) => styleText({ color: e.target.value.toUpperCase() }, `color:${el.id}`)} /></label>
            </PopoverContent>
          </Popover>
          <Btn title="加粗" active={el.text.bold} onClick={() => styleText({ bold: !el.text!.bold })}><Bold size={15} /></Btn>
          <Btn title="左对齐" active={el.text.align === 'left'} onClick={() => patchText({ align: 'left' })}><AlignLeft size={15} /></Btn>
          <Btn title="居中" active={el.text.align === 'center'} onClick={() => patchText({ align: 'center' })}><AlignCenter size={15} /></Btn>
          <Btn title="右对齐" active={el.text.align === 'right'} onClick={() => patchText({ align: 'right' })}><AlignRight size={15} /></Btn>
        </>
      )}
      {el.type === 'image' && el.image && (
        <>
          <Btn title="替换图片" onClick={() => file.current?.click()} className="gap-1.5 px-2 text-[13px]"><ImageUp size={15} /> 替换</Btn>
          <input ref={file} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={(e) => { replaceImage(e.target.files?.[0]); e.target.value = '' }} />
          <div className="mx-1 h-5 w-px bg-line" />
          <Btn active={el.image.fit !== 'contain'} className="px-2 text-[13px]" onClick={() => updateElement(slideId, el.id, (x) => ({ ...x, image: { ...x.image!, fit: 'cover' } }))}>填满</Btn>
          <Btn active={el.image.fit === 'contain'} className="px-2 text-[13px]" onClick={() => updateElement(slideId, el.id, (x) => ({ ...x, image: { ...x.image!, fit: 'contain' } }))}>完整显示</Btn>
        </>
      )}
      <div className="mx-1 h-5 w-px bg-line" />
      <Btn title="删除 (Delete)" onClick={remove}><Trash2 size={15} /></Btn>
    </div>
  )
}

import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { Paragraph, Slide, SlideElement } from '@/api/types'
import { Button } from '@/components/ui/button'
import { hasRich, readBack } from '@/lib/richtext'
import { cn, uid } from '@/lib/utils'
import { useDeck } from '@/store/deck'
import { uiZoom } from '@/store/ui'
import { FloatingToolbar } from './FloatingToolbar'
import { SLIDE_H, SLIDE_W, SlideView, TextBody, textStyle } from './SlideView'

type Box = { x: number; y: number; w: number; h: number }
type DragState = { id: string; kind: 'move' | string; start: { x: number; y: number }; orig: Box; box: Box }

const HANDLES = ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w'] as const
const HANDLE_POS: Record<string, [number, number]> = { nw: [0, 0], n: [0.5, 0], ne: [1, 0], e: [1, 0.5], se: [1, 1], s: [0.5, 1], sw: [0, 1], w: [0, 0.5] }

function applyResize(kind: string, o: Box, dx: number, dy: number): Box {
  let { x, y, w, h } = o
  if (kind.includes('e')) w = Math.max(20, o.w + dx)
  if (kind.includes('s')) h = Math.max(16, o.h + dy)
  if (kind.includes('w')) { w = Math.max(20, o.w - dx); x = o.x + o.w - w }
  if (kind.includes('n')) { h = Math.max(16, o.h - dy); y = o.y + o.h - h }
  return { x: Math.round(x), y: Math.round(y), w: Math.round(w), h: Math.round(h) }
}

export function hitTest(slide: Slide, x: number, y: number): SlideElement | null {
  const els = slide.elements.filter((e) => !e.locked).reverse()
  return els.find((e) => e.type !== 'shape' && x >= e.x && x <= e.x + e.w && y >= e.y && y <= e.y + e.h)
    ?? els.find((e) => x >= e.x && x <= e.x + e.w && y >= e.y && y <= e.y + e.h) ?? null
}

const ROLE_ZH: Record<string, string> = {
  title: '标题', subtitle: '副标题', body: '正文', caption: '说明', lead: '导语', takeaway: '结论条', takeaway_box: '结论条', source: '来源',
  page_number: '页码', item_title: '小标题', item_text: '说明文字', step_title: '步骤标题', step_text: '步骤说明', label: '标签',
  header: '表头', header_band: '表头', cell: '单元格', stat_value: '数字', number: '编号', card: '卡片', band: '栏标题', arrow: '箭头',
  icon: '图标', node: '节点', axis: '时间轴', rule: '分隔线', title_box: '标题框',
}

export function elementName(el: SlideElement): string {
  if (el.type === 'image') return '图片'
  if (el.type === 'icon') return '图标'
  return ROLE_ZH[el.role ?? ''] ?? (el.type === 'shape' ? '形状' : '正文')
}

export const activeEditor: { commit: (() => void) | null } = { commit: null }

function TextEditor({ el, onDone }: { el: SlideElement; onDone: (paras: Paragraph[] | null) => void }) {
  const ref = useRef<HTMLDivElement>(null)
  const done = useRef(false)
  const finish = () => {
    if (done.current) return
    done.current = true
    activeEditor.commit = null
    const node = ref.current
    if (!node) return onDone(null)
    if (hasRich(el.text!)) return onDone(readBack(node, el.text!))
    const paras = [...node.querySelectorAll('p')].map((p) => p.innerText.replace(/\n/g, ''))
    onDone((paras.length ? paras : node.innerText.split('\n').filter(Boolean)).map((text) => ({ text })))
  }
  useEffect(() => {
    done.current = false
    activeEditor.commit = finish
    const node = ref.current
    if (!node) return
    node.focus()
    const range = document.createRange()
    range.selectNodeContents(node)
    const sel = window.getSelection()
    sel?.removeAllRanges()
    sel?.addRange(range)
    return () => { if (activeEditor.commit === finish) activeEditor.commit = null }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="slide-text absolute outline-2 outline-offset-2 outline-select" style={{ left: el.x, top: el.y, width: el.w, minHeight: el.h, ...textStyle(el), zIndex: 30 }}
      onPointerDown={(e) => e.stopPropagation()}>
      <div ref={ref} contentEditable suppressContentEditableWarning className="outline-none" onBlur={finish}
        onPaste={(e) => { e.preventDefault(); document.execCommand('insertText', false, e.clipboardData.getData('text/plain')) }}
        onKeyDown={(e) => { if (e.key === 'Escape') { e.preventDefault(); (e.target as HTMLElement).blur() } }}>
        <TextBody el={el} indexed />
      </div>
    </div>
  )
}

function AnnotateLayer({ slide, index, scale }: { slide: Slide; index: number; scale: number }) {
  const { annotations, addAnnotation } = useDeck()
  const [draft, setDraft] = useState<{ x: number; y: number; text: string } | null>(null)
  const mine = annotations.filter((a) => a.slide_id === slide.id)
  const offset = annotations.findIndex((a) => a.slide_id === slide.id)
  const add = () => {
    if (!draft?.text.trim()) return setDraft(null)
    const px = draft.x * SLIDE_W, py = draft.y * SLIDE_H
    const el = hitTest(slide, px, py)
    addAnnotation({ id: uid(), slide_id: slide.id, slide_index: index + 1, x: draft.x, y: draft.y, text: draft.text.trim(),
      element: el ? { id: el.id, role: el.role, type: el.type, text: el.text?.paragraphs.map((p) => p.text).join(' ').slice(0, 60) } : null })
    setDraft(null)
  }
  const hit = draft ? hitTest(slide, draft.x * SLIDE_W, draft.y * SLIDE_H) : null
  return (
    <div className="absolute inset-0 cursor-crosshair" style={{ zIndex: 40 }}
      onPointerDown={(e) => {
        if (e.target !== e.currentTarget) return
        const r = e.currentTarget.getBoundingClientRect()
        setDraft({ x: (e.clientX - r.left) / r.width, y: (e.clientY - r.top) / r.height, text: '' })
      }}>
      {mine.map((a, i) => (
        <Pin key={a.id} n={(offset >= 0 ? offset : 0) + i + 1} x={a.x} y={a.y} scale={scale} title={a.text} />
      ))}
      {draft && (
        <>
          <Pin n={annotations.length + 1} x={draft.x} y={draft.y} scale={scale} />
          <div className="absolute w-[300px] rounded-xl border border-line bg-chalk p-3 shadow-xl" onPointerDown={(e) => e.stopPropagation()}
            style={{ left: Math.min(draft.x * SLIDE_W + 20 / scale, SLIDE_W - 320 / scale), top: Math.min(draft.y * SLIDE_H + 10 / scale, SLIDE_H - 140 / scale), transform: `scale(${1 / scale})`, transformOrigin: 'top left' }}>
            <textarea autoFocus rows={2} value={draft.text} placeholder="这里怎么改？" onChange={(e) => setDraft({ ...draft, text: e.target.value })}
              onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); add() } if (e.key === 'Escape') setDraft(null) }}
              className="w-full resize-none text-sm outline-none" />
            <div className="flex items-center">
              <span className="text-xs text-mist">第 {index + 1} 页{hit ? `，${elementName(hit)}` : ''}</span>
              <Button size="sm" className="ml-auto" onClick={add}>添加</Button>
            </div>
          </div>
        </>
      )}
    </div>
  )
}

function Pin({ n, x, y, scale, title }: { n: number; x: number; y: number; scale: number; title?: string }) {
  const size = 22 / scale
  return (
    <div title={title} className="pointer-events-auto absolute flex items-center justify-center rounded-full bg-laser font-medium text-white shadow-[0_0_0_4px_rgba(226,56,44,0.25)]"
      style={{ left: x * SLIDE_W - size / 2, top: y * SLIDE_H - size / 2, width: size, height: size, fontSize: 12 / scale }}>{n}</div>
  )
}

export function Canvas({ zoom, locked }: { zoom: number; locked: boolean }) {
  const { deck, preview, current, selected, select, editingText, setEditingText, mode, updateElement, commit } = useDeck()
  const wrap = useRef<HTMLDivElement>(null)
  const [fit, setFit] = useState(800)
  const [drag, setDrag] = useState<DragState | null>(null)
  const shown = preview ?? deck

  useLayoutEffect(() => {
    const el = wrap.current
    if (!el) return
    const ro = new ResizeObserver(() => {
      const w = el.clientWidth - 64, h = el.clientHeight - 90
      setFit(Math.max(240, Math.min(w, (h * SLIDE_W) / SLIDE_H)))
    })
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  const slide = shown?.slides[current]
  const width = fit * zoom
  const scale = width / SLIDE_W

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement
      if (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable || locked || mode !== 'edit') return
      if ((e.key === 'Delete' || e.key === 'Backspace') && selected && slide && !slide.elements.find((x) => x.id === selected)?.locked) {
        e.preventDefault()
        commit((d) => { const s = d.slides[current]; s.elements = s.elements.filter((x) => x.id !== selected); return d })
        select(null)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [selected, slide, locked, mode, current, commit, select])

  if (!slide) return <div ref={wrap} className="flex-1" />

  const editable = !locked && mode === 'edit'
  const view: Slide = drag ? { ...slide, elements: slide.elements.map((e) => (e.id === drag.id ? { ...e, ...drag.box } : e)) } : slide
  const sel = view.elements.find((e) => e.id === selected)

  const startDrag = (e: React.PointerEvent, el: SlideElement, kind: string) => {
    if (!editable) return
    e.stopPropagation()
    activeEditor.commit?.()
    ;(e.target as HTMLElement).setPointerCapture(e.pointerId)
    select(el.id)
    const orig = { x: el.x, y: el.y, w: el.w, h: el.h }
    setDrag({ id: el.id, kind, start: { x: e.clientX, y: e.clientY }, orig, box: orig })
  }
  const onMove = (e: React.PointerEvent) => {
    if (!drag) return
    const k = scale * uiZoom()
    const dx = (e.clientX - drag.start.x) / k, dy = (e.clientY - drag.start.y) / k
    const box = drag.kind === 'move' ? { ...drag.orig, x: Math.round(drag.orig.x + dx), y: Math.round(drag.orig.y + dy) } : applyResize(drag.kind, drag.orig, dx, dy)
    setDrag({ ...drag, box })
  }
  const onUp = () => {
    if (!drag) return
    const { id, box, orig } = drag
    setDrag(null)
    if (box.x !== orig.x || box.y !== orig.y || box.w !== orig.w || box.h !== orig.h) updateElement(slide.id, id, (el) => ({ ...el, ...box }))
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {/* fixed strip above the page: element toolbar / mode hint; never overlaps the slide */}
      <div className="flex h-14 shrink-0 items-center justify-center px-4">
        {mode === 'edit' && editable && sel && !editingText && !drag
          ? <FloatingToolbar el={sel} slideId={slide.id} />
          : mode === 'annotate'
            ? <div className="rounded-full border border-line bg-chalk px-3.5 py-1.5 text-[13px] shadow-sm">
                <span className="mr-1.5 inline-block h-2 w-2 rounded-full bg-laser" />点页面上要改的地方，写一句怎么改。可以连续标多处。
              </div>
            : editable ? <span title="单击选中元素后，在这里调整字体、字号和颜色；双击文字直接修改" className="min-w-0 truncate text-xs text-mist">单击选中元素后，在这里调整字体、字号和颜色；双击文字直接修改</span> : null}
      </div>
      <div ref={wrap} className="scrollbar-thin relative flex min-h-0 flex-1 items-start justify-center overflow-auto px-8 pb-20 pt-1"
        onPointerDown={() => { activeEditor.commit?.(); select(null) }}>
        <div className="relative my-auto shadow-[0_4px_24px_rgba(0,0,0,0.5)]" onPointerMove={onMove} onPointerUp={onUp}>
          <SlideView slide={view} width={width} hideElement={editingText}>
          {mode === 'edit' && view.elements.filter((el) => !el.locked).map((el) => (
            <div key={el.id} className={cn('absolute', editable && 'cursor-move', editable && el.id !== selected && 'hover:outline hover:outline-1 hover:outline-select/60')}
              style={{ left: el.x, top: el.y, width: el.w, height: el.h, zIndex: 10 }}
              onPointerDown={(e) => startDrag(e, el, 'move')}
              onDoubleClick={(e) => { e.stopPropagation(); if (editable && el.type === 'text') { select(el.id); setEditingText(el.id) } }} />
          ))}
          {mode === 'edit' && editable && sel && !editingText && (
            <div className="pointer-events-none absolute" style={{ left: sel.x, top: sel.y, width: sel.w, height: sel.h, zIndex: 20, outline: `${1.5 / scale}px solid var(--color-select)` }}>
              {HANDLES.map((h) => {
                const [fx, fy] = HANDLE_POS[h]
                const s = 9 / scale
                return <div key={h} className="pointer-events-auto absolute rounded-[2px] border bg-white" onPointerDown={(e) => startDrag(e, sel, h)}
                  style={{ left: fx * sel.w - s / 2, top: fy * sel.h - s / 2, width: s, height: s, borderWidth: 1.2 / scale, borderColor: 'var(--color-select)', cursor: `${h}-resize` }} />
              })}
            </div>
          )}
          {editingText && (() => {
            const el = slide.elements.find((e) => e.id === editingText)
            return el ? <TextEditor el={el} onDone={(paras) => {
              setEditingText(null)
              if (!paras) return
              if (hasRich(el.text!)) {  // mixed styles: paragraphs and runs come back with their styles (task doc 5.3)
                if (JSON.stringify(paras) === JSON.stringify(el.text!.paragraphs)) return
                updateElement(slide.id, el.id, (x) => ({ ...x, text: { ...x.text!, paragraphs: paras } }))
                return
              }
              const texts = paras.map((p) => p.text)
              const before = el.text!.paragraphs.map((p) => p.text)
              if (JSON.stringify(before) === JSON.stringify(texts)) return
              const bullet = el.text!.paragraphs.some((p) => p.bullet)
              updateElement(slide.id, el.id, (x) => ({ ...x, text: { ...x.text!, paragraphs: (texts.length ? texts : ['']).map((t) => ({ text: t, bullet })) } }))
            }} /> : null
          })()}
          {mode === 'annotate' && !preview && <AnnotateLayer slide={slide} index={current} scale={scale} />}
          </SlideView>
        </div>
      </div>
    </div>
  )
}

import * as React from 'react'
import type { Paragraph, Slide, SlideElement } from '@/api/types'
import { cn } from '@/lib/utils'

export const SLIDE_W = 1280
export const SLIDE_H = 720

const JUSTIFY = { top: 'flex-start', middle: 'center', bottom: 'flex-end' } as const

/** Paragraph-level overrides (v0.3.1 task doc 4.1 / 5.1). Plain paragraphs render exactly as before. */
function paraStyle(p: Paragraph, i: number): React.CSSProperties | undefined {
  const s: React.CSSProperties = {}
  if (p.size !== undefined) s.fontSize = p.size
  if (p.line_height !== undefined) s.lineHeight = p.line_height
  if (p.color !== undefined) s.color = p.color
  if (p.bold !== undefined) s.fontWeight = p.bold ? 700 : 400
  if (p.font !== undefined) s.fontFamily = `'${p.font}'`
  if (i > 0 && p.space_before !== undefined) s.marginTop = p.space_before
  else if (i > 0 && p.bullet) s.marginTop = '0.5em'  // em = this paragraph's size
  return Object.keys(s).length ? s : undefined
}

/** indexed: the canvas editor needs data-p / data-r to map edited nodes back to the original paragraphs and runs (5.3). */
export function TextBody({ el, indexed }: { el: SlideElement; indexed?: boolean }) {
  const t = el.text!
  return (
    <>
      {t.paragraphs.map((p, i) => (
        <p key={i} className={p.bullet ? 'bullet' : undefined} style={paraStyle(p, i)} data-p={indexed ? i : undefined}>
          {p.runs?.length
            ? p.runs.map((r, j) => (
                <span key={j} data-r={indexed ? j : undefined}
                  style={{ ...(r.bold !== undefined && { fontWeight: r.bold ? 700 : 400 }), ...(r.color !== undefined && { color: r.color }) }}>{r.text}</span>
              ))
            : p.text || '\u200b'}
        </p>
      ))}
    </>
  )
}

export function textStyle(el: SlideElement): React.CSSProperties {
  const t = el.text!
  return {
    fontFamily: `'${t.font}'`, fontSize: t.size, lineHeight: t.line_height, color: t.color,
    fontWeight: t.bold ? 700 : 400, fontStyle: t.italic ? 'italic' : 'normal', textAlign: t.align,
    justifyContent: JUSTIFY[t.valign] ?? 'flex-start',
  }
}

export function iconSrc(name: string, color: string) {
  return `/icons/${encodeURIComponent(name)}.png?color=${color.replace('#', '').toUpperCase()}`
}

/** Straight line; arrow: 'end' draws a filled triangle whose tip is the end point (PPTX: tailEnd type="triangle", size med). */
function LineView({ el }: { el: SlideElement }) {
  const s = el.shape!
  const sw = s.stroke_width ?? 1
  const color = s.stroke ?? '#000'
  const len = Math.hypot(el.w, el.h) || 1
  const ux = el.w / len, uy = el.h / len
  const head = s.arrow === 'end' ? Math.max(6, sw * 3) : 0
  const bx = el.w - ux * head, by = el.h - uy * head
  const left = Math.min(0, el.w), top = Math.min(0, el.h)
  return (
    <svg data-el={el.id} data-locked={el.locked || undefined} style={{ position: 'absolute', left: el.x + left - head, top: el.y + top - head, overflow: 'visible' }}
      width={Math.abs(el.w) + 2 * head || 1} height={Math.abs(el.h) + 2 * head || 1}>
      <g transform={`translate(${head - left} ${head - top})`}>
        <line x1={0} y1={0} x2={head ? bx : el.w} y2={head ? by : el.h} stroke={color} strokeWidth={sw} />
        {head > 0 && <polygon fill={color} points={`${el.w},${el.h} ${bx - uy * head / 2},${by + ux * head / 2} ${bx + uy * head / 2},${by - ux * head / 2}`} />}
      </g>
    </svg>
  )
}

export function ElementView({ el, hidden }: { el: SlideElement; hidden?: boolean }) {
  const box: React.CSSProperties = { position: 'absolute', left: el.x, top: el.y, width: el.w, height: el.h, visibility: hidden ? 'hidden' : undefined }
  const locked = el.locked || undefined
  if (el.type === 'text' && el.text) {
    return <div className="slide-text" data-el={el.id} data-locked={locked} style={{ ...box, ...textStyle(el) }}><div><TextBody el={el} /></div></div>
  }
  if (el.type === 'icon' && el.icon) {
    return <img data-el={el.id} data-locked={locked} src={iconSrc(el.icon.name, el.icon.color)} alt="" draggable={false} crossOrigin="anonymous"
      style={{ ...box, display: 'block' }} />
  }
  if (el.type === 'image' && el.image) {
    return (
      <div data-el={el.id} data-locked={locked} style={{ ...box, borderRadius: el.image.radius ?? 0, overflow: 'hidden' }}>
        <img src={el.image.src} alt="" draggable={false} crossOrigin="anonymous"
          style={{ width: '100%', height: '100%', objectFit: el.image.fit ?? 'cover', display: 'block' }} />
      </div>
    )
  }
  if (el.type === 'shape' && el.shape) {
    const s = el.shape
    if (s.kind === 'line') return <LineView el={el} />
    return (
      <div data-el={el.id} data-locked={locked} style={{
        ...box, background: s.fill ?? 'transparent', opacity: s.opacity ?? 1,
        border: s.stroke ? `${s.stroke_width ?? 1}px solid ${s.stroke}` : undefined, boxSizing: 'border-box',
        borderRadius: s.kind === 'ellipse' ? '50%' : s.radius ?? 0,
      }} />
    )
  }
  return null
}

/** Renders one slide at 1280x720 and scales it to `width` CSS pixels. */
export const SlideView = React.forwardRef<HTMLDivElement, {
  slide: Slide; width: number; className?: string; hideElement?: string | null; children?: React.ReactNode
}>(({ slide, width, className, hideElement, children }, ref) => {
  const scale = width / SLIDE_W
  const bg = slide.background ?? {}
  return (
    <div className={cn('relative overflow-hidden', className)} style={{ width, height: SLIDE_H * scale }}>
      <div ref={ref} className="slide-canvas absolute left-0 top-0 origin-top-left overflow-hidden" style={{
        width: SLIDE_W, height: SLIDE_H, transform: `scale(${scale})`,
        backgroundColor: bg.color ?? '#ffffff', backgroundImage: bg.image ? `url("${bg.image}")` : undefined, backgroundSize: '100% 100%',
      }}>
        {slide.elements.map((el) => <ElementView key={el.id} el={el} hidden={hideElement === el.id} />)}
        {children}
      </div>
    </div>
  )
})
SlideView.displayName = 'SlideView'

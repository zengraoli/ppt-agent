import { toJpeg, toPng } from 'html-to-image'
import { flushSync } from 'react-dom'
import { createRoot } from 'react-dom/client'
import type { Annotation, Slide } from '@/api/types'
import { useFonts } from '@/components/FontLoader'
import { SLIDE_H, SLIDE_W, SlideView } from './SlideView'

const fontCache = new Map<string, string>()

async function dataUrl(url: string) {
  if (fontCache.has(url)) return fontCache.get(url)!
  const blob = await (await fetch(url)).blob()
  const s = await new Promise<string>((res) => { const r = new FileReader(); r.onload = () => res(r.result as string); r.readAsDataURL(blob) })
  fontCache.set(url, s)
  return s
}

/** @font-face CSS (fonts inlined) for just the families/weights used by these slides. */
async function fontCss(slides: Slide[]) {
  const used = new Set<string>()
  for (const s of slides) for (const e of s.elements) if (e.text) used.add(`${e.text.font}|${e.text.bold ? 700 : 400}`)
  const fonts = useFonts.getState().fonts
  const rules = []
  for (const key of used) {
    const [family, w] = key.split('|')
    const cands = fonts.filter((f) => f.family === family)
    const f = cands.find((c) => String(c.weight) === w) ?? cands[0]
    if (f) rules.push(`@font-face{font-family:'${f.family}';src:url(${await dataUrl(f.woff2_url)}) format('woff2');font-weight:${f.weight};font-style:normal}`)
  }
  return rules.join('\n')
}

function Pins({ items, offset }: { items: Annotation[]; offset: number }) {
  return (
    <>
      {items.map((a, i) => (
        <div key={a.id} style={{ position: 'absolute', left: a.x * SLIDE_W - 16, top: a.y * SLIDE_H - 16, width: 32, height: 32, borderRadius: 16,
          background: '#e2382c', color: '#fff', fontSize: 18, fontWeight: 600, display: 'flex', alignItems: 'center', justifyContent: 'center',
          boxShadow: '0 0 0 6px rgba(226,56,44,0.3)', fontFamily: 'Arial, sans-serif' }}>{offset + i + 1}</div>
      ))}
    </>
  )
}

async function waitImages(node: HTMLElement) {
  const imgs = [...node.querySelectorAll('img')]
  const bgs = [...node.querySelectorAll<HTMLElement>('.slide-canvas')].map((el) => el.style.backgroundImage.match(/url\("?(.*?)"?\)/)?.[1]).filter(Boolean) as string[]
  await Promise.all([
    ...imgs.map((im) => (im.complete ? Promise.resolve() : new Promise((r) => { im.onload = im.onerror = r }))),
    ...bgs.map((src) => new Promise((r) => { const im = new Image(); im.onload = im.onerror = r; im.src = src })),
  ])
}

/** Render slides offscreen at 1280x720 and capture PNG data URLs (pixelRatio 1.5 -> 1920x1080). */
export async function captureSlides(slides: Slide[], opts: { pixelRatio?: number; annotations?: Annotation[]; onProgress?: (i: number) => void; format?: 'png' | 'jpeg' } = {}) {
  const host = document.createElement('div')
  host.style.cssText = `position:fixed;left:-20000px;top:0;width:${SLIDE_W}px;pointer-events:none`
  document.body.appendChild(host)
  const root = createRoot(host)
  const fontEmbedCSS = await fontCss(slides)
  const out: string[] = []
  try {
    for (let i = 0; i < slides.length; i++) {
      const s = slides[i]
      const mine = (opts.annotations ?? []).filter((a) => a.slide_id === s.id)
      const offset = (opts.annotations ?? []).findIndex((a) => a.slide_id === s.id)
      flushSync(() => root.render(<SlideView slide={s} width={SLIDE_W}>{mine.length > 0 && <Pins items={mine} offset={Math.max(0, offset)} />}</SlideView>))
      await document.fonts.ready
      await waitImages(host)
      const node = host.querySelector<HTMLElement>('.slide-canvas')!
      const o = { pixelRatio: opts.pixelRatio ?? 1.5, width: SLIDE_W, height: SLIDE_H, fontEmbedCSS, cacheBust: false }
      out.push(opts.format === 'jpeg' ? await toJpeg(node, { ...o, quality: 0.9, backgroundColor: '#ffffff' }) : await toPng(node, o))
      opts.onProgress?.(i + 1)
    }
  } finally {
    root.unmount()
    host.remove()
  }
  return out
}

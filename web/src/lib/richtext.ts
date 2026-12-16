/**
 * Mixed-style text boxes (v0.3.1 task doc 4.1, 5.3, 5.4). Same rules as backend/app/layout/richtext.py; keep them in sync.
 * A paragraph may override size / color / bold / font / line_height, set space_before, and carry runs (local bold / colour).
 */
import type { Paragraph, Run, TextStyle } from '@/api/types'

const PARA_STYLE = ['size', 'color', 'bold', 'font', 'line_height', 'space_before'] as const
const MIN_SIZE = 8

/** True when any paragraph carries mixed-style fields (bullet alone does not count). */
export function hasRich(t: TextStyle): boolean {
  return t.paragraphs.some((p) => !!p.runs?.length || PARA_STYLE.some((k) => p[k] !== undefined))
}

const runStyle = (r: Run) => JSON.stringify([r.bold ?? null, r.color ?? null])

/** Merge adjacent runs with the same style, drop empty ones; no runs left when a single unstyled run remains. */
export function cleanRuns(p: Paragraph): Paragraph {
  if (!p.runs) return p
  const out: Run[] = []
  for (const r of p.runs) {
    if (!r.text) continue
    const last = out[out.length - 1]
    if (last && runStyle(last) === runStyle(r)) last.text += r.text
    else out.push({ text: r.text, ...(r.bold !== undefined && { bold: r.bold }), ...(r.color !== undefined && { color: r.color }) })
  }
  const { runs: _drop, ...rest } = p
  const text = out.length ? out.map((r) => r.text).join('') : p.text
  if (out.length <= 1 && !(out[0] && (out[0].bold !== undefined || out[0].color !== undefined))) return { ...rest, text }
  return { ...rest, text, runs: out }
}

/** Whole-box style change from the toolbar (task doc 5.4). Returns a new TextStyle. */
export function applyStyle(t: TextStyle, s: { size?: number; color?: string; bold?: boolean; font?: string }): TextStyle {
  let paragraphs = t.paragraphs.map((p) => ({ ...p, runs: p.runs?.map((r) => ({ ...r })) }))
  const next: TextStyle = { ...t }
  if (s.size !== undefined) {
    const delta = s.size - t.size
    next.size = s.size
    paragraphs = paragraphs.map((p) => (p.size !== undefined ? { ...p, size: Math.max(MIN_SIZE, p.size + delta) } : p))
  }
  if (s.color !== undefined) {
    next.color = s.color
    paragraphs = paragraphs.map(({ color: _c, ...p }) => ({ ...p, runs: p.runs?.map(({ color: _rc, ...r }) => r) }))
  }
  if (s.bold !== undefined) {
    next.bold = s.bold
    paragraphs = paragraphs.map(({ bold: _b, ...p }) => ({ ...p, runs: p.runs?.map(({ bold: _rb, ...r }) => r) }))
  }
  if (s.font !== undefined) {
    next.font = s.font
    paragraphs = paragraphs.map(({ font: _f, ...p }) => p)
  }
  next.paragraphs = paragraphs.map((p) => (p.runs ? cleanRuns(p) : (({ runs: _r, ...q }) => q)(p)))
  return next
}

/** Paragraph-level fields of a source paragraph (everything except text and runs). */
function paraFields(p: Paragraph | undefined): Omit<Paragraph, 'text' | 'runs'> {
  if (!p) return {}
  const { text: _t, runs: _r, ...rest } = p
  return rest
}

/**
 * Read paragraphs back from the contentEditable node of the canvas editor (task doc 5.3). <p data-p=i> and
 * <span data-r=j> point at the original paragraph / run; paragraphs the browser created (or cloned, with a repeated index)
 * take the previous paragraph's style. Text outside any <span data-r> is an unstyled run.
 */
export function readBack(node: HTMLElement, orig: TextStyle): Paragraph[] {
  const out: Paragraph[] = []
  const seen = new Set<number>()
  let prev: Paragraph | undefined
  for (const pe of node.querySelectorAll('p')) {
    const i = Number(pe.dataset.p)
    const src = Number.isInteger(i) && !seen.has(i) && orig.paragraphs[i] ? orig.paragraphs[i] : prev
    if (Number.isInteger(i)) seen.add(i)
    const runs: Run[] = []
    const walk = (n: Node, style: Omit<Run, 'text'>) => {
      if (n.nodeType === Node.TEXT_NODE) {
        const text = (n.textContent ?? '').replace(/[\u200b\n]/g, '')
        if (text) runs.push({ text, ...style })
        return
      }
      if (!(n instanceof HTMLElement)) return
      let s = style
      const r = Number(n.dataset.r)
      if (n.tagName === 'SPAN' && Number.isInteger(r)) {
        const or = src?.runs?.[r]
        s = { ...(or?.bold !== undefined && { bold: or.bold }), ...(or?.color !== undefined && { color: or.color }) }
      }
      n.childNodes.forEach((c) => walk(c, s))
    }
    pe.childNodes.forEach((c) => walk(c, {}))
    const p = cleanRuns({ ...paraFields(src), text: runs.map((r) => r.text).join(''), runs })
    out.push(p)
    prev = src
  }
  if (!out.length) out.push({ ...paraFields(orig.paragraphs[0]), text: '' })
  const { space_before: _sb, ...first } = out[0]
  out[0] = first
  return out
}

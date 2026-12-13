import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'
import type { Deck } from '@/api/types'

export function cn(...inputs: ClassValue[]) { return twMerge(clsx(inputs)) }

export function formatSize(n: number) {
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${Math.round(n / 1024)} KB`
  return `${(n / 1024 / 1024).toFixed(1)} MB`
}

function parseDate(iso: string) {
  return new Date(/Z$|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + 'Z')
}

export function relativeDay(iso: string) {
  const d = parseDate(iso)
  const now = new Date()
  const day = (x: Date) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime()
  const diff = Math.round((day(now) - day(d)) / 86400000)
  if (diff === 0) return '今天'
  if (diff === 1) return '昨天'
  if (diff < 7) return ['周日', '周一', '周二', '周三', '周四', '周五', '周六'][d.getDay()]
  return `${d.getMonth() + 1} 月 ${d.getDate()} 日`
}

export function timeOfDay(iso: string) {
  const d = parseDate(iso)
  return `${relativeDay(iso)} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

export function uid() { return Math.random().toString(36).slice(2, 10) }

export function downloadBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 2000)
}

/** Page numbers (role = page_number) follow the slide order after add / delete / duplicate / move (same as backend deck_ops.renumber). */
export function renumber(d: Deck): Deck {
  d.slides.forEach((s, i) => {
    for (const e of s.elements) {
      if (e.role === 'page_number' && e.text) e.text = { ...e.text, paragraphs: [{ ...(e.text.paragraphs[0] ?? {}), text: String(i + 1).padStart(2, '0') }] }
    }
  })
  return d
}

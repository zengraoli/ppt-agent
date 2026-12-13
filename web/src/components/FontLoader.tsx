import { useEffect } from 'react'
import { create } from 'zustand'
import { api } from '@/api/client'
import type { FontInfo } from '@/api/types'

export const useFonts = create<{ fonts: FontInfo[] }>(() => ({ fonts: [] }))

/** Registers every font of the library with @font-face (same files the backend measures and embeds). */
export function FontLoader() {
  useEffect(() => {
    api.listFonts().then((fonts) => {
      const css = fonts.map((f) =>
        `@font-face{font-family:'${f.family}';src:url('${f.woff2_url}') format('woff2');font-weight:${f.weight};font-style:normal;font-display:swap}`).join('\n')
      const style = document.createElement('style')
      style.dataset.fonts = 'library'
      style.textContent = css
      document.head.appendChild(style)
      useFonts.setState({ fonts })
    }).catch(() => undefined)
  }, [])
  return null
}

/** Unique families with their display names (for pickers). */
export function fontFamilies(fonts: FontInfo[]) {
  const seen = new Map<string, string>()
  for (const f of fonts) if (!seen.has(f.family)) seen.set(f.family, f.display_name)
  return [...seen.entries()].map(([family, display_name]) => ({ family, display_name }))
}

export function displayFont(fonts: FontInfo[], family: string) {
  return fonts.find((f) => f.family === family)?.display_name ?? family
}

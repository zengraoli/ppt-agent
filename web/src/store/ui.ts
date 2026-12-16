import { create } from 'zustand'
import { persist } from 'zustand/middleware'

export const UI_SCALES = [
  { value: 1, label: '标准' },
  { value: 1.12, label: '大' },
  { value: 1.25, label: '特大' },
] as const

interface UiState {
  scale: number
  setScale: (v: number) => void
  guideSeen: number  // GUIDE_VERSION of the generation-mode guide last closed (components/GenModeGuide.tsx)
  setGuideSeen: (v: number) => void
}

/** Whole-UI zoom (v0.2 item 12), applied as CSS zoom on the AppShell root and on pop-up content (ui/overlay.tsx); the presentation page and exports are not zoomed. */
export const useUi = create<UiState>()(persist((set) => ({
  scale: 1,
  setScale: (scale) => set({ scale: UI_SCALES.some((s) => s.value === scale) ? scale : 1 }),
  guideSeen: 0,
  setGuideSeen: (guideSeen) => set({ guideSeen }),
}), { name: 'ppt-agent.ui', partialize: (s) => ({ scale: s.scale, guideSeen: s.guideSeen }) }))

/** Pointer deltas (clientX/Y) are screen pixels; divide by this to get layout pixels inside the zoomed UI. */
export const uiZoom = () => useUi.getState().scale

import { create } from 'zustand'
import { persist } from 'zustand/middleware'

export const SIDEBAR_MIN = 200
export const SIDEBAR_MAX = 480
export const SIDEBAR_DEFAULT = 240

interface SidebarState {
  collapsed: boolean
  width: number
  setCollapsed: (v: boolean) => void
  setWidth: (w: number) => void
}

/** Sidebar layout, remembered in localStorage (task doc v0.2 section 3.2). Never collapses on its own. */
export const useSidebar = create<SidebarState>()(persist((set) => ({
  collapsed: false,
  width: SIDEBAR_DEFAULT,
  setCollapsed: (collapsed) => set({ collapsed }),
  setWidth: (w) => set({ width: Math.round(Math.max(SIDEBAR_MIN, Math.min(SIDEBAR_MAX, w))) }),
}), { name: 'ppt-agent.sidebar', partialize: (s) => ({ collapsed: s.collapsed, width: s.width }) }))

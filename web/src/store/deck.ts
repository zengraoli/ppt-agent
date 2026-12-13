import { create } from 'zustand'
import { api } from '@/api/client'
import type { Annotation, Deck, Slide, SlideElement } from '@/api/types'

const HISTORY = 50
const SAVE_DELAY = 2000
let saveTimer: ReturnType<typeof setTimeout> | null = null

interface DeckState {
  deckId: string | null
  deck: Deck | null
  versionSeq: number
  readonly: boolean
  current: number
  selected: string | null
  editingText: string | null
  mode: 'edit' | 'annotate'
  past: Deck[]
  future: Deck[]
  saving: boolean
  dirty: boolean
  saveError: string | null
  savedAt: number | null
  annotations: Annotation[]
  preview: Deck | null
  reset: () => void
  load: (id: string, keep?: boolean) => Promise<void>
  pushSlide: (deckId: string, index: number, slide: Slide, meta?: Partial<Deck>) => void
  setReadonly: (v: boolean) => void
  setCurrent: (i: number) => void
  select: (id: string | null) => void
  setEditingText: (id: string | null) => void
  setMode: (m: 'edit' | 'annotate') => void
  commit: (fn: (d: Deck) => Deck, opts?: { coalesce?: string }) => void
  updateElement: (slideId: string, elId: string, patch: (e: SlideElement) => SlideElement, coalesce?: string) => void
  undo: () => void
  redo: () => void
  saveNow: () => Promise<void>
  addAnnotation: (a: Annotation) => void
  removeAnnotation: (id: string) => void
  clearAnnotations: () => void
  setPreview: (d: Deck | null) => void
}

let lastCoalesce: { key: string; t: number } | null = null

export const useDeck = create<DeckState>((set, get) => ({
  deckId: null, deck: null, versionSeq: 0, readonly: false, current: 0, selected: null, editingText: null, mode: 'edit',
  past: [], future: [], saving: false, dirty: false, saveError: null, savedAt: null, annotations: [], preview: null,

  reset: () => {
    if (saveTimer) clearTimeout(saveTimer)
    set({ deckId: null, deck: null, versionSeq: 0, current: 0, selected: null, editingText: null, mode: 'edit', past: [], future: [],
      dirty: false, annotations: [], preview: null })
  },

  load: async (id, keep) => {
    if (get().dirty) await get().saveNow()
    const d = await api.getDeck(id)
    const { version_id: _v, version_seq, ...deck } = d
    set((s) => ({
      deckId: id, deck: deck as Deck, versionSeq: version_seq,
      current: keep ? Math.min(s.current, Math.max(0, deck.slides.length - 1)) : 0,
      selected: keep ? s.selected : null, past: keep ? s.past : [], future: keep ? s.future : [], dirty: false,
    }))
  },

  pushSlide: (deckId, index, slide, meta) => set((s) => {
    const base: Deck = s.deck && s.deckId === deckId ? s.deck
      : { id: deckId, title: meta?.title ?? '', template_id: meta?.template_id ?? null, theme: meta?.theme as Deck['theme'], slides: [] }
    const slides = [...base.slides]
    slides[index] = slide
    return { deckId, deck: { ...base, ...(meta ?? {}), slides: slides.filter(Boolean) }, current: s.deckId === deckId ? s.current : 0 }
  }),

  setReadonly: (v) => set({ readonly: v, ...(v ? { selected: null, editingText: null } : {}) }),
  setCurrent: (i) => set({ current: i, selected: null, editingText: null }),
  select: (id) => set({ selected: id, editingText: get().editingText === id ? id : null }),
  setEditingText: (id) => set({ editingText: id }),
  setMode: (m) => set({ mode: m, selected: null, editingText: null }),

  commit: (fn, opts) => {
    const { deck, readonly } = get()
    if (!deck || readonly) return
    const now = Date.now()
    const coalesce = opts?.coalesce && lastCoalesce && lastCoalesce.key === opts.coalesce && now - lastCoalesce.t < 1000
    lastCoalesce = opts?.coalesce ? { key: opts.coalesce, t: now } : null
    const next = fn(structuredClone(deck))
    set((s) => ({ deck: next, past: coalesce ? s.past : [...s.past, deck].slice(-HISTORY), future: [], dirty: true }))
    if (saveTimer) clearTimeout(saveTimer)
    saveTimer = setTimeout(() => { get().saveNow() }, SAVE_DELAY)
  },

  updateElement: (slideId, elId, patch, coalesce) => get().commit((d) => {
    const s = d.slides.find((x) => x.id === slideId)
    if (s) s.elements = s.elements.map((e) => (e.id === elId ? patch(e) : e))
    return d
  }, { coalesce }),

  undo: () => {
    const { past, deck } = get()
    if (!past.length || !deck || get().readonly) return
    set((s) => ({ deck: past[past.length - 1], past: past.slice(0, -1), future: [deck, ...s.future], dirty: true, selected: null }))
    if (saveTimer) clearTimeout(saveTimer)
    saveTimer = setTimeout(() => { get().saveNow() }, SAVE_DELAY)
  },

  redo: () => {
    const { future, deck } = get()
    if (!future.length || !deck || get().readonly) return
    set((s) => ({ deck: future[0], future: future.slice(1), past: [...s.past, deck], dirty: true, selected: null }))
    if (saveTimer) clearTimeout(saveTimer)
    saveTimer = setTimeout(() => { get().saveNow() }, SAVE_DELAY)
  },

  saveNow: async () => {
    if (saveTimer) { clearTimeout(saveTimer); saveTimer = null }
    const { deck, deckId, dirty } = get()
    if (!deck || !deckId || !dirty) return
    set({ saving: true })
    try {
      const r = await api.saveDeck(deckId, deck)
      if (get().deck === deck) set({ dirty: false })
      set({ versionSeq: r.version_seq, saveError: null, savedAt: Date.now() })
    } catch (e) {
      set({ saveError: (e as Error).message || '保存失败' })  // shown in the toolbar with a retry button
    } finally {
      set({ saving: false })
    }
  },

  addAnnotation: (a) => set((s) => ({ annotations: [...s.annotations, a] })),
  removeAnnotation: (id) => set((s) => ({ annotations: s.annotations.filter((a) => a.id !== id) })),
  clearAnnotations: () => set({ annotations: [] }),
  setPreview: (d) => set({ preview: d }),
}))

window.addEventListener('beforeunload', (e) => {
  const st = useDeck.getState()
  if (!st.dirty && !st.saving) return
  st.saveNow()
  e.preventDefault()  // the browser asks before leaving while edits are not saved yet
})

if (import.meta.env.DEV) (window as unknown as { __deck: typeof useDeck }).__deck = useDeck

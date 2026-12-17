import { create } from 'zustand'
import { api, postSSE } from '@/api/client'
import type { Conversation, ConversationSummary, UIMessage } from '@/api/types'
import { useDeck } from './deck'

export type LiveSegment = { type: 'text'; text: string } | { type: 'step'; name: string; label: string; ok?: boolean }

interface ListState {
  items: ConversationSummary[]
  load: () => Promise<void>
}

export const useConversations = create<ListState>((set) => ({
  items: [],
  load: async () => set({ items: await api.listConversations() }),
}))

export interface SendBody {
  text?: string; file_ids?: string[]; answers?: { id: string; question: string; answer: string }[]
  outline_approval?: unknown; annotations?: unknown[]; snapshots?: { slide_id: string; data_url: string }[]; retry?: boolean
  gen_mode?: 'template' | 'html'; template_id?: string | null
  skill_id?: string; style_hint?: string  // v0.3.2: "" removes the skill
}

interface ChatState {
  convId: string | null
  conv: Conversation | null
  messages: UIMessage[]
  streaming: boolean
  live: LiveSegment[]
  pending: UIMessage | null
  error: string | null
  controller: AbortController | null
  /** skill picked above the input before there is a deck, sent with the next message (v0.3.2): undefined = unchanged, null = none */
  nextSkill: { id: string; name: string } | null | undefined
  setNextSkill: (s: { id: string; name: string } | null | undefined) => void
  /** approves the editable outline card with what it shows now (v0.3.2 15.2 item 4); null = no editable card */
  approver: (() => void) | null
  setApprover: (fn: (() => void) | null) => void
  withdraw: () => Promise<void>
  open: (id: string) => Promise<void>
  refresh: () => Promise<void>
  send: (body: SendBody, optimistic?: Partial<UIMessage>) => Promise<void>
  stop: () => Promise<void>
}

export const useChat = create<ChatState>((set, get) => ({
  convId: null, conv: null, messages: [], streaming: false, live: [], pending: null, error: null, controller: null, nextSkill: undefined,
  setNextSkill: (s) => set({ nextSkill: s }),
  approver: null,
  setApprover: (fn) => set({ approver: fn }),
  withdraw: async () => {
    const id = get().convId
    if (!id || get().streaming) return
    try {
      const conv = await api.withdrawApproval(id)
      if (get().convId === id) set({ conv, messages: conv.messages, error: null })
    } catch (e) {
      set({ error: (e as Error).message })
    }
  },

  open: async (id) => {
    if (get().convId !== id) {
      get().controller?.abort()
      set({ convId: id, conv: null, messages: [], live: [], pending: null, error: null, streaming: false, nextSkill: undefined })
      useDeck.getState().reset()
    }
    const conv = await api.getConversation(id)
    if (get().convId !== id) return
    set({ conv, messages: conv.messages })
    if (conv.deck_id) await useDeck.getState().load(conv.deck_id)
    if (conv.running && !get().streaming) {
      // a run started earlier (e.g. before a page reload) is still going on the server: wait for it
      set({ streaming: true })
      useDeck.getState().setReadonly(true)
      while (get().convId === id) {
        await new Promise((r) => setTimeout(r, 2000))
        const c = await api.getConversation(id).catch(() => null)
        if (!c || get().convId !== id) break
        set({ conv: c, messages: c.messages })
        if (!c.running) {
          if (c.deck_id) await useDeck.getState().load(c.deck_id, true)
          break
        }
      }
      if (get().convId === id) { set({ streaming: false }); useDeck.getState().setReadonly(false) }
    }
  },

  refresh: async () => {
    const id = get().convId
    if (!id) return
    const conv = await api.getConversation(id)
    if (get().convId === id) set({ conv, messages: conv.messages })
    useConversations.getState().load()
  },

  send: async (body, optimistic) => {
    const id = get().convId
    if (!id || get().streaming) return
    const next = get().nextSkill
    if (next !== undefined && body.skill_id === undefined && !body.outline_approval) {
      body = { ...body, skill_id: next ? next.id : '' }
      set({ nextSkill: undefined })
    }
    const controller = new AbortController()
    const pending: UIMessage | null = optimistic
      ? { id: 'pending', seq: 1e9, role: 'user', kind: 'text', content: {}, ...optimistic } as UIMessage
      : null
    set({ streaming: true, live: [], pending, error: null, controller })
    useDeck.getState().setReadonly(true)
    const pushText = (t: string) => set((s) => {
      const live = [...s.live]
      const last = live[live.length - 1]
      if (last && last.type === 'text') live[live.length - 1] = { type: 'text', text: last.text + t }
      else live.push({ type: 'text', text: t })
      return { live }
    })
    try {
      await postSSE(`/api/conversations/${id}/messages`, body, (event, data) => {
        if (get().convId !== id) return
        switch (event) {
          case 'message_delta': pushText(data.text); break
          case 'tool_start': set((s) => ({ live: [...s.live, { type: 'step', name: data.name, label: data.label }] })); break
          case 'tool_end': set((s) => {
            const live = [...s.live]
            for (let i = live.length - 1; i >= 0; i--) {
              const seg = live[i]
              if (seg.type === 'step' && seg.name === data.name && seg.ok === undefined) { live[i] = { ...seg, ok: data.ok }; break }
            }
            return { live }
          }); break
          case 'tool_progress': set((s) => {
            // the step's text follows the progress of a long tool (“正在设计 3 / 12 页”), 11.4
            const live = [...s.live]
            for (let i = live.length - 1; i >= 0; i--) {
              const seg = live[i]
              if (seg.type === 'step' && seg.name === data.name && seg.ok === undefined) { live[i] = { ...seg, label: data.label }; break }
            }
            return { live }
          }); break
          case 'slide_ready': useDeck.getState().pushSlide(data.deck_id, data.index, data.slide, data.deck); break
          case 'deck_updated': useDeck.getState().load(data.deck_id, true); break
          case 'error': set({ error: data.message }); break
        }
      }, controller.signal)
    } catch (e) {
      if ((e as Error).name !== 'AbortError') set({ error: (e as Error).message })
    } finally {
      if (get().convId === id) {
        set({ streaming: false, controller: null })
        await get().refresh()
        // the run may still be closing on the server right after a stop; wait so the stop actions show up (15.2 item 3)
        for (let i = 0; i < 10 && get().convId === id && get().conv?.running && !get().streaming; i++) {
          await new Promise((r) => setTimeout(r, 300))
          await get().refresh()
        }
        set({ live: [], pending: null })
        const conv = get().conv
        if (conv?.deck_id) await useDeck.getState().load(conv.deck_id, true)
        useDeck.getState().setReadonly(false)
      }
    }
  },

  stop: async () => {
    const id = get().convId
    if (!id) return
    await api.cancel(id).catch(() => undefined)
  },
}))

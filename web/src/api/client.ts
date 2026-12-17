import type { Conversation, ConversationSummary, Deck, DeckVersion, FontInfo, LayoutName, ParsedSkill, ShowcaseEntry, SkillDetail, SkillFields, SkillInput, SkillList, Slide, TemplateCheck, TemplateInfo, UploadedFile } from './types'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) { super(message); this.status = status }
}

async function req<T>(method: string, url: string, body?: unknown): Promise<T> {
  const init: RequestInit = { method, headers: {} }
  if (body instanceof FormData) init.body = body
  else if (body !== undefined) { init.body = JSON.stringify(body); (init.headers as Record<string, string>)['Content-Type'] = 'application/json' }
  const r = await fetch(url, init)
  if (!r.ok) {
    let msg = `请求失败（${r.status}）`
    try { const j = await r.json(); msg = typeof j.detail === 'string' ? j.detail : msg } catch { /* ignore */ }
    throw new ApiError(r.status, msg)
  }
  return r.json() as Promise<T>
}

export const api = {
  listConversations: () => req<ConversationSummary[]>('GET', '/api/conversations'),
  createConversation: (title?: string) => req<Conversation>('POST', '/api/conversations', { title }),
  getConversation: (id: string) => req<Conversation>('GET', `/api/conversations/${id}`),
  renameConversation: (id: string, title: string) => req<Conversation>('PATCH', `/api/conversations/${id}`, { title }),
  deleteConversation: (id: string) => req<{ ok: boolean }>('DELETE', `/api/conversations/${id}`),
  withdrawApproval: (id: string) => req<Conversation>('POST', `/api/conversations/${id}/withdraw-approval`),
  cancel: (id: string) => req<{ cancelled: boolean }>('POST', `/api/conversations/${id}/cancel`),
  uploadFile: (convId: string, file: File) => { const f = new FormData(); f.append('file', file); return req<UploadedFile>('POST', `/api/conversations/${convId}/files`, f) },
  getFile: (id: string) => req<UploadedFile>('GET', `/api/files/${id}`),
  listFiles: (convId: string) => req<UploadedFile[]>('GET', `/api/conversations/${convId}/files`),
  getDeck: (id: string) => req<Deck & { version_id: string; version_seq: number }>('GET', `/api/decks/${id}`),
  saveDeck: (id: string, deck: Deck) => req<{ version_id: string; version_seq: number }>('PUT', `/api/decks/${id}`, deck),
  listVersions: (id: string) => req<DeckVersion[]>('GET', `/api/decks/${id}/versions`),
  getVersion: (id: string, vid: string) => req<Deck>('GET', `/api/decks/${id}/versions/${vid}`),
  restoreVersion: (id: string, vid: string) => req<{ version_id: string }>('POST', `/api/decks/${id}/versions/${vid}/restore`),
  layoutSlide: (id: string, layout: LayoutName) => req<Slide>('POST', `/api/decks/${id}/layout`, { layout }),
  listTemplates: () => req<TemplateInfo[]>('GET', '/api/templates'),
  getTemplate: (id: string) => req<TemplateInfo>('GET', `/api/templates/${id}`),
  templateSamples: (id: string) => req<Slide[]>('GET', `/api/templates/${id}/samples`),
  listSkills: () => req<SkillList>('GET', '/api/skills'),
  getSkill: (id: string) => req<SkillDetail>('GET', `/api/skills/${id}`),
  createSkill: (s: SkillInput) => req<SkillDetail>('POST', '/api/skills', s),
  updateSkill: (id: string, s: SkillInput) => req<SkillDetail>('PUT', `/api/skills/${id}`, s),
  deleteSkill: (id: string) => req<{ ok: boolean }>('DELETE', `/api/skills/${id}`),
  copySkill: (id: string) => req<SkillDetail>('POST', `/api/skills/${id}/copy`),
  parseSkill: (file: File) => { const f = new FormData(); f.append('file', file); return req<ParsedSkill>('POST', '/api/skills/parse', f) },
  tidySkill: (markdown: string) => req<{ markdown: string }>('POST', '/api/skills/tidy', { markdown }),
  skillDraft: (convId: string) => req<SkillFields>('POST', `/api/conversations/${convId}/skill-draft`),
  listShowcase: () => req<ShowcaseEntry[]>('GET', '/api/showcase'),
  getShowcase: (id: string) => req<{ demo: ShowcaseEntry; deck: Deck }>('GET', `/api/showcase/${id}`),
  collectShowcase: (deckId: string, title?: string) => req<ShowcaseEntry>('POST', '/api/showcase', { deck_id: deckId, title }),
  deleteShowcase: (id: string) => req<{ ok: boolean }>('DELETE', `/api/showcase/${id}`),
  checkTemplate: (id: string) => req<TemplateCheck>('POST', `/api/templates/${id}/check`),
  renameTemplate: (id: string, name: string) => req<TemplateInfo>('PATCH', `/api/templates/${id}`, { name }),
  uploadLooseFile: (file: File) => { const f = new FormData(); f.append('file', file); return req<UploadedFile>('POST', '/api/files', f) },
  deleteTemplate: (id: string) => req<{ ok: boolean }>('DELETE', `/api/templates/${id}`),
  listFonts: () => req<FontInfo[]>('GET', '/api/fonts'),
  uploadAsset: (file: Blob, name = 'image.png') => { const f = new FormData(); f.append('file', file, name); return req<{ asset_id: string; url: string; width: number; height: number }>('POST', '/api/assets', f) },
}

export type SSEHandler = (event: string, data: any) => void

/** POST that returns text/event-stream; calls onEvent for each event. Resolves when the stream ends. */
export async function postSSE(url: string, body: unknown, onEvent: SSEHandler, signal?: AbortSignal): Promise<void> {
  const form = body instanceof FormData
  const r = await fetch(url, { method: 'POST', headers: form ? undefined : { 'Content-Type': 'application/json' }, body: form ? body : JSON.stringify(body), signal })
  if (!r.ok || !r.body) {
    let msg = `请求失败（${r.status}）`
    try { const j = await r.json(); msg = typeof j.detail === 'string' ? j.detail : msg } catch { /* ignore */ }
    throw new ApiError(r.status, msg)
  }
  const reader = r.body.getReader()
  const decoder = new TextDecoder()
  let buf = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buf += decoder.decode(value, { stream: true })
    let idx
    while ((idx = buf.indexOf('\n\n')) >= 0) {
      const chunk = buf.slice(0, idx)
      buf = buf.slice(idx + 2)
      let event = 'message'
      const data: string[] = []
      for (const line of chunk.split('\n')) {
        if (line.startsWith('event:')) event = line.slice(6).trim()
        else if (line.startsWith('data:')) data.push(line.slice(5).trimStart())
      }
      if (data.length) { try { onEvent(event, JSON.parse(data.join('\n'))) } catch { /* ignore bad chunk */ } }
    }
  }
}

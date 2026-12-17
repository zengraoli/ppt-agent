import { BookmarkPlus, MoreHorizontal, Save } from 'lucide-react'
import { useState } from 'react'
import { api } from '@/api/client'
import type { SkillFields, SkillList } from '@/api/types'
import { Spinner } from '@/components/ui/button'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/overlay'
import { SkillEditor } from '@/skills/SkillEditor'
import { useChat } from '@/store/chat'
import { useDeck } from '@/store/deck'

/** "更多" in the PPT panel (v0.3.2 7, 8): save the deck's method as a skill; add a copy of the deck to the showcase. */
export function MoreMenu({ disabled }: { disabled?: boolean }) {
  const deck = useDeck((s) => s.deck)
  const saveNow = useDeck((s) => s.saveNow)
  const convId = useChat((s) => s.convId)
  const [busy, setBusy] = useState('')
  const [msg, setMsg] = useState('')
  const [draft, setDraft] = useState<{ fields: SkillFields; list: SkillList } | null>(null)
  if (!deck || !convId) return null

  const saveAsSkill = async () => {
    setBusy('正在根据这份 PPT 写技能草稿……')
    setMsg('')
    try {
      const [fields, list] = await Promise.all([api.skillDraft(convId), api.listSkills()])
      setDraft({ fields, list })
    } catch (e) { setMsg(`没写成：${(e as Error).message}`) } finally { setBusy('') }
  }
  const collect = async () => {
    setBusy('正在收藏……')
    setMsg('')
    try {
      await saveNow()
      const r = await api.collectShowcase(deck.id)
      setMsg(`已加入精品示例：${r.title}`)
    } catch (e) { setMsg(`没加进去：${(e as Error).message}`) } finally { setBusy('') }
  }
  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger data-testid="deck-more" title="更多" disabled={disabled || !!busy}
          className="flex h-8 items-center rounded-md px-2 text-graphite outline-none hover:bg-paper disabled:opacity-40 cursor-pointer">
          {busy ? <Spinner /> : <MoreHorizontal size={16} />}
        </DropdownMenuTrigger>
        <DropdownMenuContent>
          <DropdownMenuItem data-testid="save-as-skill" onSelect={saveAsSkill}><Save size={14} /> 保存为技能</DropdownMenuItem>
          <DropdownMenuItem data-testid="add-to-showcase" onSelect={collect}><BookmarkPlus size={14} /> 加入精品示例</DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      {(busy || msg) && (
        <div data-testid="deck-more-msg" className="fixed bottom-6 left-1/2 z-40 -translate-x-1/2 rounded-md border border-line bg-chalk px-3 py-2 text-[13px] shadow-lg">
          {busy || msg} {msg && <button className="ml-2 text-mist hover:text-ink cursor-pointer" onClick={() => setMsg('')}>知道了</button>}
        </div>
      )}
      {draft && (
        <SkillEditor title="保存为技能（草稿，改好后保存）" initial={draft.fields} categories={draft.list.categories}
          onClose={() => setDraft(null)} onSaved={(s) => { setDraft(null); setMsg(`已保存为技能：${s.name}，在首页的技能里可以选到`) }} />
      )}
    </>
  )
}

import { BookOpen } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '@/api/client'
import type { SkillList } from '@/api/types'
import { SkillPicker } from '@/skills/SkillPicker'
import { useChat } from '@/store/chat'

/** The conversation's skill, above the input (v0.3.2 10). Before there is a deck it can be switched or removed (sent with the
 * next message, an unapproved outline is then planned again); afterwards it is read-only. */
export function SkillBar() {
  const conv = useChat((s) => s.conv)
  const streaming = useChat((s) => s.streaming)
  const next = useChat((s) => s.nextSkill)
  const setNext = useChat((s) => s.setNextSkill)
  const [skills, setSkills] = useState<SkillList | null>(null)
  const locked = !!conv?.deck_id
  // v0.3.2 15.2 item 6: approved and stopped, not withdrawn yet; the backend ignores a switch while generating
  const waiting = !locked && conv?.stage === 'generating'
  useEffect(() => { if (conv && !locked && !waiting && !skills) api.listSkills().then(setSkills).catch(() => undefined) }, [conv, locked, waiting, skills])
  if (!conv) return null
  if (locked || waiting) {
    if (!conv.skill) return null
    return (
      <div data-testid="skill-bar" className="mb-2 flex items-center gap-1.5 px-1 text-xs text-graphite">
        <BookOpen size={13} /> 技能：<span className="text-ink">{conv.skill.name}</span>
        <span className="text-mist">{locked ? '（PPT 生成后不能更换）' : '（撤回确认后可以更换）'}</span>
      </div>
    )
  }
  const current = next !== undefined ? next?.id ?? null : conv.skill?.id ?? null
  const changed = next !== undefined && (next?.id ?? null) !== (conv.skill?.id ?? null)
  const list = skills ?? (conv.skill ? { categories: [], skills: [{ ...conv.skill, description: '', category_name: '', scenarios: '', source: 'builtin' as const, gen_mode: null, page_count: null, updated_at: null }] } : null)
  return (
    <div data-testid="skill-bar" className="mb-2 flex flex-wrap items-center gap-2 px-1">
      <SkillPicker skills={list} value={current} disabled={streaming} testId="conv-skill-picker"
        onChange={(s) => setNext((s?.id ?? null) === (conv.skill?.id ?? null) ? undefined : s ? { id: s.id, name: s.name } : null)} />
      {changed && <span data-testid="skill-pending" className="text-xs text-mist">随下一条消息生效；还没确认的大纲会按新的技能重新出</span>}
    </div>
  )
}

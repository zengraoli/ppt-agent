import { BookOpen, Check, ChevronDown, Search } from 'lucide-react'
import { useMemo, useState } from 'react'
import type { SkillList, SkillSummary } from '@/api/types'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/overlay'
import { cn } from '@/lib/utils'

/** Skills grouped by category, built-in categories first, then the user's own ones; filtered by a search text. */
export function groupSkills(list: SkillList | null, query = ''): { id: string; name: string; skills: SkillSummary[] }[] {
  if (!list) return []
  const q = query.trim().toLowerCase()
  const hit = (s: SkillSummary) => !q || [s.name, s.description, s.scenarios, s.category_name].some((t) => t.toLowerCase().includes(q))
  const groups = list.categories.map((c) => ({ ...c, skills: list.skills.filter((s) => s.category === c.id && hit(s)) }))
  const known = new Set(list.categories.map((c) => c.id))
  const other = list.skills.filter((s) => !known.has(s.category) && hit(s))
  if (other.length) groups.push({ id: '', name: '未分类', skills: other })
  return groups.filter((g) => g.skills.length)
}

/** "技能：不使用" picker with search, grouped by category (home page, above the chat input). */
export function SkillPicker({ skills, value, onChange, disabled, label = '技能', testId = 'skill-picker', className }: {
  skills: SkillList | null; value: string | null; onChange: (s: SkillSummary | null) => void; disabled?: boolean
  label?: string; testId?: string; className?: string
}) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const groups = useMemo(() => groupSkills(skills, query), [skills, query])
  const current = skills?.skills.find((s) => s.id === value)
  const pick = (s: SkillSummary | null) => { onChange(s); setOpen(false); setQuery('') }
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger data-testid={testId} disabled={disabled}
        className={cn('flex h-7 max-w-full items-center gap-1.5 whitespace-nowrap rounded-md border px-2.5 text-[13px] outline-none cursor-pointer disabled:cursor-default',
          current ? 'border-primary/50 bg-primary/10 text-ink' : 'border-line text-graphite hover:text-ink', className)}>
        <BookOpen size={15} className="shrink-0" />
        <span className="truncate">{label}：{current?.name ?? '不使用'}</span>
        {!disabled && <ChevronDown size={13} className="shrink-0" />}
      </PopoverTrigger>
      <PopoverContent align="start" className="w-[340px] p-2">
        <div className="flex items-center gap-2 rounded-md border border-line bg-paper px-2">
          <Search size={14} className="text-mist" />
          <input autoFocus value={query} onChange={(e) => setQuery(e.target.value)} placeholder="搜索技能" data-testid={`${testId}-search`}
            className="h-8 min-w-0 flex-1 bg-transparent text-[13px] outline-none placeholder:text-mist" />
        </div>
        <div className="scrollbar-thin mt-2 max-h-[360px] overflow-y-auto">
          <button onClick={() => pick(null)} data-testid={`${testId}-none`}
            className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-left text-[13px] hover:bg-paper cursor-pointer">
            <span className="flex-1">不使用</span>{!value && <Check size={14} />}
          </button>
          {groups.map((g) => (
            <div key={g.id || 'other'} className="mt-1.5">
              <div className="px-2.5 pb-0.5 text-xs text-mist">{g.name}</div>
              {g.skills.map((s) => (
                <button key={s.id} onClick={() => pick(s)} data-skill={s.id}
                  className="flex w-full items-start gap-2 rounded-md px-2.5 py-1.5 text-left hover:bg-paper cursor-pointer">
                  <span className="min-w-0 flex-1">
                    <span className="block text-[13px]">{s.name}{s.source === 'custom' && <span className="ml-1.5 text-xs text-mist">我的</span>}</span>
                    <span className="block truncate text-xs text-mist">{s.description}</span>
                  </span>
                  {value === s.id && <Check size={14} className="mt-0.5" />}
                </button>
              ))}
            </div>
          ))}
          {!groups.length && query && <div className="px-2.5 py-3 text-center text-xs text-mist">没有找到“{query}”相关的技能</div>}
        </div>
      </PopoverContent>
    </Popover>
  )
}

import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '@/api/client'
import type { ShowcaseEntry } from '@/api/types'
import { Chip, Spinner } from '@/components/ui/button'
import { SlideView } from '@/deck/SlideView'

export const MODE_CN = { template: '模板', html: 'HTML 自由设计' } as const

export default function Showcase() {
  const [items, setItems] = useState<ShowcaseEntry[] | null>(null)
  const [skill, setSkill] = useState<string>('all')
  const [err, setErr] = useState('')
  const navigate = useNavigate()
  useEffect(() => { api.listShowcase().then(setItems).catch((e) => setErr((e as Error).message)) }, [])
  const skills = [...new Map((items ?? []).filter((e) => e.skill).map((e) => [e.skill!.id, e.skill!.name])).entries()]
  const shown = (items ?? []).filter((e) => skill === 'all' || (skill === 'none' ? !e.skill : e.skill?.id === skill))
  return (
    <div className="scrollbar-thin h-full overflow-y-auto">
      <div className="mx-auto max-w-[1100px] px-10 pb-16 pt-12">
        <h1 className="font-serif text-[36px] font-semibold leading-[48px]">精品示例</h1>
        <p className="mt-2 text-sm text-graphite">做得好的 PPT 放在这里：随产品发布的示例，和你在本机收藏的。点开逐页看，“照这个做”带着同样的技能和风格回到首页。</p>
        {items && items.length > 0 && (
          <div data-testid="showcase-filter" className="mt-6 flex flex-wrap gap-2">
            <Chip selected={skill === 'all'} onClick={() => setSkill('all')}>全部</Chip>
            {skills.map(([id, name]) => <Chip key={id} selected={skill === id} onClick={() => setSkill(id)}>{name}</Chip>)}
            {items.some((e) => !e.skill) && <Chip selected={skill === 'none'} onClick={() => setSkill('none')}>没用技能</Chip>}
          </div>
        )}
        {err && <p className="mt-4 text-[13px] text-laser">{err}</p>}
        {!items && !err && <div className="mt-10 text-center"><Spinner /></div>}
        {items && !items.length && <p className="mt-10 text-center text-[13px] text-mist">还没有示例。在 PPT 面板右上角的“更多”里可以把当前的 PPT 加入精品示例。</p>}
        <div className="mt-6 grid grid-cols-[repeat(auto-fill,minmax(250px,1fr))] gap-x-6 gap-y-8">
          {shown.map((e) => (
            <button key={e.id} data-showcase={e.id} onClick={() => navigate(`/showcase/${e.id}`)} className="group text-left cursor-pointer">
              <div className="relative overflow-hidden rounded-md border border-line group-hover:border-mist">
                {e.cover ? <SlideView slide={e.cover} width={250} className="!w-full" /> : <div className="aspect-video bg-paper" />}
                {e.source === 'local' && <span className="absolute left-2 top-2 rounded bg-chalk/90 px-1.5 text-xs text-ink">本机</span>}
              </div>
              <div className="mt-2 truncate text-[13px] font-medium">{e.title}</div>
              <div className="mt-0.5 flex flex-wrap gap-x-3 text-xs text-graphite">
                <span>{e.skill?.name ?? '没用技能'}</span><span>{MODE_CN[e.gen_mode] ?? e.gen_mode}</span><span>{e.pages} 页</span>
              </div>
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}

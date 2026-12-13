import { useState } from 'react'
import type { Question } from '@/api/types'
import { Button, Chip } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { useChat } from '@/store/chat'

export function QuestionsCard({ questions, intro, answered }: { questions: Question[]; intro?: string; answered?: boolean }) {
  const init = Object.fromEntries(questions.map((q) => [q.id, q.default ?? q.options[0]?.value ?? '']))
  const [picked, setPicked] = useState<Record<string, string>>(init)
  const [custom, setCustom] = useState<Record<string, string>>({})
  const send = useChat((s) => s.send)

  const labelOf = (q: Question, v: string) => q.options.find((o) => o.value === v)?.label ?? v
  const submit = (useDefaults: boolean) => {
    const answers = questions.map((q) => {
      const v = useDefaults ? init[q.id] : picked[q.id]
      const ans = v === '__custom' ? (custom[q.id] || '由你决定') : labelOf(q, v)
      return { id: q.id, question: q.question, answer: ans }
    })
    send({ answers }, { kind: 'answers', content: { answers } })
  }

  return (
    <div className={cn('rounded-xl border border-line bg-chalk p-5', answered && 'opacity-70')}>
      {intro && <p className="mb-3 text-sm">{intro}</p>}
      <div className="space-y-4">
        {questions.map((q) => (
          <div key={q.id}>
            <div className="mb-2 text-[13px] font-medium">{q.question}</div>
            <div className="flex flex-wrap gap-2">
              {q.options.map((o) => (
                <Chip key={o.value} selected={picked[q.id] === o.value} disabled={answered} onClick={() => setPicked({ ...picked, [q.id]: o.value })}>{o.label}</Chip>
              ))}
              {q.allow_custom !== false && (
                picked[q.id] === '__custom'
                  ? <input autoFocus value={custom[q.id] ?? ''} onChange={(e) => setCustom({ ...custom, [q.id]: e.target.value })} placeholder="自己填"
                      className="h-[30px] w-40 rounded-full border border-primary px-3 text-[13px] outline-none" />
                  : <Chip disabled={answered} onClick={() => setPicked({ ...picked, [q.id]: '__custom' })}>自己填</Chip>
              )}
            </div>
          </div>
        ))}
      </div>
      {!answered && (
        <div className="mt-4 flex items-center gap-2 border-t border-line pt-3.5">
          <span className="text-xs text-graphite">已经按最常见的情况选好了默认项。</span>
          <Button variant="secondary" className="ml-auto" onClick={() => submit(true)}>按默认继续</Button>
          <Button onClick={() => submit(false)}>确认</Button>
        </div>
      )}
    </div>
  )
}

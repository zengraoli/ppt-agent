import { HelpCircle } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent } from '@/components/ui/overlay'
import { cn } from '@/lib/utils'

/** Bump when a new generation mode is added: everyone sees the guide once more (v0.3.1 task doc 11.2). */
export const GUIDE_VERSION = 1

const MODES = [
  {
    img: '/guide/template.jpg', name: '模板',
    lines: ['选一套模板，或者让系统自动选，也可以导入自己的 PPT 模板。', '版面按固定版式排，稳定、快，整份风格统一。', '版面是固定的十几种。'],
  },
  {
    img: '/guide/html.jpg', name: 'HTML 自由设计',
    lines: ['不用模板，模型按主题定一套配色和字体。', '每一页由模型设计，版面更灵活。', '大约多等 1–2 分钟；个别页面排不好时，会自动改用固定版式。'],
  },
]

export function GenModeGuide({ open, onOpenChange }: { open: boolean; onOpenChange: (v: boolean) => void }) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title="两种生成方式" data-testid="gen-mode-guide" className="w-[min(92vw,880px)]">
        <div className="grid grid-cols-2 gap-5">
          {MODES.map((m) => (
            <div key={m.name} className="rounded-lg border border-line bg-paper p-3">
              <img src={m.img} alt={m.name} className="aspect-video w-full rounded object-cover" />
              <div className="mt-3 text-[15px] font-medium">{m.name}</div>
              <ul className="mt-1.5 space-y-1 text-[13px] leading-5 text-graphite">
                {m.lines.map((l) => <li key={l}>{l}</li>)}
              </ul>
            </div>
          ))}
        </div>
        <div className="mt-4 flex items-center">
          <span className="text-[13px] text-graphite">两种方式生成的 PPT，都可以在网页和 PowerPoint 里改字。</span>
          <Button className="ml-auto" onClick={() => onOpenChange(false)}>知道了</Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}

export function HelpButton({ onClick, testId, className }: { onClick: () => void; testId: string; className?: string }) {
  return (
    <button type="button" data-testid={testId} title="两种生成方式有什么不同" onClick={onClick}
      className={cn('inline-flex items-center text-mist hover:text-ink cursor-pointer', className)}>
      <HelpCircle size={15} />
    </button>
  )
}

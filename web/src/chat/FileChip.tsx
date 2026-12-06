import { FileText, Image as ImageIcon, X } from 'lucide-react'
import { cn, formatSize } from '@/lib/utils'
import { Spinner } from '@/components/ui/button'

export function FileChip({ name, size, kind, status, error, onRemove, className }: {
  name: string; size?: number; kind?: string; status?: string; error?: string | null; onRemove?: () => void; className?: string
}) {
  const Icon = kind === 'image' || /\.(png|jpe?g)$/i.test(name) ? ImageIcon : FileText
  return (
    <span title={error ?? undefined} className={cn('inline-flex h-8 max-w-[260px] items-center gap-2 rounded-md border px-2.5 text-[13px]',
      status === 'failed' ? 'border-laser/40 bg-laser/5 text-laser' : 'border-line bg-paper text-ink', className)}>
      {status === 'parsing' ? <Spinner className="text-graphite" /> : <Icon size={14} className="shrink-0 text-graphite" />}
      <span className="truncate">{name}</span>
      {size !== undefined && <span className="shrink-0 text-xs text-mist">{formatSize(size)}</span>}
      {status === 'failed' && <span className="shrink-0 text-xs">读取失败</span>}
      {onRemove && <button type="button" onClick={onRemove} className="shrink-0 text-mist hover:text-ink cursor-pointer"><X size={12} /></button>}
    </span>
  )
}

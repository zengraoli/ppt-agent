import type { TemplateInfo } from '@/api/types'
import { cn } from '@/lib/utils'

/** Small preview of a template: cover background + a sample title in the template's font and colour. */
export function TemplateThumb({ t, width = 176, label, className }: { t: TemplateInfo; width?: number; label?: string; className?: string }) {
  const h = (width * 9) / 16
  const cover = t.backgrounds?.cover
  const sa = cover?.safe_area ?? { x: 0.1, y: 0.1, w: 0.8, h: 0.8 }
  const dark = cover?.is_dark
  return (
    <div data-template-thumb className={cn('relative overflow-hidden rounded-md border border-line bg-white', className)}
      style={{ width, height: h, backgroundColor: t.palette.bg, backgroundImage: t.previews.cover ? `url("${t.previews.cover}")` : undefined, backgroundSize: '100% 100%' }}>
      <div className="absolute flex items-center justify-center text-center" style={{
        left: sa.x * width, top: sa.y * h, width: sa.w * width, height: sa.h * h,
        fontFamily: `'${t.fonts.title}'`, fontWeight: 700, fontSize: Math.max(10, width / 12),
        color: dark ? '#ffffff' : t.palette.text, lineHeight: 1.3,
      }}>
        {!t.previews.cover && <span className="mr-2 inline-block w-[3px] self-stretch" style={{ background: t.palette.primary, maxHeight: width / 7, alignSelf: 'center', height: width / 7 }} />}
        {label ?? t.name}
      </div>
    </div>
  )
}

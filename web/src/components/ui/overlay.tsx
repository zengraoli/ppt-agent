import { Dialog as DialogPrimitive, Popover as PopoverPrimitive, DropdownMenu as Menu } from 'radix-ui'
import { X } from 'lucide-react'
import * as React from 'react'
import { cn } from '@/lib/utils'
import { useUi } from '@/store/ui'

export const Popover = PopoverPrimitive.Root
export const PopoverTrigger = PopoverPrimitive.Trigger
export const PopoverAnchor = PopoverPrimitive.Anchor

/** Portals render in <body>, outside the zoomed AppShell: zoom the content itself so pop-ups match the UI scale and stay positioned correctly. */
const useZoom = (style?: React.CSSProperties) => ({ ...style, zoom: useUi((s) => s.scale) })

export function PopoverContent({ className, align = 'end', sideOffset = 6, style, ...props }: React.ComponentProps<typeof PopoverPrimitive.Content>) {
  const zoomed = useZoom(style)
  return (
    <PopoverPrimitive.Portal>
      <PopoverPrimitive.Content align={align} sideOffset={sideOffset} style={zoomed}
        className={cn('z-50 rounded-xl border border-line bg-chalk p-4 shadow-[0_8px_30px_rgba(0,0,0,0.5)] outline-none', className)} {...props} />
    </PopoverPrimitive.Portal>
  )
}

export const Dialog = DialogPrimitive.Root
export function DialogContent({ className, children, title, style, ...props }: React.ComponentProps<typeof DialogPrimitive.Content> & { title: string }) {
  const zoomed = useZoom(style)
  return (
    <DialogPrimitive.Portal>
      <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-black/60" />
      <DialogPrimitive.Content style={zoomed} className={cn('fixed left-1/2 top-1/2 z-50 w-[min(92vw,960px)] -translate-x-1/2 -translate-y-1/2 rounded-xl bg-chalk p-5 shadow-2xl outline-none', className)} {...props}>
        <div className="mb-3 flex items-center justify-between">
          <DialogPrimitive.Title className="font-serif text-base font-semibold">{title}</DialogPrimitive.Title>
          <DialogPrimitive.Close className="rounded p-1 text-graphite hover:bg-paper cursor-pointer"><X size={16} /></DialogPrimitive.Close>
        </div>
        <DialogPrimitive.Description className="sr-only">{title}</DialogPrimitive.Description>
        {children}
      </DialogPrimitive.Content>
    </DialogPrimitive.Portal>
  )
}

export const DropdownMenu = Menu.Root
export const DropdownMenuTrigger = Menu.Trigger
export function DropdownMenuContent({ className, align = 'end', style, ...props }: React.ComponentProps<typeof Menu.Content>) {
  const zoomed = useZoom(style)
  return (
    <Menu.Portal>
      <Menu.Content align={align} sideOffset={6} style={zoomed} className={cn('z-50 min-w-36 rounded-lg border border-line bg-chalk p-1 shadow-lg', className)} {...props} />
    </Menu.Portal>
  )
}
export function DropdownMenuItem({ className, ...props }: React.ComponentProps<typeof Menu.Item>) {
  return <Menu.Item className={cn('flex cursor-pointer items-center gap-2 rounded-md px-2.5 py-1.5 text-[13px] outline-none data-[highlighted]:bg-paper data-[disabled]:opacity-40', className)} {...props} />
}

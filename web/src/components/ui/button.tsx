import { cva, type VariantProps } from 'class-variance-authority'
import * as React from 'react'
import { cn } from '@/lib/utils'

const buttonVariants = cva(
  'inline-flex items-center justify-center gap-1.5 whitespace-nowrap rounded-md text-[13px] font-medium leading-5 transition-colors disabled:pointer-events-none disabled:opacity-45 outline-none focus-visible:ring-2 focus-visible:ring-primary/30 cursor-pointer',
  {
    variants: {
      variant: {
        primary: 'bg-primary text-on-primary hover:bg-primary/85',
        secondary: 'bg-chalk text-ink border border-line hover:bg-paper',
        ghost: 'text-ink hover:bg-paper',
        danger: 'bg-laser text-white hover:bg-laser/90',
        laser: 'bg-laser text-white hover:bg-laser/90',
      },
      size: { md: 'h-[34px] px-3.5', sm: 'h-7 px-2.5 text-xs', icon: 'h-8 w-8 p-0', iconSm: 'h-7 w-7 p-0' },
    },
    defaultVariants: { variant: 'primary', size: 'md' },
  },
)

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> {}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(({ className, variant, size, ...props }, ref) => (
  <button ref={ref} className={cn(buttonVariants({ variant, size }), className)} {...props} />
))
Button.displayName = 'Button'

export function Chip({ selected, className, ...props }: React.ButtonHTMLAttributes<HTMLButtonElement> & { selected?: boolean }) {
  return (
    <button
      type="button"
      className={cn(
        'inline-flex h-[30px] items-center gap-1.5 rounded-full border px-3 text-[13px] leading-5 transition-colors cursor-pointer',
        selected ? 'border-primary bg-primary text-on-primary' : 'border-line bg-chalk text-ink hover:border-mist',
        className,
      )}
      {...props}
    />
  )
}

export function Segmented<T extends string>({ value, options, onChange, className }: {
  value: T; options: { value: T; label: React.ReactNode; disabled?: boolean }[]; onChange: (v: T) => void; className?: string
}) {
  return (
    <div className={cn('inline-flex rounded-lg border border-line bg-paper p-0.5', className)}>
      {options.map((o) => (
        <button key={o.value} type="button" disabled={o.disabled} onClick={() => onChange(o.value)}
          className={cn('inline-flex h-7 items-center gap-1.5 rounded-md px-3 text-[13px] cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed',
            value === o.value ? 'bg-primary text-on-primary' : 'text-ink hover:bg-chalk')}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function Switch({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label?: string }) {
  return (
    <button type="button" role="switch" aria-checked={checked} aria-label={label} onClick={() => onChange(!checked)}
      className={cn('relative h-5 w-9 rounded-full transition-colors cursor-pointer', checked ? 'bg-primary' : 'bg-line')}>
      <span className={cn('absolute top-0.5 h-4 w-4 rounded-full shadow transition-all', checked ? 'left-[18px] bg-on-primary' : 'left-0.5 bg-ink')} />
    </button>
  )
}

export function Spinner({ className }: { className?: string }) {
  return <span className={cn('inline-block h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent', className)} />
}

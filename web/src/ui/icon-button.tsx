import { type LucideIcon } from 'lucide-react'
import { type ComponentProps } from 'react'

interface Props extends Omit<ComponentProps<'button'>, 'children'> {
  label: string
  icon: LucideIcon
}

export function IconButton({ label, icon: Icon, ...rest }: Props) {
  return (
    <button type="button" className="iconbtn" aria-label={label} title={label} {...rest}>
      <Icon size={20} strokeWidth={1.75} aria-hidden />
    </button>
  )
}

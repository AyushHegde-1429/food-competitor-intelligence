import type { ButtonHTMLAttributes } from 'react'

export function Chip({
  className = '',
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button className={`ui-chip ${className}`.trim()} type="button" {...props} />
}

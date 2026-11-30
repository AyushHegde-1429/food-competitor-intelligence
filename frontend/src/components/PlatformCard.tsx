import type { HTMLAttributes, ReactNode } from 'react'
import { Card } from './Card'
import { PlatformMark } from './PlatformMark'

export function PlatformCard({
  platform,
  incomplete = false,
  children,
  className = '',
  ...props
}: HTMLAttributes<HTMLElement> & {
  platform: string
  incomplete?: boolean
  children?: ReactNode
}) {
  return (
    <Card
      className={`ui-platform-card${incomplete ? ' ui-platform-card--incomplete' : ''} ${className}`.trim()}
      aria-label={`${platform} platform`}
      {...props}
    >
      <PlatformMark platform={platform} size="md" />
      {children}
    </Card>
  )
}

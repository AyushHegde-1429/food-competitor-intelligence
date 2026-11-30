import { useState } from 'react'

export interface PlatformMarkProps {
  platform: string
  size?: 'sm' | 'md'
}

function platformInitial(platform: string): string {
  if (platform.toLocaleLowerCase().includes('noon')) return 'N'
  return 'T'
}

function platformSlug(platform: string): string {
  return platform.toLocaleLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')
}

export function PlatformMark({ platform, size = 'md' }: PlatformMarkProps) {
  const [hasLogo, setHasLogo] = useState(true)
  return (
    <span className={`platform-mark platform-mark--${size}`} aria-label={platform}>
      <span className="platform-mark__tile" aria-hidden="true">
        {hasLogo ? (
          <img
            src={`/brands/${platformSlug(platform)}.svg`}
            alt=""
            onError={() => setHasLogo(false)}
          />
        ) : (
          <span>{platformInitial(platform)}</span>
        )}
      </span>
      <span className="platform-mark__name">{platform}</span>
    </span>
  )
}

import type { ReactNode } from 'react'

export function EmptyState({
  title,
  description,
  children,
}: {
  title: string
  description: string
  children?: ReactNode
}) {
  return (
    <section className="ui-state ui-empty-state">
      <div className="ui-empty-count" aria-hidden="true">0</div>
      <h2>{title}</h2>
      <p>{description}</p>
      {children}
    </section>
  )
}

import type { ReactNode } from 'react'

export function ErrorState({
  title,
  description,
  children,
}: {
  title: string
  description: string
  children?: ReactNode
}) {
  return (
    <section className="ui-state ui-error-state" role="alert">
      <span className="ui-error-icon" aria-hidden="true">!</span>
      <h2>{title}</h2>
      <p>{description}</p>
      {children}
    </section>
  )
}

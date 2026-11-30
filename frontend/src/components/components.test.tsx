import { fireEvent, render, screen } from '@testing-library/react'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { BottomSheet } from './BottomSheet'
import { Button } from './Button'
import { Chip } from './Chip'
import { EmptyState } from './EmptyState'
import { ErrorState } from './ErrorState'
import { FreshnessChip } from './FreshnessChip'
import { PlatformCard } from './PlatformCard'
import { PlatformMark } from './PlatformMark'
import { Skeleton } from './Skeleton'
import { Stepper } from './Stepper'
import { Wordmark } from './Wordmark'

describe('foundation components', () => {
  it('renders the three button variants and a selectable chip', () => {
    render(
      <>
        <Button>Primary</Button>
        <Button variant="outline">Outline</Button>
        <Button variant="ghost">Ghost</Button>
        <Chip aria-pressed="true">Selected</Chip>
      </>,
    )
    expect(screen.getByRole('button', { name: 'Primary' })).toHaveClass('ui-button--primary')
    expect(screen.getByRole('button', { name: 'Outline' })).toHaveClass('ui-button--outline')
    expect(screen.getByRole('button', { name: 'Ghost' })).toHaveClass('ui-button--ghost')
    expect(screen.getByRole('button', { name: 'Selected' })).toHaveClass('ui-chip')
  })

  it('shows neutral platform fallbacks with the platform name', () => {
    render(<><PlatformMark platform="Talabat" /><PlatformMark platform="Noon Food" size="sm" /></>)
    expect(screen.getByText('Talabat')).toBeInTheDocument()
    expect(screen.getByText('Noon Food')).toBeInTheDocument()
  })

  it('offers bounded quantity controls', () => {
    function Harness() {
      const [value, setValue] = useState(1)
      return <Stepper value={value} onChange={setValue} label="Fries" />
    }
    render(<Harness />)
    expect(screen.getByText('1')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Decrease Fries' })).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: 'Increase Fries' }))
    expect(screen.getByText('2')).toBeInTheDocument()
  })

  it('renders cards, states, skeletons and freshness language', () => {
    render(
      <>
        <PlatformCard platform="Noon Food" incomplete>Partial menu</PlatformCard>
        <Skeleton />
        <EmptyState title="Your basket is waiting" description="Add something." />
        <ErrorState title="Prices couldn't load" description="Try again." />
        <FreshnessChip status="stale" checkedAt="2026-10-06T00:00:00Z" shouldRefresh />
        <Wordmark />
      </>,
    )
    expect(screen.getByRole('article', { name: 'Noon Food platform' })).toHaveClass('ui-platform-card--incomplete')
    expect(screen.getByText('Your basket is waiting')).toBeInTheDocument()
    expect(screen.getByText("Prices couldn't load")).toBeInTheDocument()
    expect(screen.getByText('Prices need a refresh')).toBeInTheDocument()
    expect(screen.getByLabelText('Cartly')).toHaveTextContent('cartly')
  })

  it('supports Escape and close-button dismissal for a keyboard-usable sheet', () => {
    const onClose = vi.fn()
    render(<BottomSheet open title="Filters" onClose={onClose}><button type="button">Apply</button></BottomSheet>)
    expect(screen.getByRole('dialog', { name: 'Filters' })).toBeInTheDocument()
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(onClose).toHaveBeenCalledOnce()
    fireEvent.click(screen.getByRole('button', { name: 'Close sheet' }))
    expect(onClose).toHaveBeenCalledTimes(2)
  })

  it('traps keyboard focus in the sheet and restores focus after closing', () => {
    function Harness() {
      const [open, setOpen] = useState(false)
      return (
        <>
          <button type="button" onClick={() => setOpen(true)}>Open sheet</button>
          <BottomSheet open={open} title="Basket" onClose={() => setOpen(false)}>
            <button type="button">Apply</button>
          </BottomSheet>
        </>
      )
    }

    render(<Harness />)
    const trigger = screen.getByRole('button', { name: 'Open sheet' })
    trigger.focus()
    fireEvent.click(trigger)
    const close = screen.getByRole('button', { name: 'Close sheet' })
    const apply = screen.getByRole('button', { name: 'Apply' })
    expect(document.activeElement).toBe(close)
    fireEvent.keyDown(document, { key: 'Tab', shiftKey: true })
    expect(document.activeElement).toBe(apply)
    fireEvent.keyDown(document, { key: 'Tab' })
    expect(document.activeElement).toBe(close)
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(trigger).toHaveFocus()
  })
})

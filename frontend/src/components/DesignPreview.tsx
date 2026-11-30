import { useState } from 'react'
import { BottomSheet } from './BottomSheet'
import { Button } from './Button'
import { Card } from './Card'
import { Chip } from './Chip'
import { EmptyState } from './EmptyState'
import { ErrorState } from './ErrorState'
import { FreshnessChip } from './FreshnessChip'
import { IndependenceFooter } from './IndependenceFooter'
import { PlatformCard } from './PlatformCard'
import { PlatformMark } from './PlatformMark'
import { Skeleton } from './Skeleton'
import { Stepper } from './Stepper'
import { Wordmark } from './Wordmark'

function DesignPreview() {
  const [quantity, setQuantity] = useState(1)
  const [sheetOpen, setSheetOpen] = useState(false)
  const now = new Date().toISOString()
  const old = new Date(Date.now() - 55 * 86400000).toISOString()

  return (
    <main className="design-preview">
      <header className="design-preview__hero">
        <Wordmark />
        <p>Same basket. Both platforms. Fees shown where known.</p>
        <p>Independent by design.</p>
      </header>
      <h1>Design system preview</h1>
      <section className="design-preview__section" aria-label="Buttons and chips">
        <h2>Buttons and chips</h2>
        <div className="design-preview__row">
          <Button>Primary action</Button>
          <Button variant="outline">Outline</Button>
          <Button variant="ghost">Ghost</Button>
          <Chip>Selected filter</Chip>
          <Chip aria-pressed="false">Filter</Chip>
        </div>
      </section>
      <section className="design-preview__section" aria-label="Cards and platform marks">
        <h2>Cards and platform marks</h2>
        <div className="design-preview__row">
          <Card><strong>Surface card</strong><p>Paper background, white surface.</p></Card>
          <PlatformCard platform="Talabat"><p>Platform card content</p></PlatformCard>
          <PlatformCard platform="Noon Food" incomplete><p>Incomplete platform state</p></PlatformCard>
          <PlatformMark platform="Talabat" size="sm" />
          <PlatformMark platform="Noon Food" size="md" />
        </div>
      </section>
      <section className="design-preview__section">
        <h2>Stepper, skeleton, and freshness</h2>
        <div className="design-preview__row">
          <Stepper value={quantity} onChange={setQuantity} label="Preview quantity" />
          <Skeleton className="preview-skeleton" />
          <FreshnessChip status="fresh" checkedAt={now} />
          <FreshnessChip status="stale" checkedAt={old} shouldRefresh />
        </div>
      </section>
      <section className="design-preview__section">
        <h2>Empty and error states</h2>
        <div className="design-preview__row">
          <EmptyState title="Your basket is waiting" description="Pick a few favourites to compare." />
          <ErrorState title="Prices couldn't load" description="Your basket is still here. Try again." />
        </div>
      </section>
      <section className="design-preview__section">
        <h2>Bottom sheet</h2>
        <Button onClick={() => setSheetOpen(true)}>Open sheet</Button>
        <BottomSheet open={sheetOpen} title="Filters" onClose={() => setSheetOpen(false)}>
          <p>Keyboard-operable sheet content</p>
          <Button onClick={() => setSheetOpen(false)}>Done</Button>
        </BottomSheet>
      </section>
      <IndependenceFooter />
    </main>
  )
}

export default DesignPreview

import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { SelectionProvider, useSelection } from './SelectionContext'

function Probe() {
  const { selection, selectLocation, resetSelection } = useSelection()
  return (
    <>
      <span>{`${selection.country}|${selection.city}|${selection.location}`}</span>
      <button onClick={() => selectLocation({ country: 'UAE', city: 'Dubai', location: 'Deira' })}>select</button>
      <button onClick={resetSelection}>reset</button>
    </>
  )
}

describe('SelectionProvider', () => {
  it('stores all three values and reset clears them', () => {
    render(<SelectionProvider><Probe /></SelectionProvider>)
    expect(screen.getByText('||')).toBeInTheDocument()
    fireEvent.click(screen.getByText('select'))
    expect(screen.getByText('UAE|Dubai|Deira')).toBeInTheDocument()
    fireEvent.click(screen.getByText('reset'))
    expect(screen.getByText('||')).toBeInTheDocument()
  })
})

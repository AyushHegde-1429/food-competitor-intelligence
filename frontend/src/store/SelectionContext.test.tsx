import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { SelectionProvider, useSelection } from './SelectionContext'

function Probe() {
  const { selection, selectLocation, selectRestaurant, resetSelection } = useSelection()
  return (
    <>
      <span>{`${selection.country}|${selection.city}|${selection.location}|${selection.restaurantId}|${selection.handoffUrls.Talabat ?? ''}`}</span>
      <button onClick={() => selectLocation({ country: 'UAE', city: 'Dubai', location: 'Deira' })}>select</button>
      <button onClick={() => selectRestaurant("McDonald's", { Talabat: 'https://www.talabat.com/menu' })}>select restaurant</button>
      <button onClick={() => selectLocation({ country: 'UAE', city: 'Abu Dhabi', location: 'Central' })}>change location</button>
      <button onClick={resetSelection}>reset</button>
    </>
  )
}

describe('SelectionProvider', () => {
  it('stores all three values and reset clears them', () => {
    render(<SelectionProvider><Probe /></SelectionProvider>)
    expect(screen.getByText('||||')).toBeInTheDocument()
    fireEvent.click(screen.getByText('select'))
    expect(screen.getByText('UAE|Dubai|Deira||')).toBeInTheDocument()
    fireEvent.click(screen.getByText('select restaurant'))
    expect(screen.getByText("UAE|Dubai|Deira|McDonald's|https://www.talabat.com/menu")).toBeInTheDocument()
    fireEvent.click(screen.getByText('change location'))
    expect(screen.getByText('UAE|Abu Dhabi|Central||')).toBeInTheDocument()
    fireEvent.click(screen.getByText('reset'))
    expect(screen.getByText('||||')).toBeInTheDocument()
  })
})

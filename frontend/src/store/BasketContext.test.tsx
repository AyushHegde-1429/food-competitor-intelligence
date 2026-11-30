import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'
import { BasketPanel } from './BasketPanel'
import { BasketProvider, useBasket } from './BasketContext'
import { SelectionProvider, useSelection } from './SelectionContext'

function Harness() {
  const { addItem, items, setQuantity, removeItem, clearBasket } = useBasket()
  const { selectLocation, selectRestaurant } = useSelection()

  return (
    <>
      <button onClick={() => addItem('  Cheese   Burger ')}>Add Talabat item</button>
      <button onClick={() => addItem('CHEESE Burger')}>Add Noon item</button>
      <button onClick={() => addItem('Side')}>Add side</button>
      <button onClick={() => setQuantity('Cheese Burger', 11)}>Set invalid quantity</button>
      <button onClick={() => selectLocation({ country: 'UAE', city: 'Dubai', location: 'Deira' })}>
        Change location
      </button>
      <button onClick={() => selectRestaurant('Another restaurant')}>Change restaurant</button>
      <button onClick={() => removeItem('Cheese Burger')}>Remove burger</button>
      <button onClick={clearBasket}>Clear from store</button>
      <output>{JSON.stringify(items)}</output>
      <BasketPanel />
    </>
  )
}

function renderBasket() {
  return render(
    <MemoryRouter initialEntries={['/menu']}>
      <SelectionProvider>
        <BasketProvider><Harness /></BasketProvider>
      </SelectionProvider>
    </MemoryRouter>,
  )
}

describe('Basket store and panel', () => {
  it('merges case- and whitespace-equivalent items from different platforms', async () => {
    renderBasket()
    fireEvent.click(screen.getByRole('button', { name: 'Add Talabat item' }))
    fireEvent.click(screen.getByRole('button', { name: 'Add Noon item' }))
    expect(screen.getByText('2 items')).toBeInTheDocument()
    expect(screen.getByLabelText('Quantity for Cheese Burger')).toHaveValue(2)
  })

  it('shows an items-only mobile bar and opens a keyboard-dismissible basket editor', async () => {
    renderBasket()
    fireEvent.click(screen.getByRole('button', { name: 'Add Talabat item' }))
    expect(screen.getByText('Items only')).toBeInTheDocument()
    expect(screen.queryByText(/AED/)).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Edit basket' }))
    const dialog = await screen.findByRole('dialog', { name: 'Your basket' })
    expect(within(dialog).getByLabelText('Quantity for Cheese Burger')).toHaveValue(1)
    fireEvent.keyDown(document, { key: 'Escape' })
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('keeps quantities within integer bounds from one to ten', async () => {
    renderBasket()
    const add = screen.getByRole('button', { name: 'Add Talabat item' })
    for (let count = 0; count < 12; count += 1) fireEvent.click(add)
    expect(await screen.findByLabelText('Quantity for Cheese Burger')).toHaveValue(10)
    fireEvent.click(screen.getByRole('button', { name: 'Set invalid quantity' }))
    expect(screen.getByLabelText('Quantity for Cheese Burger')).toHaveValue(10)
  })

  it('removes items and clears the basket', async () => {
    renderBasket()
    fireEvent.click(screen.getByRole('button', { name: 'Add Talabat item' }))
    fireEvent.click(screen.getByRole('button', { name: 'Remove burger' }))
    expect(await screen.findByText('Your basket is empty.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Add Talabat item' }))
    fireEvent.click(screen.getByRole('button', { name: 'Clear basket' }))
    expect(await screen.findByText('Your basket is empty.')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Compare basket' })[0]).toBeDisabled()
  })

  it.each([
    ['location', 'Change location'],
    ['restaurant', 'Change restaurant'],
  ])('clears the basket and announces the reset when the %s changes', async (_kind, buttonName) => {
    renderBasket()
    fireEvent.click(screen.getByRole('button', { name: 'Add Talabat item' }))
    fireEvent.click(screen.getByRole('button', { name: buttonName }))
    expect(await screen.findByText('Basket cleared because the location changed')).toBeInTheDocument()
    await waitFor(() => expect(screen.getByText('Your basket is empty.')).toBeInTheDocument())
  })
})

import { useCallback, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { BottomSheet } from '../components/BottomSheet'
import { Button } from '../components/Button'
import { useBasket } from './BasketContext'

function BasketItemsEditor() {
  const { items, setQuantity, removeItem, clearBasket } = useBasket()
  return (
    <>
      <ul className="basket-items">
        {items.map((item) => (
          <li key={item.name}>
            <strong>{item.name}</strong>
            <div className="basket-item-controls">
              <label>
                Quantity
                <input
                  type="number"
                  min={1}
                  max={10}
                  step={1}
                  value={item.quantity}
                  onChange={(event) => setQuantity(item.name, Number(event.target.value))}
                  aria-label={`Quantity for ${item.name}`}
                />
              </label>
              <button type="button" className="secondary-button" onClick={() => removeItem(item.name)}>
                Remove
              </button>
            </div>
          </li>
        ))}
      </ul>
      <Button variant="outline" onClick={clearBasket}>Clear basket</Button>
    </>
  )
}

export function BasketPanel() {
  const { items, notice } = useBasket()
  const route = useLocation()
  const navigate = useNavigate()
  const [sheetOpen, setSheetOpen] = useState(false)
  const closeSheet = useCallback(() => setSheetOpen(false), [])
  const itemCount = items.reduce((total, item) => total + item.quantity, 0)

  if (route.pathname !== '/menu') return null

  return (
    <aside className="basket-panel" aria-label="Basket">
      {notice ? <p className="basket-notice" role="status">{notice}</p> : null}
      <div className="basket-panel__desktop">
        <h2>Your basket</h2>
        <p>{itemCount} {itemCount === 1 ? 'item' : 'items'}</p>
        {items.length > 0 ? <BasketItemsEditor /> : <p className="basket-empty">Your basket is empty.</p>}
        <Button disabled={items.length === 0} onClick={() => navigate('/compare')}>
          Compare basket
        </Button>
      </div>

      <div className="basket-bottom-bar">
        <div className="basket-bottom-bar__summary">
          <strong>{itemCount} {itemCount === 1 ? 'item' : 'items'} in your basket</strong>
          <span>Items only</span>
        </div>
        <Button disabled={items.length === 0} onClick={() => navigate('/compare')}>
          Compare basket <span aria-hidden="true">→</span>
        </Button>
        {items.length > 0 ? (
          <Button variant="ghost" onClick={() => setSheetOpen(true)}>Edit basket</Button>
        ) : null}
        <p>Item prices only · Delivery and fees are separate</p>
      </div>

      <BottomSheet open={sheetOpen} title="Your basket" onClose={closeSheet}>
        <BasketItemsEditor />
      </BottomSheet>
    </aside>
  )
}

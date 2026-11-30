import { useLocation, useNavigate } from 'react-router-dom'
import { useBasket } from './BasketContext'

export function BasketPanel() {
  const { items, notice, setQuantity, removeItem, clearBasket } = useBasket()
  const route = useLocation()
  const navigate = useNavigate()
  const itemCount = items.reduce((total, item) => total + item.quantity, 0)

  if (route.pathname !== '/menu') return null

  return (
    <aside className="basket-panel" aria-label="Basket">
      <h2>Your basket</h2>
      <p>{itemCount} {itemCount === 1 ? 'item' : 'items'}</p>
      {notice ? <p className="basket-notice" role="status">{notice}</p> : null}
      {items.length > 0 ? (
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
          <button type="button" className="secondary-button" onClick={clearBasket}>Clear basket</button>
        </>
      ) : <p className="basket-empty">Your basket is empty.</p>}
      <button type="button" disabled={items.length === 0} onClick={() => navigate('/compare')}>
        Compare
      </button>
    </aside>
  )
}

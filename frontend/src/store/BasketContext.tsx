import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { useSelection } from './SelectionContext'

export interface BasketItem {
  name: string
  quantity: number
}

interface BasketContextValue {
  items: BasketItem[]
  notice: string | null
  addItem: (name: string) => void
  setQuantity: (name: string, quantity: number) => void
  removeItem: (name: string) => void
  clearBasket: () => void
}

const BasketContext = createContext<BasketContextValue | undefined>(undefined)

export function normalizeBasketName(name: string): string {
  return name.trim().replace(/\s+/g, ' ').toLowerCase()
}

function selectionKey(selection: ReturnType<typeof useSelection>['selection']): string {
  return JSON.stringify([
    selection.country,
    selection.city,
    selection.location,
    selection.restaurantId,
  ])
}

export function BasketProvider({ children }: { children: ReactNode }) {
  const { selection } = useSelection()
  const identity = selectionKey(selection)
  const previousIdentity = useRef(identity)
  const [items, setItems] = useState<BasketItem[]>([])
  const [notice, setNotice] = useState<string | null>(null)

  useEffect(() => {
    if (previousIdentity.current === identity) return
    previousIdentity.current = identity
    if (items.length > 0) {
      setItems([])
      setNotice('Basket cleared because the location changed')
    }
  }, [identity, items.length])

  const addItem = useCallback((name: string) => {
    const displayName = name.trim().replace(/\s+/g, ' ')
    const key = normalizeBasketName(displayName)
    if (!key) return
    setNotice(null)
    setItems((current) => {
      const existing = current.find((item) => normalizeBasketName(item.name) === key)
      if (existing) {
        return current.map((item) => item === existing
          ? { ...item, quantity: Math.min(10, item.quantity + 1) }
          : item)
      }
      return [...current, { name: displayName, quantity: 1 }]
    })
  }, [])

  const setQuantity = useCallback((name: string, quantity: number) => {
    if (!Number.isInteger(quantity) || quantity < 1 || quantity > 10) return
    const key = normalizeBasketName(name)
    setItems((current) => current.map((item) => normalizeBasketName(item.name) === key
      ? { ...item, quantity }
      : item))
  }, [])

  const removeItem = useCallback((name: string) => {
    const key = normalizeBasketName(name)
    setItems((current) => current.filter((item) => normalizeBasketName(item.name) !== key))
  }, [])

  const clearBasket = useCallback(() => {
    setItems([])
    setNotice(null)
  }, [])

  return (
    <BasketContext.Provider value={{ items, notice, addItem, setQuantity, removeItem, clearBasket }}>
      {children}
    </BasketContext.Provider>
  )
}

export function useBasket() {
  const context = useContext(BasketContext)
  if (!context) throw new Error('useBasket must be used inside BasketProvider')
  return context
}

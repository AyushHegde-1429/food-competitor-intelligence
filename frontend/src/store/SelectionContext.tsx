import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'

export interface Selection {
  country: string
  city: string
  location: string
  restaurantId: string
}

export type LocationSelection = Pick<Selection, 'country' | 'city' | 'location'>

interface SelectionContextValue {
  selection: Selection
  selectLocation: (selection: LocationSelection) => void
  selectRestaurant: (restaurantId: string) => void
  resetSelection: () => void
}

const emptySelection: Selection = { country: '', city: '', location: '', restaurantId: '' }

const SelectionContext = createContext<SelectionContextValue | undefined>(undefined)

export function SelectionProvider({ children }: { children: ReactNode }) {
  const [selection, setSelection] = useState<Selection>(emptySelection)

  const selectLocation = useCallback((nextSelection: LocationSelection) => {
    setSelection((current) => ({
      ...nextSelection,
      restaurantId:
        current.country === nextSelection.country
        && current.city === nextSelection.city
        && current.location === nextSelection.location
          ? current.restaurantId
          : '',
    }))
  }, [])

  const selectRestaurant = useCallback((restaurantId: string) => {
    setSelection((current) => ({ ...current, restaurantId }))
  }, [])

  const resetSelection = useCallback(() => {
    setSelection(emptySelection)
  }, [])

  return (
    <SelectionContext.Provider value={{ selection, selectLocation, selectRestaurant, resetSelection }}>
      {children}
    </SelectionContext.Provider>
  )
}

export function useSelection() {
  const context = useContext(SelectionContext)
  if (!context) throw new Error('useSelection must be used inside SelectionProvider')
  return context
}

export function useResetDownstream(resetDownstream: () => void) {
  const { selection } = useSelection()
  useEffect(() => {
    resetDownstream()
  }, [selection.country, selection.city, selection.location, resetDownstream])
}

import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'

export interface Selection {
  country: string
  city: string
  location: string
}

interface SelectionContextValue {
  selection: Selection
  selectLocation: (selection: Selection) => void
  resetSelection: () => void
}

const emptySelection: Selection = { country: '', city: '', location: '' }

const SelectionContext = createContext<SelectionContextValue | undefined>(undefined)

export function SelectionProvider({ children }: { children: ReactNode }) {
  const [selection, setSelection] = useState<Selection>(emptySelection)

  const selectLocation = useCallback((nextSelection: Selection) => {
    setSelection(nextSelection)
  }, [])

  const resetSelection = useCallback(() => {
    setSelection(emptySelection)
  }, [])

  return (
    <SelectionContext.Provider value={{ selection, selectLocation, resetSelection }}>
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

import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import './index.css'
import App from './App.tsx'
import Restaurants from './Restaurants.tsx'
import Menu from './Menu.tsx'
import Compare from './Compare.tsx'
import Breakdown from './Breakdown.tsx'
import { SelectionProvider } from './store/SelectionContext'
import { BasketProvider } from './store/BasketContext'
import { BasketPanel } from './store/BasketPanel'
import DesignPreview from './components/DesignPreview'
import { IndependenceFooter } from './components/IndependenceFooter'
import { SiteHeader } from './components/SiteHeader'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <SelectionProvider>
        <BasketProvider>
          <SiteHeader />
          <Routes>
            <Route path="/" element={<App />} />
            <Route path="/restaurants" element={<Restaurants />} />
            <Route path="/menu" element={<Menu />} />
            <Route path="/compare" element={<Compare />} />
            <Route path="/breakdown" element={<Breakdown />} />
            <Route path="/design-preview" element={<DesignPreview />} />
          </Routes>
          <BasketPanel />
          <IndependenceFooter />
        </BasketProvider>
      </SelectionProvider>
    </BrowserRouter>
  </StrictMode>,
)

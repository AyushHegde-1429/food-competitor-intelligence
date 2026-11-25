import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import './index.css'
import App from './App.tsx'
import Restaurants from './Restaurants.tsx'
import Menu from './Menu.tsx'
import { SelectionProvider } from './store/SelectionContext'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <SelectionProvider>
        <Routes>
          <Route path="/" element={<App />} />
          <Route path="/restaurants" element={<Restaurants />} />
          <Route path="/menu" element={<Menu />} />
        </Routes>
      </SelectionProvider>
    </BrowserRouter>
  </StrictMode>,
)

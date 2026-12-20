import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, MemoryRouter } from 'react-router-dom'
import { DEMO } from './api'
import './index.css'
import App from './App.jsx'
import { DialogProvider, ToastProvider } from './components/ui'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    {DEMO ? (
      <MemoryRouter initialEntries={["/"]}><ToastProvider><DialogProvider><App /></DialogProvider></ToastProvider></MemoryRouter>
    ) : (
      <BrowserRouter><ToastProvider><DialogProvider><App /></DialogProvider></ToastProvider></BrowserRouter>
    )}
  </StrictMode>,
)

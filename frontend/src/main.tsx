import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import './index.css'
import App from './App.tsx'
import { HistoryProvider } from './state/history.tsx'
import { RunsProvider } from './state/runs.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <HistoryProvider>
        <RunsProvider>
          <App />
        </RunsProvider>
      </HistoryProvider>
    </BrowserRouter>
  </StrictMode>,
)

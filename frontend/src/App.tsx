import { useState } from 'react'
import { Dashboard } from './pages/Dashboard'
import { Inventory } from './pages/Inventory'
import { Orders } from './pages/Orders'
import { Products } from './pages/Products'

const PAGES = { Dashboard, Inventory, Orders, Products } as const
type PageName = keyof typeof PAGES

export default function App() {
  const [page, setPage] = useState<PageName>('Dashboard')
  const Page = PAGES[page]
  return (
    <div className="app">
      <header>
        <h1>StockPilot</h1>
        <nav className="tabs">
          {(Object.keys(PAGES) as PageName[]).map(p => (
            <button key={p} className={p === page ? 'active' : ''} onClick={() => setPage(p)}>{p}</button>
          ))}
        </nav>
      </header>
      <main><Page /></main>
    </div>
  )
}

import { api } from '../api'
import { inr, useLoad, when } from '../hooks'

export function Dashboard() {
  const summary = useLoad(api.summary)
  const low = useLoad(api.lowStock)
  const recent = useLoad(() => api.movements(10))

  const s = summary.data
  return (
    <section>
      <h2>Overview</h2>
      {summary.error && <p className="error">{summary.error}</p>}
      {s && (
        <div className="cards">
          <Stat label="Products" value={s.product_count} />
          <Stat label="Warehouses" value={s.warehouse_count} />
          <Stat label="Units in stock" value={s.total_units.toLocaleString('en-IN')} />
          <Stat label="Inventory value" value={inr(s.inventory_value)} />
          <Stat label="Low-stock rows" value={s.low_stock_count} warn={s.low_stock_count > 0} />
          <Stat label="Open orders" value={s.orders_by_status.CONFIRMED} />
          <Stat label="Shipped orders" value={s.orders_by_status.SHIPPED} />
          <Stat label="Order revenue" value={inr(s.revenue_confirmed_and_shipped)} hint="confirmed + shipped" />
        </div>
      )}

      <div className="grid2">
        <div className="panel">
          <h3>Low-stock alerts</h3>
          {low.data?.length === 0 && <p className="muted">Nothing at or below its reorder level.</p>}
          {!!low.data?.length && (
            <table>
              <thead><tr><th>SKU</th><th>Warehouse</th><th className="num">Qty</th><th className="num">Reorder at</th></tr></thead>
              <tbody>
                {low.data.map(r => (
                  <tr key={`${r.product_id}-${r.warehouse_id}`}>
                    <td title={r.product_name}>{r.sku}</td>
                    <td>{r.warehouse_code}</td>
                    <td className={`num ${r.quantity === 0 ? 'bad' : 'warn'}`}>{r.quantity}</td>
                    <td className="num">{r.reorder_level}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
        <div className="panel">
          <h3>Recent stock movements</h3>
          <table>
            <thead><tr><th>When</th><th>SKU</th><th>WH</th><th>Reason</th><th className="num">Change</th></tr></thead>
            <tbody>
              {recent.data?.map(m => (
                <tr key={m.id}>
                  <td className="muted">{when(m.created_at)}</td>
                  <td>{m.sku}</td>
                  <td>{m.warehouse_code}</td>
                  <td><span className={`tag ${m.reason}`}>{m.reason}</span></td>
                  <td className={`num ${m.change < 0 ? 'bad' : 'good'}`}>{m.change > 0 ? `+${m.change}` : m.change}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  )
}

function Stat({ label, value, warn, hint }: { label: string; value: string | number; warn?: boolean; hint?: string }) {
  return (
    <div className={`card ${warn ? 'warn-card' : ''}`}>
      <div className="card-label">{label}</div>
      <div className="card-value">{value}</div>
      {hint && <div className="muted small">{hint}</div>}
    </div>
  )
}

import { useState, type FormEvent } from 'react'
import { api } from '../api'
import { Notice, type NoticeState } from '../components/Notice'
import { inr, useLoad, when } from '../hooks'
import type { OrderStatus } from '../types'

interface Line { productId: string; quantity: string }

export function Orders() {
  const [statusFilter, setStatusFilter] = useState<OrderStatus | ''>('')
  const orders = useLoad(() => api.orders(statusFilter || undefined), [statusFilter])
  const warehouses = useLoad(api.warehouses)
  const products = useLoad(() => api.products())
  const [notice, setNotice] = useState<NoticeState>(null)

  const [customer, setCustomer] = useState('')
  const [warehouseId, setWarehouseId] = useState('')
  const [lines, setLines] = useState<Line[]>([{ productId: '', quantity: '1' }])
  // One key per draft order: if the request is retried (double click, flaky network)
  // the backend returns the same order instead of creating a second one.
  const [idemKey, setIdemKey] = useState(() => crypto.randomUUID())
  const [submitting, setSubmitting] = useState(false)

  const setLine = (i: number, patch: Partial<Line>) => setLines(ls => ls.map((l, j) => (j === i ? { ...l, ...patch } : l)))

  async function submit(e: FormEvent) {
    e.preventDefault()
    setSubmitting(true)
    try {
      const o = await api.createOrder({
        customer_name: customer,
        warehouse_id: Number(warehouseId),
        items: lines.map(l => ({ product_id: Number(l.productId), quantity: Number(l.quantity) })),
      }, idemKey)
      setNotice({ kind: 'ok', text: `Order #${o.id} confirmed · ${inr(o.total_amount)}` })
      setCustomer('')
      setLines([{ productId: '', quantity: '1' }])
      setIdemKey(crypto.randomUUID())
      void orders.reload()
    } catch (err) {
      setNotice({ kind: 'error', text: (err as Error).message })
    } finally {
      setSubmitting(false)
    }
  }

  async function act(id: number, action: 'ship' | 'cancel') {
    try {
      await (action === 'ship' ? api.shipOrder(id) : api.cancelOrder(id))
      setNotice({ kind: 'ok', text: `Order #${id} ${action === 'ship' ? 'shipped' : 'cancelled, stock returned'}` })
      void orders.reload()
    } catch (err) {
      setNotice({ kind: 'error', text: (err as Error).message })
    }
  }

  return (
    <section>
      <h2>Orders</h2>
      <Notice notice={notice} onClose={() => setNotice(null)} />

      <form className="panel" onSubmit={submit}>
        <h3>New order</h3>
        <div className="row">
          <input required placeholder="Customer name" value={customer} onChange={e => setCustomer(e.target.value)} />
          <select required value={warehouseId} onChange={e => setWarehouseId(e.target.value)} aria-label="Fulfil from warehouse">
            <option value="">Fulfil from…</option>
            {warehouses.data?.map(w => <option key={w.id} value={w.id}>{w.code} · {w.name}</option>)}
          </select>
        </div>
        {lines.map((l, i) => (
          <div className="row" key={i}>
            <select required value={l.productId} onChange={e => setLine(i, { productId: e.target.value })} aria-label={`Product ${i + 1}`}>
              <option value="">Product…</option>
              {products.data?.map(p => <option key={p.id} value={p.id}>{p.sku} · {p.name} ({inr(p.unit_price)})</option>)}
            </select>
            <input required type="number" min="1" value={l.quantity} onChange={e => setLine(i, { quantity: e.target.value })}
              aria-label={`Quantity ${i + 1}`} className="qty" />
            {lines.length > 1 && <button type="button" className="link" onClick={() => setLines(ls => ls.filter((_, j) => j !== i))}>remove</button>}
          </div>
        ))}
        <div className="row">
          <button type="button" className="secondary" onClick={() => setLines(ls => [...ls, { productId: '', quantity: '1' }])}>+ Add line</button>
          <button type="submit" disabled={submitting}>{submitting ? 'Placing…' : 'Place order'}</button>
        </div>
      </form>

      <div className="panel">
        <div className="row">
          <select value={statusFilter} onChange={e => setStatusFilter(e.target.value as OrderStatus | '')} aria-label="Filter by status">
            <option value="">All statuses</option>
            <option value="CONFIRMED">Confirmed</option>
            <option value="SHIPPED">Shipped</option>
            <option value="CANCELLED">Cancelled</option>
          </select>
        </div>
        {orders.error && <p className="error">{orders.error}</p>}
        <table>
          <thead><tr><th>#</th><th>Customer</th><th>WH</th><th>Items</th><th className="num">Total</th><th>Status</th><th>Placed</th><th></th></tr></thead>
          <tbody>
            {orders.data?.map(o => (
              <tr key={o.id}>
                <td>{o.id}</td>
                <td>{o.customer_name}</td>
                <td>{o.warehouse_code}</td>
                <td className="small">{o.items.map(i => `${i.sku}×${i.quantity}`).join(', ')}</td>
                <td className="num">{inr(o.total_amount)}</td>
                <td><span className={`tag ${o.status}`}>{o.status}</span></td>
                <td className="muted small">{when(o.created_at)}</td>
                <td className="actions">
                  {o.status === 'CONFIRMED' && <>
                    <button className="secondary" onClick={() => act(o.id, 'ship')}>Ship</button>
                    <button className="danger" onClick={() => act(o.id, 'cancel')}>Cancel</button>
                  </>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

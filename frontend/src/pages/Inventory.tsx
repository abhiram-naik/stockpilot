import { useState, type FormEvent } from 'react'
import { api } from '../api'
import { Notice, type NoticeState } from '../components/Notice'
import { useLoad } from '../hooks'

type Mode = 'receive' | 'adjust' | 'transfer'

export function Inventory() {
  const [warehouseFilter, setWarehouseFilter] = useState<number | undefined>()
  const [lowOnly, setLowOnly] = useState(false)
  const stock = useLoad(() => api.stock({ warehouse_id: warehouseFilter, low_only: lowOnly || undefined }),
    [warehouseFilter, lowOnly])
  const warehouses = useLoad(api.warehouses)
  const products = useLoad(() => api.products())
  const [notice, setNotice] = useState<NoticeState>(null)

  const [mode, setMode] = useState<Mode>('receive')
  const [productId, setProductId] = useState('')
  const [warehouseId, setWarehouseId] = useState('')
  const [toWarehouseId, setToWarehouseId] = useState('')
  const [qty, setQty] = useState('')
  const [reference, setReference] = useState('')

  async function submit(e: FormEvent) {
    e.preventDefault()
    const pid = Number(productId), wid = Number(warehouseId), n = Number(qty)
    try {
      if (mode === 'receive') await api.receive({ product_id: pid, warehouse_id: wid, quantity: n, reference })
      else if (mode === 'adjust') await api.adjust({ product_id: pid, warehouse_id: wid, change: n, reference })
      else await api.transfer({ product_id: pid, from_warehouse_id: wid, to_warehouse_id: Number(toWarehouseId), quantity: n })
      setNotice({ kind: 'ok', text: `${mode[0].toUpperCase()}${mode.slice(1)} recorded` })
      setQty('')
      setReference('')
      void stock.reload()
    } catch (err) {
      setNotice({ kind: 'error', text: (err as Error).message })
    }
  }

  return (
    <section>
      <h2>Inventory</h2>
      <Notice notice={notice} onClose={() => setNotice(null)} />

      <form className="panel" onSubmit={submit}>
        <div className="tabs small-tabs">
          {(['receive', 'adjust', 'transfer'] as Mode[]).map(m => (
            <button type="button" key={m} className={mode === m ? 'active' : ''} onClick={() => setMode(m)}>{m}</button>
          ))}
        </div>
        <div className="row">
          <select required value={productId} onChange={e => setProductId(e.target.value)} aria-label="Product">
            <option value="">Product…</option>
            {products.data?.map(p => <option key={p.id} value={p.id}>{p.sku} · {p.name}</option>)}
          </select>
          <select required value={warehouseId} onChange={e => setWarehouseId(e.target.value)} aria-label="Warehouse">
            <option value="">{mode === 'transfer' ? 'From warehouse…' : 'Warehouse…'}</option>
            {warehouses.data?.map(w => <option key={w.id} value={w.id}>{w.code}</option>)}
          </select>
          {mode === 'transfer' && (
            <select required value={toWarehouseId} onChange={e => setToWarehouseId(e.target.value)} aria-label="To warehouse">
              <option value="">To warehouse…</option>
              {warehouses.data?.filter(w => String(w.id) !== warehouseId)
                .map(w => <option key={w.id} value={w.id}>{w.code}</option>)}
            </select>
          )}
          <input required type="number" placeholder={mode === 'adjust' ? 'Change (e.g. -3)' : 'Quantity'}
            min={mode === 'adjust' ? undefined : 1} value={qty} onChange={e => setQty(e.target.value)} />
          {mode !== 'transfer' && (
            <input required={mode === 'adjust'} placeholder={mode === 'adjust' ? 'Reason (required)' : 'Reference (PO #)'}
              value={reference} onChange={e => setReference(e.target.value)} />
          )}
          <button type="submit">Submit</button>
        </div>
      </form>

      <div className="panel">
        <div className="row">
          <select value={warehouseFilter ?? ''} onChange={e => setWarehouseFilter(e.target.value ? Number(e.target.value) : undefined)}
            aria-label="Filter by warehouse">
            <option value="">All warehouses</option>
            {warehouses.data?.map(w => <option key={w.id} value={w.id}>{w.code} · {w.name}</option>)}
          </select>
          <label className="check"><input type="checkbox" checked={lowOnly} onChange={e => setLowOnly(e.target.checked)} /> Low stock only</label>
        </div>
        {stock.error && <p className="error">{stock.error}</p>}
        <table>
          <thead><tr><th>SKU</th><th>Product</th><th>Warehouse</th><th className="num">Qty</th><th className="num">Reorder at</th><th>Status</th></tr></thead>
          <tbody>
            {stock.data?.map(r => (
              <tr key={`${r.product_id}-${r.warehouse_id}`}>
                <td>{r.sku}</td>
                <td>{r.product_name}</td>
                <td>{r.warehouse_code}</td>
                <td className="num">{r.quantity}</td>
                <td className="num">{r.reorder_level}</td>
                <td>{r.quantity === 0 ? <span className="tag out">OUT</span> : r.is_low ? <span className="tag low">LOW</span> : <span className="tag okay">OK</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

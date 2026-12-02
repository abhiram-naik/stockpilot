import { useState, type FormEvent } from 'react'
import { api } from '../api'
import { Notice, type NoticeState } from '../components/Notice'
import { inr, useLoad } from '../hooks'

export function Products() {
  const [q, setQ] = useState('')
  const products = useLoad(() => api.products(q), [q])
  const [notice, setNotice] = useState<NoticeState>(null)
  const [form, setForm] = useState({ sku: '', name: '', unit_price: '', reorder_level: '10' })

  async function submit(e: FormEvent) {
    e.preventDefault()
    try {
      const p = await api.createProduct({ ...form, reorder_level: Number(form.reorder_level) })
      setNotice({ kind: 'ok', text: `Created ${p.sku}` })
      setForm({ sku: '', name: '', unit_price: '', reorder_level: '10' })
      void products.reload()
    } catch (err) {
      setNotice({ kind: 'error', text: (err as Error).message })
    }
  }

  return (
    <section>
      <h2>Products</h2>
      <Notice notice={notice} onClose={() => setNotice(null)} />
      <form className="panel row" onSubmit={submit}>
        <input required placeholder="SKU" value={form.sku} onChange={e => setForm({ ...form, sku: e.target.value })} />
        <input required placeholder="Name" value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} />
        <input required type="number" min="0" step="0.01" placeholder="Unit price" value={form.unit_price}
          onChange={e => setForm({ ...form, unit_price: e.target.value })} />
        <input required type="number" min="0" placeholder="Reorder level" title="Reorder level" value={form.reorder_level}
          onChange={e => setForm({ ...form, reorder_level: e.target.value })} />
        <button type="submit">Add product</button>
      </form>

      <div className="panel">
        <input className="search" placeholder="Search SKU or name…" value={q} onChange={e => setQ(e.target.value)} />
        {products.error && <p className="error">{products.error}</p>}
        <table>
          <thead><tr><th>SKU</th><th>Name</th><th className="num">Price</th><th className="num">Reorder at</th><th className="num">Total stock</th></tr></thead>
          <tbody>
            {products.data?.map(p => (
              <tr key={p.id}>
                <td>{p.sku}</td>
                <td>{p.name}</td>
                <td className="num">{inr(p.unit_price)}</td>
                <td className="num">{p.reorder_level}</td>
                <td className="num">{p.total_quantity}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

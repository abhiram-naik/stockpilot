import type { DashboardSummary, Movement, Order, OrderStatus, Product, StockLevel, Warehouse } from './types'

/** Error thrown for any non-2xx response; `body` holds the backend's JSON (e.g. shortages). */
export class ApiError extends Error {
  status: number
  body: Record<string, unknown>
  constructor(status: number, body: Record<string, unknown>) {
    super(ApiError.describe(body) ?? `Request failed (${status})`)
    this.status = status
    this.body = body
  }

  static describe(body: Record<string, unknown>): string | undefined {
    const detail = body.detail
    if (typeof detail === 'string') {
      const shortages = body.shortages as { sku: string; available: number; requested: number }[] | undefined
      if (shortages?.length) {
        return `${detail}: ` + shortages.map(s => `${s.sku} (have ${s.available}, need ${s.requested})`).join(', ')
      }
      return detail
    }
    // FastAPI validation errors: [{loc, msg}, ...]
    if (Array.isArray(detail)) {
      return detail.map((d: { loc?: unknown[]; msg?: string }) => `${(d.loc ?? []).slice(1).join('.')}: ${d.msg}`).join('; ')
    }
    return undefined
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
  })
  const body = res.status === 204 ? {} : await res.json().catch(() => ({}))
  if (!res.ok) throw new ApiError(res.status, body)
  return body as T
}

const post = <T>(path: string, data?: unknown, headers?: Record<string, string>) =>
  request<T>(path, { method: 'POST', body: data === undefined ? undefined : JSON.stringify(data), headers })

function qs(params: Record<string, string | number | boolean | undefined>): string {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== '') p.set(k, String(v))
  const s = p.toString()
  return s ? `?${s}` : ''
}

export const api = {
  summary: () => request<DashboardSummary>('/dashboard/summary'),

  products: (q?: string) => request<Product[]>(`/products${qs({ q, limit: 200 })}`),
  createProduct: (data: { sku: string; name: string; unit_price: string; reorder_level: number; description?: string }) =>
    post<Product>('/products', data),
  updateProduct: (id: number, data: Partial<{ name: string; unit_price: string; reorder_level: number }>) =>
    request<Product>(`/products/${id}`, { method: 'PATCH', body: JSON.stringify(data) }),

  warehouses: () => request<Warehouse[]>('/warehouses'),
  createWarehouse: (data: { code: string; name: string; location?: string }) => post<Warehouse>('/warehouses', data),

  stock: (params: { warehouse_id?: number; low_only?: boolean } = {}) =>
    request<StockLevel[]>(`/inventory${qs(params)}`),
  lowStock: () => request<StockLevel[]>('/inventory/low-stock'),
  movements: (limit = 50) => request<Movement[]>(`/inventory/movements${qs({ limit })}`),
  receive: (data: { product_id: number; warehouse_id: number; quantity: number; reference?: string }) =>
    post<StockLevel>('/inventory/receive', data),
  adjust: (data: { product_id: number; warehouse_id: number; change: number; reference: string }) =>
    post<StockLevel>('/inventory/adjust', data),
  transfer: (data: { product_id: number; from_warehouse_id: number; to_warehouse_id: number; quantity: number }) =>
    post<StockLevel[]>('/inventory/transfer', data),

  orders: (status?: OrderStatus) => request<Order[]>(`/orders${qs({ status, limit: 100 })}`),
  createOrder: (data: { customer_name: string; warehouse_id: number; items: { product_id: number; quantity: number }[] },
    idempotencyKey: string) => post<Order>('/orders', data, { 'Idempotency-Key': idempotencyKey }),
  cancelOrder: (id: number) => post<Order>(`/orders/${id}/cancel`),
  shipOrder: (id: number) => post<Order>(`/orders/${id}/ship`),
}

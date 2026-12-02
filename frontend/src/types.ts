// Mirrors the backend's Pydantic response models (backend/app/schemas.py).
// Decimal fields arrive as strings to avoid floating-point rounding.

export interface Product {
  id: number
  sku: string
  name: string
  description: string
  unit_price: string
  reorder_level: number
  created_at: string
  total_quantity: number
}

export interface Warehouse {
  id: number
  code: string
  name: string
  location: string
}

export interface StockLevel {
  product_id: number
  sku: string
  product_name: string
  warehouse_id: number
  warehouse_code: string
  quantity: number
  reorder_level: number
  is_low: boolean
}

export type MovementReason =
  | 'RECEIPT' | 'ADJUSTMENT' | 'ORDER' | 'CANCELLATION' | 'TRANSFER_OUT' | 'TRANSFER_IN'

export interface Movement {
  id: number
  product_id: number
  sku: string
  warehouse_id: number
  warehouse_code: string
  change: number
  reason: MovementReason
  reference: string
  created_at: string
}

export type OrderStatus = 'CONFIRMED' | 'SHIPPED' | 'CANCELLED'

export interface OrderItem {
  product_id: number
  sku: string
  product_name: string
  quantity: number
  unit_price: string
  line_total: string
}

export interface Order {
  id: number
  customer_name: string
  warehouse_id: number
  warehouse_code: string
  status: OrderStatus
  total_amount: string
  created_at: string
  items: OrderItem[]
}

export interface DashboardSummary {
  product_count: number
  warehouse_count: number
  total_units: number
  inventory_value: string
  low_stock_count: number
  orders_by_status: Record<OrderStatus, number>
  revenue_confirmed_and_shipped: string
}

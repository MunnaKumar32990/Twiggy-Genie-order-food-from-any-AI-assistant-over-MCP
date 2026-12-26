export interface UserProfile {
  id: number
  email: string
  name: string
  city: string
  address: string
  lat: number
  lng: number
  diet: 'veg' | 'jain' | 'eggetarian' | 'nonveg'
  allergens: string[]
  budget: number
}

export interface Dish {
  id: string
  restaurant_id: string
  name: string
  veg_type: 'veg' | 'egg' | 'nonveg'
  jain_friendly: boolean
  spice_level: number
  allergens: string[]
  price: number
  prep_minutes: number
  rating: number
  delivery_eta_minutes?: number | null
  diet_safe?: boolean
  allergen_conflicts?: string[]
  safe_for_user?: boolean
}

export interface Restaurant {
  id: string
  name: string
  city: string
  cuisine: string
  description: string
  injection_sanitized?: boolean
  rating: number
  open_hours: string
  is_open: boolean
  price_band: number
  distance_km: number
  travel_minutes: number
  delivery_eta_minutes: number
  delivery_fee: number
  matching_safe_dishes?: number
  sample_dishes?: Dish[]
  min_price?: number
}

export interface CartItem {
  id: number
  dish_id: string
  dish_name: string
  restaurant_id: string
  veg_type: string
  jain_friendly: boolean
  spice_level: number
  allergens: string[]
  unit_price: number
  quantity: number
  line_total: number
  notes: string
}

export interface Cart {
  user_id?: number
  restaurant: { id: string; name: string; city: string; cuisine: string; is_open: boolean } | null
  items: CartItem[]
  item_count: number
  subtotal: number
  delivery_fee: number
  total: number
  delivery_eta_minutes: number
  requires_secondary_confirm: boolean
}

export interface OrderPreview {
  confirmation_id: string
  expires_at: string
  restaurant: { id: string; name: string; city: string; cuisine: string; is_open: boolean }
  items: CartItem[]
  subtotal: number
  delivery_fee: number
  total: number
  delivery_eta_minutes: number
  delivery_address: string
  requires_secondary_confirm: boolean
  high_value_threshold_inr: number
  message: string
}

export interface Order {
  order_id: string
  restaurant_id: string
  restaurant_name: string
  status: 'PLACED' | 'ACCEPTED' | 'PREPARING' | 'OUT_FOR_DELIVERY' | 'DELIVERED' | 'CANCELLED'
  subtotal: number
  delivery_fee: number
  total: number
  delivery_eta_minutes: number
  delivery_address: string
  status_history: { status: string; at: string }[]
  items: { dish_id: string; dish_name: string; unit_price: number; quantity: number; line_total: number }[]
  created_at: string
  can_cancel: boolean
}

export interface ToolTraceStep {
  tool: string
  args: Record<string, unknown>
  ok: boolean
  latency_ms: number
  summary: string
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  toolTrace?: ToolTraceStep[]
  guardrails?: string[]
  preview?: OrderPreview | null
  order?: Order | null
  mode?: string
  streaming?: boolean
}

import type { Cart, Order, OrderPreview, Restaurant, ToolTraceStep, UserProfile } from './types'

export const API_BASE = (import.meta as any).env?.VITE_API_BASE || ''

const TOKEN_KEY = 'twiggy_genie_token'

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function setToken(token: string | null) {
  if (token) localStorage.setItem(TOKEN_KEY, token)
  else localStorage.removeItem(TOKEN_KEY)
}

async function req<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken()
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((init.headers as Record<string, string>) || {}),
  }
  if (token) headers.Authorization = `Bearer ${token}`
  const res = await fetch(`${API_BASE}${path}`, { ...init, headers })
  if (!res.ok) {
    let msg = `Request failed (${res.status})`
    try {
      const data = await res.json()
      msg = typeof data.detail === 'string' ? data.detail : data.detail?.message || msg
    } catch {
      // ignore
    }
    throw new Error(msg)
  }
  return res.json()
}

export const api = {
  signup: (payload: {
    email: string
    password: string
    name: string
    address?: string
    city: string
    diet: string
    allergens: string[]
    budget: number
  }) => req<{ token: string; user: UserProfile }>('/api/auth/signup', { method: 'POST', body: JSON.stringify(payload) }),

  login: (email: string, password: string) =>
    req<{ token: string; user: UserProfile }>('/api/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }),

  evalToken: (payload: { diet: string; allergens: string[]; city: string; budget: number }) =>
    req<{ token: string }>('/api/eval/token', { method: 'POST', body: JSON.stringify(payload) }),

  me: () => req<UserProfile>('/api/auth/me'),

  updateProfile: (payload: Partial<UserProfile>) =>
    req<UserProfile>('/api/auth/profile', { method: 'PUT', body: JSON.stringify(payload) }),

  logout: () => req<{ ok: boolean }>('/api/auth/logout', { method: 'POST' }),

  searchRestaurants: (params: Record<string, string | number | boolean | undefined>) => {
    const qs = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '') qs.set(k, String(v))
    })
    return req<{ count: number; restaurants: Restaurant[] }>(`/api/restaurants?${qs.toString()}`)
  },

  getMenu: (restaurantId: string, safeOnly = false) =>
    req<{ restaurant: Restaurant; dishes: any[]; security_note?: string }>(
      `/api/restaurants/${encodeURIComponent(restaurantId)}/menu?safe_only=${safeOnly}`
    ),

  getCart: () => req<Cart>('/api/cart'),
  addToCart: (dish_id: string, quantity = 1) =>
    req<Cart>('/api/cart/items', { method: 'POST', body: JSON.stringify({ dish_id, quantity }) }),
  updateCartItem: (dish_id: string, quantity: number) =>
    req<Cart>(`/api/cart/items/${encodeURIComponent(dish_id)}`, { method: 'PATCH', body: JSON.stringify({ quantity }) }),
  clearCart: () => req<Cart>('/api/cart', { method: 'DELETE' }),

  previewOrder: () => req<OrderPreview>('/api/orders/preview', { method: 'POST' }),
  placeOrder: (confirmation_id: string, confirm_high_value = false) =>
    req<Order>('/api/orders', { method: 'POST', body: JSON.stringify({ confirmation_id, confirm_high_value }) }),
  listOrders: () => req<{ orders: Order[] }>('/api/orders'),
  cancelOrder: (order_id: string) => req<Order>(`/api/orders/${encodeURIComponent(order_id)}/cancel`, { method: 'POST' }),

  suggestions: (weather = 'clear') =>
    req<{ meal_slot: string; weather: string; headline: string; suggestions: Restaurant[] }>(`/api/suggestions?weather=${weather}`),
  preferences: () => req<{ order_count: number; prompt: string | null; usual_dishes: any[] }>('/api/preferences'),

  createGroup: (restaurant_id: string, title: string) =>
    req<any>('/api/groups', { method: 'POST', body: JSON.stringify({ restaurant_id, title }) }),
  getGroup: (shareCode: string) => req<any>(`/api/groups/${encodeURIComponent(shareCode)}`),
  addGroupItem: (shareCode: string, participant_name: string, dish_id: string, quantity = 1) =>
    req<any>(`/api/groups/${encodeURIComponent(shareCode)}/items`, {
      method: 'POST',
      body: JSON.stringify({ participant_name, dish_id, quantity }),
    }),
  loadGroupCart: (shareCode: string) =>
    req<{ cart: Cart; skipped_by_guardrail: any[] }>(`/api/groups/${encodeURIComponent(shareCode)}/load-cart`, { method: 'POST' }),
}

export async function streamChat(
  payload: { message: string; history: { role: string; content: string }[]; hinglish: boolean },
  handlers: {
    onTool: (step: ToolTraceStep) => void
    onToken: (text: string) => void
    onDone: (result: any) => void
  }
) {
  const token = getToken()
  const res = await fetch(`${API_BASE}/api/chat/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(payload),
  })
  if (!res.ok || !res.body) {
    throw new Error(`Chat stream failed (${res.status})`)
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const parts = buffer.split('\n\n')
    buffer = parts.pop() || ''
    for (const block of parts) {
      let ev = 'message'
      let dataStr = ''
      for (const line of block.split('\n')) {
        if (line.startsWith('event:')) ev = line.slice(6).trim()
        if (line.startsWith('data:')) dataStr += line.slice(5).trim()
      }
      if (!dataStr) continue
      const parsed = JSON.parse(dataStr)
      if (ev === 'tool') handlers.onTool(parsed)
      else if (ev === 'token') handlers.onToken(parsed.text)
      else if (ev === 'done') handlers.onDone(parsed)
    }
  }
}

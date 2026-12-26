import { useEffect } from 'react'
import { Bike } from 'lucide-react'
import { API_BASE, api, getToken } from '../api'
import type { Order } from '../types'

const STAGES = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED']

export function OrdersPanel({ orders, onOrdersUpdate }: { orders: Order[]; onOrdersUpdate: React.Dispatch<React.SetStateAction<Order[]>> }) {
  useEffect(() => {
    const token = getToken()
    if (!token) return
    const controller = new AbortController()
    const { signal } = controller
    async function watch(id: string) {
      while (!signal.aborted) {
        try {
          const res = await fetch(`${API_BASE}/api/orders/${id}/stream`, {
            headers: { Authorization: 'Bearer ' + token }, signal,
          })
          if (res.status === 401 || res.status === 404) return
          if (!res.ok || !res.body) throw new Error('Status stream unavailable')
          const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
          let buffer = ''
          while (!signal.aborted) {
            const { value, done } = await reader.read()
            if (done) break
            const events = (buffer + value).split('\n\n')
            buffer = events.pop() || ''
            for (const event of events) {
              const line = event.split('\n').find(l => l.startsWith('data:'))
              if (!line || signal.aborted) continue
              const updated: Order = JSON.parse(line.slice(5))
              onOrdersUpdate(prev => prev.map(o => o.order_id === id ? updated : o))
              if (['DELIVERED', 'CANCELLED'].includes(updated.status)) return
            }
          }
        } catch {
          if (signal.aborted) return
        }
        await new Promise(resolve => setTimeout(resolve, 3000))
      }
    }
    for (const o of orders) if (!['DELIVERED', 'CANCELLED'].includes(o.status)) void watch(o.order_id)
    return () => controller.abort()
  }, [orders.map((o) => `${o.order_id}:${o.status}`).join('|')])

  if (orders.length === 0) {
    return (
      <div className="card">
        <h3><Bike size={20} color="var(--accent)"/> Order tracking</h3>
        <p>Follow your order here from the kitchen to your door.</p>
      </div>
    )
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      {orders.map((o) => {
        const idx = STAGES.indexOf(o.status)
        return (
          <div key={o.order_id} className="card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div>
                <div style={{ fontWeight: 700, fontSize: 14 }}>{o.order_id}</div>
                <div style={{ fontSize: 12, color: 'var(--muted)' }}>{o.restaurant_name} · ₹{o.total}</div>
              </div>
              <span className={`chip ${o.status === 'CANCELLED' ? 'danger' : o.status === 'DELIVERED' ? 'safe' : 'accent'}`}>
                {o.status}
              </span>
            </div>

            {o.status !== 'CANCELLED' && (
              <div className="timeline">
                {STAGES.map((st, i) => (
                  <span key={st} className={`stage ${i < idx ? 'done' : i === idx ? 'current' : ''}`}>
                    {st.replace(/_/g, ' ')}
                  </span>
                ))}
              </div>
            )}

            {o.can_cancel && (
              <button
                className="btn btn-danger"
                style={{ marginTop: 10, padding: '5px 10px', fontSize: 12 }}
                onClick={async () => {
                  const updated = await api.cancelOrder(o.order_id)
                  onOrdersUpdate(orders.map((x) => (x.order_id === updated.order_id ? updated : x)))
                }}
              >
                Cancel Order
              </button>
            )}
          </div>
        )
      })}
    </div>
  )
}

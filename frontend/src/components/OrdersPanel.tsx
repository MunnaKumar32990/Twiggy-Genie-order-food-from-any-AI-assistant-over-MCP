import { useEffect } from 'react'
import { API_BASE, api, getToken } from '../api'
import type { Order } from '../types'

const STAGES = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED']

export function OrdersPanel({ orders, onOrdersUpdate }: { orders: Order[]; onOrdersUpdate: (o: Order[]) => void }) {
  useEffect(() => {
    const token = getToken()
    if (!token) return
    const active = orders.find((o) => o.status !== 'DELIVERED' && o.status !== 'CANCELLED')
    if (!active) return

    const es = new EventSource(`${API_BASE}/api/orders/${active.order_id}/stream?token=${encodeURIComponent(token)}`)
    es.addEventListener('status', (ev: any) => {
      try {
        const updated: Order = JSON.parse(ev.data)
        onOrdersUpdate(orders.map((o) => (o.order_id === updated.order_id ? updated : o)))
      } catch {
        // ignore
      }
    })
    return () => es.close()
  }, [orders.map((o) => `${o.order_id}:${o.status}`).join('|')])

  if (orders.length === 0) {
    return (
      <div className="card">
        <h3>Live Orders</h3>
        <div style={{ fontSize: 13, color: 'var(--muted)' }}>No orders yet. Live SSE tracking appears here once you place one.</div>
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

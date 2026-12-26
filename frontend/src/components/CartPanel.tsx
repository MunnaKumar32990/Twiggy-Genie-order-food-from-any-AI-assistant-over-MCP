import { useEffect, useState } from 'react'
import { ShoppingBag, ShieldAlert, Trash2 } from 'lucide-react'
import { api } from '../api'
import type { Cart, Order, OrderPreview } from '../types'

interface Props {
  cart: Cart
  onCartChange: (c: Cart) => void
  onOrderPlaced: (o: Order) => void
  onOpenGroup: () => void
}

export function CartPanel({ cart, onCartChange, onOrderPlaced, onOpenGroup }: Props) {
  const [preview, setPreview] = useState<OrderPreview | null>(null)
  const [confirmHighValue, setConfirmHighValue] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    setPreview(null)
    setConfirmHighValue(false)
  }, [cart])

  const updateQty = async (dishId: string, qty: number) => {
    setError('')
    try {
      const updated = await api.updateCartItem(dishId, qty)
      onCartChange(updated)
      setPreview(null)
      setConfirmHighValue(false)
    } catch (err: any) {
      setError(err.message)
    }
  }

  const doPreview = async () => {
    setBusy(true)
    setError('')
    try {
      const p = await api.previewOrder()
      setPreview(p)
      setConfirmHighValue(false)
    } catch (err: any) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const doPlace = async () => {
    if (!preview) return
    setBusy(true)
    setError('')
    try {
      const o = await api.placeOrder(preview.confirmation_id, confirmHighValue)
      onOrderPlaced(o)
      setPreview(null)
      setConfirmHighValue(false)
      const fresh = await api.getCart()
      onCartChange(fresh)
    } catch (err: any) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="card">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
        <h3 style={{ display: 'flex', alignItems: 'center', gap: 7, margin: 0 }}>
          <ShoppingBag size={17} color="var(--accent)" /> Live Cart
        </h3>
        {cart.items.length > 0 && (
          <button className="btn btn-ghost" style={{ padding: '4px 8px', fontSize: 11 }} onClick={() => api.clearCart().then(onCartChange)}>
            <Trash2 size={12} /> Clear
          </button>
        )}
      </div>

      {cart.restaurant && (
        <div style={{ fontSize: 12, color: 'var(--muted)', marginBottom: 8 }}>
          From <strong style={{ color: 'var(--text)' }}>{cart.restaurant.name}</strong> · ETA {cart.delivery_eta_minutes} min
        </div>
      )}

      {cart.items.length === 0 ? (
        <div style={{ fontSize: 13, color: 'var(--muted)', padding: '14px 0' }}>
          Your cart is empty. Ask Genie or add dishes from Explore.
        </div>
      ) : (
        <>
          {cart.items.map((it) => (
            <div key={it.dish_id} className="cart-item">
              <div>
                <div style={{ fontWeight: 600 }}>{it.dish_name}</div>
                <div style={{ fontSize: 11, color: 'var(--muted)' }}>
                  ₹{it.unit_price} · {it.veg_type} {it.jain_friendly ? '· jain' : ''}
                </div>
              </div>
              <div className="qty-box">
                <button className="qty-btn" onClick={() => updateQty(it.dish_id, it.quantity - 1)}>-</button>
                <span style={{ minWidth: 16, textAlign: 'center', fontWeight: 600 }}>{it.quantity}</span>
                <button className="qty-btn" onClick={() => updateQty(it.dish_id, it.quantity + 1)}>+</button>
              </div>
            </div>
          ))}

          <div style={{ marginTop: 10, fontSize: 13, display: 'flex', flexDirection: 'column', gap: 4 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', color: 'var(--muted)' }}>
              <span>Subtotal</span><span>₹{cart.subtotal}</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', color: 'var(--muted)' }}>
              <span>Delivery Fee</span><span>₹{cart.delivery_fee}</span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontWeight: 700, fontSize: 15, marginTop: 4 }}>
              <span>Total</span><span>₹{cart.total}</span>
            </div>
          </div>

          {cart.requires_secondary_confirm && (
            <div className="chip warn" style={{ marginTop: 10, width: '100%', justifyContent: 'center' }}>
              <ShieldAlert size={13} /> Above ₹2,000 — secondary confirmation required
            </div>
          )}

          {error && <div style={{ color: '#fca5a5', fontSize: 12, marginTop: 8 }}>{error}</div>}

          {!preview ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 12 }}>
              <button className="btn btn-primary" disabled={busy} onClick={doPreview}>
                {busy ? 'Previewing...' : 'Preview Order'}
              </button>
              <button className="btn btn-ghost" onClick={onOpenGroup}>
                Start Group Order Link
              </button>
            </div>
          ) : (
            <div style={{ marginTop: 12, padding: 10, borderRadius: 10, background: 'var(--surface)', border: '1px solid var(--border)' }}>
              <div style={{ fontSize: 11, color: 'var(--muted)', marginBottom: 6 }}>
                Server <code>confirmation_id</code>: <strong style={{ color: 'var(--text)' }}>{preview.confirmation_id.slice(0, 14)}…</strong>
              </div>
              {preview.requires_secondary_confirm && (
                <label style={{ display: 'flex', gap: 8, fontSize: 12, color: '#fcd34d', marginBottom: 8, alignItems: 'center' }}>
                  <input type="checkbox" checked={confirmHighValue} onChange={(e) => setConfirmHighValue(e.target.checked)} />
                  I explicitly confirm this ₹{preview.total} high-value order
                </label>
              )}
              <button
                className="btn btn-primary"
                style={{ width: '100%' }}
                disabled={busy || (preview.requires_secondary_confirm && !confirmHighValue)}
                onClick={doPlace}
              >
                {busy ? 'Placing...' : `Confirm & Place Order (₹${preview.total})`}
              </button>
            </div>
          )}
        </>
      )}
    </div>
  )
}

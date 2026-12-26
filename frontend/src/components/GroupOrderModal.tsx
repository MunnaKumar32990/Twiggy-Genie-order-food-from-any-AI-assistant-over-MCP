import { useEffect, useState } from 'react'
import { api } from '../api'
import type { Cart } from '../types'

interface Props {
  restaurantId: string
  onClose: () => void
  onCartLoaded: (c: Cart) => void
}

export function GroupOrderModal({ restaurantId, onClose, onCartLoaded }: Props) {
  const [title, setTitle] = useState('Team Lunch')
  const [group, setGroup] = useState<any>(null)
  const [name, setName] = useState('Priya')
  const [dishId, setDishId] = useState('')
  const [err, setErr] = useState('')
  const code = group?.share_code
  useEffect(() => {
    if (!code) return
    const timer = setInterval(() => api.getGroup(code).then(setGroup).catch(e => setErr(e.message)), 4000)
    return () => clearInterval(timer)
  }, [code])

  const create = async () => {
    setErr('')
    try {
      const g = await api.createGroup(restaurantId, title)
      setGroup(g)
      const menu = await api.getMenu(restaurantId, true)
      if (menu.dishes?.length) setDishId(menu.dishes[0].id)
    } catch (e: any) {
      setErr(e.message)
    }
  }

  const addItem = async () => {
    if (!group || !dishId) return
    setErr('')
    try {
      const g = await api.addGroupItem(group.share_code, name, dishId, 1)
      setGroup(g)
    } catch (e: any) {
      setErr(e.message)
    }
  }

  const loadIntoCart = async () => {
    if (!group) return
    try {
      const res = await api.loadGroupCart(group.share_code)
      onCartLoaded(res.cart)
      if (res.skipped_by_guardrail.length) setErr(res.skipped_by_guardrail.map(i => i.reason).join(' '))
      else onClose()
    } catch (e) { setErr(String(e)) }
  }

  return (
    <div className="modal-backdrop">
      <div className="modal">
        <h3 style={{ marginTop: 0 }}>Group Order Link</h3>
        {!group ? (
          <>
            <div className="field">
              <label>Title</label>
              <input className="text-input" value={title} onChange={(e) => setTitle(e.target.value)} />
            </div>
            <div className="field">
              <label>Restaurant ID</label>
              <input className="text-input" value={restaurantId} readOnly />
            </div>
            {err && <div style={{ color: 'var(--red)', fontSize: 12, marginBottom: 8 }}>{err}</div>}
            <div style={{ display: 'flex', gap: 8 }}>
              <button className="btn btn-primary" onClick={create}>Create Share Link</button>
              <button className="btn btn-ghost" onClick={onClose}>Close</button>
            </div>
          </>
        ) : (
          <>
            <div className="chip accent" style={{ marginBottom: 10 }}>
              <a href={group.share_path} target="_blank" rel="noreferrer">Open guest menu</a>
              <button className="btn btn-ghost" onClick={() => navigator.clipboard.writeText(window.location.origin + group.share_path)}>Copy link</button>
            </div>
            <div className="grid-2">
              <input className="text-input" placeholder="Friend name" required value={name} onChange={(e) => setName(e.target.value)} />
              <input className="text-input" placeholder="Dish ID (e.g. D0001)" value={dishId} onChange={(e) => setDishId(e.target.value)} />
            </div>
            <button className="btn btn-ghost" style={{ marginTop: 8, width: '100%' }} onClick={addItem}>
              + Add Friend's Item
            </button>
            <div style={{ margin: '12px 0', maxHeight: 140, overflowY: 'auto', fontSize: 12 }}>
              {group.items.map((it: any) => (
                <div key={it.id} style={{ display: 'flex', justifyContent: 'space-between', padding: '4px 0', borderBottom: '1px solid var(--border)' }}>
                  <span><strong>{it.participant_name}</strong>: {it.dish_name}</span>
                  <span>₹{it.line_total}</span>
                </div>
              ))}
            </div>
            <div style={{ display: 'flex', gap: 8 }}>
              {err && <p role="alert">{err}</p>}
              <button className="btn btn-primary" disabled={!group.items.length || group.status !== 'OPEN'} onClick={loadIntoCart}>Replace my cart (₹{group.total})</button>
              <button className="btn btn-ghost" onClick={onClose}>Close</button>
            </div>
          </>
        )}
      </div>
    </div>
  )
}

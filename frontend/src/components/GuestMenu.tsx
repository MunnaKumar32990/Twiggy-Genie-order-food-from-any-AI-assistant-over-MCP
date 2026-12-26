import { useEffect, useState } from 'react'
import { api } from '../api'

type Dish = { id: string; name: string; price: number; diet: string; allergens: string[] }
type Group = { title: string; status: string; menu: Dish[] }

export function GuestMenu({ code }: { code: string }) {
  const [group, setGroup] = useState<Group>()
  const [name, setName] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    api.getGroup(code).then(setGroup).catch(e => setNotice(e.message))
  }, [code])

  async function add(dish: Dish) {
    setBusy(true)
    try {
      await api.addGroupItem(code, name.trim(), dish.id)
      setNotice('Added ' + dish.name + ' for ' + name.trim() + '. The host reviews the order.')
    } catch (e) {
      setNotice(String(e))
    } finally {
      setBusy(false)
    }
  }

  return <main style={{ maxWidth: 680, margin: 'auto', padding: 24, height: '100dvh', overflowY: 'auto' }}>
    <h1>{group?.title || 'Group order'}</h1>
    <label>Your name<input className="text-input" value={name} maxLength={60}
      onChange={e => setName(e.target.value)} /></label>
    <p role="status">{notice || (group?.status === 'LOCKED' ? 'This order is closed.' : 'Check allergens before adding a dish.')}</p>
    {group?.menu.map(d => <section key={d.id} className="card">
      <strong>{d.name} · ₹{d.price}</strong>
      <p>{d.diet} · Allergens listed — {d.allergens?.join(', ') || 'none'}</p>
      <button className="btn btn-primary" disabled={busy || !name.trim() || group.status !== 'OPEN'}
        onClick={() => add(d)}>Add to group</button>
    </section>)}
  </main>
}

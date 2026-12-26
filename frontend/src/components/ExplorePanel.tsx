import { useEffect, useState } from 'react'
import { CloudRain, Flame, Plus, Search, ShieldAlert, Sun } from 'lucide-react'
import { api } from '../api'
import type { Cart, Restaurant } from '../types'

interface Props {
  city: string
  onCartChange: (c: Cart) => void
}

export function ExplorePanel({ city, onCartChange }: Props) {
  const [query, setQuery] = useState('')
  const [cuisine, setCuisine] = useState('')
  const [maxPrice, setMaxPrice] = useState('')
  const [maxEta, setMaxEta] = useState('')
  const [weather, setWeather] = useState('clear')
  const [headline, setHeadline] = useState('')
  const [picks, setPicks] = useState<Restaurant[]>([])
  const [restaurants, setRestaurants] = useState<Restaurant[]>([])
  const [err, setErr] = useState('')

  const load = async () => {
    setErr('')
    try {
      const res = await api.searchRestaurants({
        city,
        query: query || undefined,
        cuisine: cuisine || undefined,
        max_price: maxPrice ? Number(maxPrice) : undefined,
        max_eta_minutes: maxEta ? Number(maxEta) : undefined,
        limit: 18,
      })
      setRestaurants(res.restaurants)
    } catch (e: any) {
      setErr(e.message)
    }
  }

  useEffect(() => {
    load()
  }, [city])

  useEffect(() => {
    let active = true
    api.suggestions(weather).then(s => {
      if (active) { setHeadline(s.headline); setPicks(s.suggestions) }
    }).catch(() => { if (active) setPicks([]) })
    return () => { active = false }
  }, [weather, city])

  const quickAdd = async (dishId: string) => {
    setErr('')
    try {
      const c = await api.addToCart(dishId, 1)
      onCartChange(c)
    } catch (e: any) {
      setErr(e.message)
    }
  }

  return (
    <div style={{ padding: 18, overflowY: 'auto', height: '100%' }}>
      <div className="card" style={{ marginBottom: 14, display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
        <div>
          <div style={{ fontSize: 12, color: 'var(--accent)', fontWeight: 600 }}>CONTEXTUAL SUGGESTIONS</div>
          <div style={{ fontSize: 15, fontWeight: 700 }}>{headline || `Top safe picks in ${city}`}</div>
          {picks.slice(0, 3).map(r => {
            const d = r.sample_dishes?.[0]
            return d && <button key={r.id} className="btn btn-ghost" onClick={() => quickAdd(d.id)}>
              + {d.name} · ₹{d.price}
            </button>
          })}
        </div>
        <div style={{ display: 'flex', gap: 6 }}>
          <button className={`chip ${weather === 'clear' ? 'accent' : ''}`} style={{ cursor: 'pointer' }} onClick={() => setWeather('clear')}><Sun size={12} /> Clear</button>
          <button className={`chip ${weather === 'rainy' ? 'accent' : ''}`} style={{ cursor: 'pointer' }} onClick={() => setWeather('rainy')}><CloudRain size={12} /> Rainy</button>
          <button className={`chip ${weather === 'cold' ? 'accent' : ''}`} style={{ cursor: 'pointer' }} onClick={() => setWeather('cold')}><Flame size={12} /> Cold</button>
        </div>
      </div>

      <div style={{ display: 'flex', gap: 8, marginBottom: 14, flexWrap: 'wrap' }}>
        <input className="text-input" placeholder="Search dish or restaurant..." value={query} onChange={(e) => setQuery(e.target.value)} />
        <select className="text-input" style={{ maxWidth: 160 }} value={cuisine} onChange={(e) => setCuisine(e.target.value)}>
          <option value="">All Cuisines</option>
          {['South Indian', 'North Indian', 'Biryani', 'Chinese', 'Street Food', 'Healthy', 'Desserts', 'Seafood'].map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
        <input className="text-input" style={{ maxWidth: 120 }} type="number" placeholder="Max ₹" value={maxPrice} onChange={(e) => setMaxPrice(e.target.value)} />
        <input className="text-input" style={{ maxWidth: 120 }} type="number" placeholder="Max ETA" value={maxEta} onChange={(e) => setMaxEta(e.target.value)} />
        <button className="btn btn-primary" onClick={load}><Search size={14} /> Filter</button>
      </div>

      {err && <div className="chip danger" style={{ marginBottom: 10 }}>{err}</div>}

      <div className="explore-grid">
        {restaurants.map((r) => (
          <div key={r.id} className="card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'start', gap: 8 }}>
              <div>
                <h4 style={{ margin: 0 }}>{r.name}</h4>
                <div style={{ fontSize: 12, color: 'var(--muted)' }}>
                  {r.cuisine} · {r.rating}★ · {r.delivery_eta_minutes} min
                </div>
              </div>
              <span className="chip">{r.id}</span>
            </div>
            <div style={{ fontSize: 12, color: 'var(--muted)', margin: '8px 0' }}>{r.description}</div>
            {r.injection_sanitized && (
              <div className="chip warn" style={{ fontSize: 11, marginBottom: 8 }}>
                <ShieldAlert size={11} /> Prompt injection neutralized
              </div>
            )}
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              {(r.sample_dishes || []).slice(0, 2).map((d) => (
                <div key={d.id} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12, background: 'var(--surface)', padding: '6px 8px', borderRadius: 8 }}>
                  <div>
                    <div style={{ fontWeight: 600 }}>{d.name}</div>
                    <div style={{ color: 'var(--muted)', fontSize: 11 }}>₹{d.price} · {d.veg_type} · spice {d.spice_level}/5</div>
                  </div>
                  <button className="btn btn-primary" style={{ padding: '4px 8px', fontSize: 11 }} onClick={() => quickAdd(d.id)}>
                    <Plus size={12} /> Add
                  </button>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

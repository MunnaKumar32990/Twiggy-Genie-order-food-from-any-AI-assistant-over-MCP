import { useState } from 'react'
import { api, setToken } from '../api'
import type { UserProfile } from '../types'

const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']
const ALLERGENS = ['peanut', 'dairy', 'gluten', 'soy', 'shellfish', 'egg', 'tree_nut']

export function AuthModal({ onAuth }: { onAuth: (user: UserProfile) => void }) {
  const [mode, setMode] = useState<'signup' | 'login'>('signup')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [address, setAddress] = useState('')
  const [name, setName] = useState('Aarav Sharma')
  const [city, setCity] = useState('Bengaluru')
  const [diet, setDiet] = useState<'veg' | 'jain' | 'eggetarian' | 'nonveg'>('veg')
  const [allergens, setAllergens] = useState<string[]>(['peanut'])
  const [budget, setBudget] = useState(500)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  const toggleAllergen = (a: string) =>
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]))

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const res =
        mode === 'signup'
          ? await api.signup({ email, password, name, city, address: address.trim() || undefined, diet, allergens, budget })
          : await api.login(email, password)
      setToken(res.token)
      onAuth(res.user)
    } catch (err: any) {
      setError(err.message || 'Auth failed')
    } finally {
      setLoading(false)
    }
  }

  const quickDemo = async () => {
    setError('')
    setLoading(true)
    try {
      const res = await api.evalToken({ diet, allergens, city, budget })
      setToken(res.token)
      const me = await api.me()
      onAuth(me)
    } catch (err: any) {
      setError(err.message || 'Demo login failed')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="modal-backdrop">
      <div className="modal">
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 14 }}>
          <div className="brand-badge">🧞</div>
          <div>
            <h2 style={{ margin: 0, fontSize: 20 }}>Twiggy Genie</h2>
            <div style={{ fontSize: 12, color: 'var(--muted)' }}>Order food from any AI assistant, over MCP</div>
          </div>
        </div>

        <div style={{ display: 'flex', gap: 6, marginBottom: 16 }}>
          <button type="button" className={`nav-pill ${mode === 'signup' ? 'active' : ''}`} onClick={() => setMode('signup')}>
            Sign Up
          </button>
          <button type="button" className={`nav-pill ${mode === 'login' ? 'active' : ''}`} onClick={() => setMode('login')}>
            Log In
          </button>
        </div>

        <form onSubmit={handleSubmit}>
          <div className="field">
            <label>Email</label>
            <input className="text-input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@twiggy.in" />
          </div>
          <div className="field">
            <label>Password</label>
            <input className="text-input" type="password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </div>

          {mode === 'signup' && (
            <>
              <label>Delivery address
                <input className="text-input" placeholder="Use default city address" value={address} onChange={e => setAddress(e.target.value)} />
              </label>
              <div className="grid-2">
                <div className="field">
                  <label>Name</label>
                  <input className="text-input" value={name} onChange={(e) => setName(e.target.value)} />
                </div>
                <div className="field">
                  <label>City</label>
                  <select className="text-input" value={city} onChange={(e) => setCity(e.target.value)}>
                    {CITIES.map((c) => <option key={c}>{c}</option>)}
                  </select>
                </div>
              </div>
              <div className="grid-2">
                <div className="field">
                  <label>Diet</label>
                  <select className="text-input" value={diet} onChange={(e) => setDiet(e.target.value as any)}>
                    <option value="veg">Veg</option>
                    <option value="jain">Jain</option>
                    <option value="eggetarian">Eggetarian</option>
                    <option value="nonveg">Non-Veg</option>
                  </select>
                </div>
                <div className="field">
                  <label>Default Budget (₹)</label>
                  <input className="text-input" type="number" value={budget} onChange={(e) => setBudget(Number(e.target.value))} />
                </div>
              </div>
              <div className="field">
                <label>Allergens (hard-blocked in code)</label>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                  {ALLERGENS.map((a) => (
                    <button
                      type="button"
                      key={a}
                      className={`chip ${allergens.includes(a) ? 'danger' : ''}`}
                      style={{ cursor: 'pointer' }}
                      onClick={() => toggleAllergen(a)}
                    >
                      {a}
                    </button>
                  ))}
                </div>
              </div>
            </>
          )}

          {error && <div style={{ color: '#fca5a5', fontSize: 12, marginBottom: 10 }}>{error}</div>}

          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            <button className="btn btn-primary" disabled={loading} type="submit">
              {loading ? 'Please wait...' : mode === 'signup' ? 'Create Account & Start' : 'Log In'}
            </button>
            <button className="btn btn-ghost" disabled={loading} type="button" onClick={quickDemo}>
              Instant Sandbox Profile (via /api/eval/token)
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

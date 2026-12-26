import { useEffect, useState } from 'react'
import { Compass, LogOut, MessageSquare } from 'lucide-react'
import { api, getToken, setToken } from './api'
import { AuthModal } from './components/AuthModal'
import { CartPanel } from './components/CartPanel'
import { ChatPanel } from './components/ChatPanel'
import { ExplorePanel } from './components/ExplorePanel'
import { GroupOrderModal } from './components/GroupOrderModal'
import { OrdersPanel } from './components/OrdersPanel'
import { GuestMenu } from './components/GuestMenu'
import type { Cart, Order, UserProfile } from './types'

const EMPTY_CART: Cart = {
  restaurant: null,
  items: [],
  item_count: 0,
  subtotal: 0,
  delivery_fee: 0,
  total: 0,
  delivery_eta_minutes: 0,
  requires_secondary_confirm: false,
}

export default function App() {
  const code = new URLSearchParams(window.location.search).get('group')
  return code ? <GuestMenu code={code} /> : <Workspace />
}

function Workspace() {
  const [user, setUser] = useState<UserProfile | null>(null)
  const [tab, setTab] = useState<'chat' | 'explore'>('chat')
  const [cart, setCart] = useState<Cart>(EMPTY_CART)
  const [orders, setOrders] = useState<Order[]>([])
  const [usualPrompt, setUsualPrompt] = useState<string | null>(null)
  const [showGroup, setShowGroup] = useState(false)
  const [ready, setReady] = useState(false)

  const hydrate = async (u: UserProfile) => {
    setUser(u)
    const [c, o, p] = await Promise.all([api.getCart(), api.listOrders(), api.preferences()])
    setCart(c)
    setOrders(o.orders)
    setUsualPrompt(p.prompt)
  }

  useEffect(() => {
    if (!getToken()) {
      setReady(true)
      return
    }
    api
      .me()
      .then(hydrate)
      .catch(() => setToken(null))
      .finally(() => setReady(true))
  }, [])

  const handleLogout = async () => {
    try {
      await api.logout()
    } catch {
      // ignore
    }
    setToken(null)
    setUser(null)
    setCart(EMPTY_CART)
    setOrders([])
  }

  if (!ready) {
    return <div style={{ display: 'grid', placeItems: 'center', height: '100vh', color: 'var(--muted)' }}>Loading Twiggy Genie…</div>
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-badge">🧞</div>
          <span>Twiggy Genie</span>
          <span className="chip accent" style={{ fontSize: 11 }}>MCP /mcp</span>
        </div>

        <nav className="nav-pills">
          <button className={`nav-pill ${tab === 'chat' ? 'active' : ''}`} onClick={() => setTab('chat')}>
            <MessageSquare size={14} /> Genie Chat
          </button>
          <button className={`nav-pill ${tab === 'explore' ? 'active' : ''}`} onClick={() => setTab('explore')}>
            <Compass size={14} /> Explore
          </button>
        </nav>

        {user ? (
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <div style={{ textAlign: 'right', fontSize: 12 }}>
              <div style={{ fontWeight: 700 }}>{user.name}</div>
              <div style={{ color: 'var(--muted)' }}>{user.city} · {user.diet}</div>
            </div>
            <button className="btn btn-ghost" style={{ padding: '7px 10px' }} onClick={handleLogout} title="Log out">
              <LogOut size={14} />
            </button>
          </div>
        ) : <div />}
      </header>

      <div className="workspace">
        <main className="main-pane">
          {user && tab === 'chat' && (
            <ChatPanel
              orders={orders}
              user={user}
              usualPrompt={usualPrompt}
              onCartChange={setCart}
              onOrderPlaced={(o) => setOrders((prev) => [o, ...prev.filter((x) => x.order_id !== o.order_id)])}
            />
          )}
          {user && tab === 'explore' && (
            <ExplorePanel city={user.city} onCartChange={setCart} />
          )}
        </main>

        <aside className="side-pane">
          <CartPanel
            cart={cart}
            onCartChange={setCart}
            onOrderPlaced={(o) => setOrders((prev) => [o, ...prev.filter((x) => x.order_id !== o.order_id)])}
            onOpenGroup={() => setShowGroup(true)}
          />
          <OrdersPanel orders={orders} onOrdersUpdate={setOrders} />
        </aside>
      </div>

      {!user && <AuthModal onAuth={hydrate} />}
      {showGroup && cart.restaurant && (
        <GroupOrderModal
          restaurantId={cart.restaurant.id}
          onClose={() => setShowGroup(false)}
          onCartLoaded={setCart}
        />
      )}
    </div>
  )
}

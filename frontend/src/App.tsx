import { useEffect, useState } from 'react'
import { Compass, LogOut, MessageSquare, MapPin, ShoppingBag, Moon, Sun } from 'lucide-react'
import { Genie } from './components/Genie'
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
  const [tab, setTab] = useState<'chat' | 'explore' | 'cart'>('chat')
  const [dark, setDark] = useState(() => localStorage.getItem('twiggy-theme') === 'dark')
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    localStorage.setItem('twiggy-theme', dark ? 'dark' : 'light')
  }, [dark])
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
    setTab('chat')
    setUsualPrompt(null)
    setShowGroup(false)
    setUser(null)
    setCart(EMPTY_CART)
    setOrders([])
  }

  if (!ready) {
    return <div style={{ display: 'grid', placeItems: 'center', height: '100vh', color: 'var(--muted)' }}>Loading Twiggy Genie…</div>
  }

  if (!user) return <AuthModal onAuth={hydrate} />

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <Genie />
          <span>Twiggy <em>Genie</em></span>
        </div>

        <nav className="nav-pills">
          <button aria-pressed={tab === 'chat'} className={`nav-pill ${tab === 'chat' ? 'active' : ''}`} onClick={() => setTab('chat')}>
            <MessageSquare size={14} /> Genie Chat
          </button>
          <button aria-pressed={tab === 'explore'} className={`nav-pill ${tab === 'explore' ? 'active' : ''}`} onClick={() => setTab('explore')}>
            <Compass size={14} /> Explore
          </button>
          <button aria-pressed={tab === 'cart'} className={`nav-pill mobile-cart ${tab === 'cart' ? 'active' : ''}`} onClick={() => setTab('cart')}>
            <ShoppingBag size={15}/> Cart {cart.item_count || ''}{orders.some(o => !['DELIVERED','CANCELLED'].includes(o.status)) && ' •'}
          </button>
        </nav>

          <div className="account">
            <span className="location"><MapPin size={15} />{user.city}</span>
            <button className="icon" title={dark ? 'Switch to light mode' : 'Switch to dark mode'} onClick={() => setDark(!dark)}>
              {dark ? <Sun size={17}/> : <Moon size={17}/>}
            </button>
            <button className="btn btn-ghost" style={{ padding: '7px 10px' }} onClick={handleLogout} title="Log out">
              <LogOut size={14} />
            </button>
          </div>
      </header>

      <div className="workspace" data-tab={tab}>
        <main className="main-pane">
          <div className="chat-view">
            <ChatPanel
              cart={cart}
              orders={orders}
              user={user}
              usualPrompt={usualPrompt}
              onCartChange={setCart}
              onOrderPlaced={(o) => setOrders((prev) => [o, ...prev.filter((x) => x.order_id !== o.order_id)])}
            />
          </div>
          {user && tab === 'explore' && (
            <ExplorePanel city={user.city} onCartChange={setCart} />
          )}
        </main>

        <aside className="side-pane">
          <CartPanel
            onExplore={() => setTab('explore')}
            cart={cart}
            onCartChange={setCart}
            onOrderPlaced={(o) => setOrders((prev) => [o, ...prev.filter((x) => x.order_id !== o.order_id)])}
            onOpenGroup={() => setShowGroup(true)}
          />
          <OrdersPanel orders={orders} onOrdersUpdate={setOrders} />
        </aside>
      </div>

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

import { useEffect, useRef, useState } from 'react'
import { Mic, MicOff, ArrowUp, ShieldCheck, Sparkles, Volume2, Wrench, Flame, Salad, Soup, IceCreamBowl, ArrowUpRight, Languages, Leaf, Wallet, Ban } from 'lucide-react'
import { Genie } from './Genie'
import { streamChat } from '../api'
import type { Cart, ChatMessage, Order, ToolTraceStep, UserProfile } from '../types'

interface Props {
  cart: Cart
  orders: Order[]
  user: UserProfile
  usualPrompt: string | null
  onCartChange: (c: Cart) => void
  onOrderPlaced: (o: Order) => void
}

export function ChatPanel({ cart, orders, user, usualPrompt, onCartChange, onOrderPlaced }: Props) {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const inputRef = useRef<HTMLInputElement>(null)
  const options = [
    { icon: Flame, title: 'Something spicy', hint: 'Ready in 30 min', text: 'Order something spicy under ' + Math.min(300, user.budget) + ' that arrives in 30 minutes' },
    { icon: Salad, title: 'Light & fresh', hint: 'A mild Jain lunch', text: 'Get me a light Jain lunch' },
    { icon: Soup, title: 'Biryani', hint: 'Find a local favourite', text: 'Find biryani near me' },
    { icon: IceCreamBowl, title: 'Sweet treats', hint: 'Dessert under ₹' + Math.min(150,user.budget), text: 'A dessert under ' + Math.min(150,user.budget) },
  ]
  const draft = (text: string) => {
    setInput(text)
    inputRef.current?.focus()
  }
  const [input, setInput] = useState('')
  const [hinglish, setHinglish] = useState(false)
  const [voiceOut, setVoiceOut] = useState(false)
  const [listening, setListening] = useState(false)
  const [busy, setBusy] = useState(false)
  const endRef = useRef<HTMLDivElement>(null)
  const previous = useRef(new Map(orders.map(o => [o.order_id, o.status])))
  useEffect(() => {
    for (const order of orders) {
      const before = previous.current.get(order.order_id)
      previous.current.set(order.order_id, order.status)
      if (before && before !== order.status) {
        setMessages(prev => [...prev, {
          id: order.order_id + order.status, role: 'assistant',
          content: order.restaurant_name + ' · ' + order.order_id + ' · ' + order.status.replace(/_/g, ' '),
        }])
      }
    }
  }, [orders])

  useEffect(() => {
    if (messages.length) endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const speak = (text: string) => {
    if (!voiceOut || typeof window === 'undefined' || !('speechSynthesis' in window)) return
    const clean = text.replace(/[*_`#]/g, '')
    window.speechSynthesis.cancel()
    window.speechSynthesis.speak(new SpeechSynthesisUtterance(clean))
  }

  const toggleVoiceInput = () => {
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
    if (!SR) {
      alert('Speech recognition is not supported in this browser.')
      return
    }
    const rec = new SR()
    rec.lang = hinglish ? 'hi-IN' : 'en-IN'
    rec.interimResults = false
    setListening(true)
    rec.onresult = (e: any) => {
      const transcript = e.results?.[0]?.[0]?.transcript || ''
      if (transcript) setInput(transcript)
    }
    rec.onend = () => setListening(false)
    rec.onerror = () => setListening(false)
    rec.start()
  }

  const send = async (textToSend?: string) => {
    const text = (textToSend ?? input).trim()
    if (!text || busy) return
    setInput('')
    setBusy(true)

    const userMsg: ChatMessage = { id: `u-${Date.now()}`, role: 'user', content: text }
    const botId = `a-${Date.now() + 1}`
    const botMsg: ChatMessage = { id: botId, role: 'assistant', content: '', toolTrace: [], streaming: true }
    setMessages((prev) => [...prev, userMsg, botMsg])

    try {
      const history = messages.slice(-6).map((m) => ({ role: m.role, content: m.content }))
      await streamChat(
        { message: text, history, hinglish },
        {
          onTool: (step: ToolTraceStep) => {
            setMessages((prev) =>
              prev.map((m) => (m.id === botId ? { ...m, toolTrace: [...(m.toolTrace || []), step] } : m))
            )
          },
          onToken: (chunk: string) => {
            setMessages((prev) =>
              prev.map((m) => (m.id === botId ? { ...m, content: m.content + chunk } : m))
            )
          },
          onDone: (res: any) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === botId
                  ? {
                      ...m,
                      content: res.reply,
                      toolTrace: res.tool_trace,
                      guardrails: res.guardrails_triggered,
                      preview: res.preview,
                      order: res.order,
                      mode: res.mode,
                      streaming: false,
                    }
                  : m
              )
            )
            if (res.cart) onCartChange(res.cart)
            if (res.order && ['placed','cancelled'].includes(res.action)) onOrderPlaced(res.order)
            speak(res.reply)
          },
        }
      )
    } catch (err: any) {
      setMessages((prev) =>
        prev.map((m) => (m.id === botId ? { ...m, content: `Error: ${err.message}`, streaming: false } : m))
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      <div className="chat-header">
        <div className="prefs">
          <span className="chip safe"><Leaf size={14} />{user.diet === 'veg' ? 'Vegetarian' : user.diet === 'nonveg' ? 'Non-veg' : user.diet}</span>
          {!!user.allergens.length && <span className="chip danger"><Ban size={13} />No {user.allergens.join(', ').replace(/_/g, ' ')}</span>}
          <span className="chip"><Wallet size={14}/>₹{user.budget} budget</span>
        </div>
        <div className="actions">
          <button aria-pressed={hinglish} onClick={() => setHinglish(v => !v)}><Languages size={16}/>Hinglish</button>
          <button aria-pressed={voiceOut} onClick={() => { if (voiceOut) window.speechSynthesis?.cancel(); setVoiceOut(v => !v) }}><Volume2 size={16}/>Read aloud</button>
        </div>
      </div>

      <div className="chat-messages" role="log" aria-label="Conversation with Genie">
        {!messages.length && <section className="intro">
          <Genie />
          <h1>{hinglish ? 'Aaj kya khayenge?' : 'What are you craving?'}</h1>
          <p>{hinglish ? 'Apni pasand batao, ya neeche se chuno.' : 'Tell me what you feel like, or start with an idea below.'}</p>
          <div className="ideas">
            {options.map(({ icon: Icon, title, hint, text }) =>
              <button key={title} onClick={() => draft(text)}>
                <span className="pic"><Icon size={23} /></span>
                <span><strong>{title}</strong><small>{hint}</small></span>
                <ArrowUpRight size={17}/>
              </button>)}
          </div>
          {usualPrompt && <button className="usual" onClick={() => draft('Order my usual')}><Sparkles size={15}/>{usualPrompt}</button>}
        </section>}
        {messages.map((m) => (
          <div key={m.id} className={`msg ${m.role}`}>
            <div style={{ whiteSpace: 'pre-wrap' }}>{m.content.replace(/\*\*|`/g, '') || (m.streaming ? 'Checking your request…' : '')}</div>

            {m.guardrails && m.guardrails.length > 0 && (
              <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap', marginTop: 8 }}>
                {m.guardrails.map((g) => (
                  <span key={g} className="chip warn">{g.toLowerCase().replace(/_/g,' ')}</span>
                ))}
              </div>
            )}

            {m.toolTrace && m.toolTrace.length > 0 && (
              <div className="tool-trace">
                <div style={{ fontSize: 11, color: 'var(--muted)', display: 'flex', alignItems: 'center', gap: 5 }}>
                  <Wrench size={11} /> MCP tool calls · {m.toolTrace.length}
                </div>
                {m.toolTrace.map((t, i) => (
                  <div key={i} className={`tool-step ${t.ok ? '' : 'blocked'}`}>
                    <span>
                      <strong>{t.tool}</strong> — {t.summary}
                    </span>
                    <span style={{ color: 'var(--muted)', fontSize: 11 }}>{t.latency_ms}ms</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
        <div ref={endRef} />
      </div>

      <div className="chat-input-bar">
        {cart.item_count > 0 && !busy && <div className="quick-prompts">
          <button className="quick-btn" onClick={() => send('preview')}>Review cart · ₹{cart.total}</button>
          {cart.items.length === 1 && <button className="quick-btn" onClick={() => draft('Make it two')}>Make it two</button>}
          <button className="quick-btn" onClick={() => send('Do not confirm')}>Hold off</button>
        </div>}
        <div className="input-row">
          <button className={`btn ${listening ? 'btn-primary' : 'btn-ghost'}`} onClick={toggleVoiceInput} title="Voice input">
            {listening ? <MicOff size={16} /> : <Mic size={16} />}
          </button>
          <input
            ref={inputRef}
            aria-label="Message Genie"
            className="text-input"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && !e.nativeEvent.isComposing && send()}
            placeholder={hinglish ? 'Aaj kya khayenge?' : 'Ask Genie for a dish…'}
          />
          <button aria-label="Send message" className="btn btn-primary" disabled={busy || !input.trim()} onClick={() => send()}>
            <ArrowUp size={21} />
          </button>
        </div>
        <small className="reassure"><ShieldCheck size={14}/> You’ll review every order before it’s placed.</small>
      </div>
    </div>
  )
}

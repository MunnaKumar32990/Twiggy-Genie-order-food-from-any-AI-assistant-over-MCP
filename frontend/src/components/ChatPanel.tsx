import { useEffect, useRef, useState } from 'react'
import { Mic, MicOff, Send, ShieldCheck, Sparkles, Volume2, Wrench } from 'lucide-react'
import { streamChat } from '../api'
import type { Cart, ChatMessage, Order, ToolTraceStep, UserProfile } from '../types'

interface Props {
  orders: Order[]
  user: UserProfile
  usualPrompt: string | null
  onCartChange: (c: Cart) => void
  onOrderPlaced: (o: Order) => void
}

const QUICK_PROMPTS = [
  'order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian',
  'get me a light jain lunch',
  'something nice',
  'order 10 paneer biryanis for the office',
  'bhai kuch spicy veg batao under 300',
]

export function ChatPanel({ orders, user, usualPrompt, onCartChange, onOrderPlaced }: Props) {
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 'welcome',
      role: 'assistant',
      content: `Hi ${user.name}! What are you craving in ${user.city}? I’ll check your ${user.diet} diet, avoid ${user.allergens.join(', ') || 'any allergens you specify'} and include delivery in your ₹${user.budget} budget.`,
    },
  ])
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
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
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
            if (res.order && res.action === 'placed') onOrderPlaced(res.order)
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
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
          <span className="chip safe"><ShieldCheck size={13} /> Diet: {user.diet}</span>
          <span className="chip danger">Blocked: {user.allergens.length ? user.allergens.join(', ') : 'none'}</span>
          <span className="chip">{user.city}</span>
        </div>
        <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
          <button className={`chip ${hinglish ? 'accent' : ''}`} style={{ cursor: 'pointer' }} onClick={() => setHinglish((v) => !v)}>
            Hinglish {hinglish ? 'ON' : 'OFF'}
          </button>
          <button className={`chip ${voiceOut ? 'accent' : ''}`} style={{ cursor: 'pointer' }} onClick={() => setVoiceOut((v) => !v)}>
            <Volume2 size={13} /> Voice Out
          </button>
        </div>
      </div>

      <div className="chat-messages">
        {usualPrompt && (
          <div className="chip accent" style={{ alignSelf: 'flex-start', cursor: 'pointer', padding: '7px 12px' }} onClick={() => send('order my usual')}>
            <Sparkles size={13} /> {usualPrompt} (Click to reorder)
          </div>
        )}

        {messages.map((m) => (
          <div key={m.id} className={`msg ${m.role}`}>
            <div style={{ whiteSpace: 'pre-wrap' }}>{m.content || (m.streaming ? 'Thinking...' : '')}</div>

            {m.guardrails && m.guardrails.length > 0 && (
              <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap', marginTop: 8 }}>
                {m.guardrails.map((g) => (
                  <span key={g} className="chip warn">🛡️ {g}</span>
                ))}
              </div>
            )}

            {m.toolTrace && m.toolTrace.length > 0 && (
              <div className="tool-trace">
                <div style={{ fontSize: 11, color: 'var(--muted)', display: 'flex', alignItems: 'center', gap: 5 }}>
                  <Wrench size={11} /> MCP Tool Trace ({m.mode || 'mcp'})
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
        <div className="quick-prompts">
          {QUICK_PROMPTS.map((qp) => (
            <button key={qp} className="quick-btn" onClick={() => send(qp)}>
              {qp}
            </button>
          ))}
        </div>
        <div className="input-row">
          <button className={`btn ${listening ? 'btn-primary' : 'btn-ghost'}`} onClick={toggleVoiceInput} title="Voice input">
            {listening ? <MicOff size={16} /> : <Mic size={16} />}
          </button>
          <input
            className="text-input"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && send()}
            placeholder={hinglish ? 'Kuch bhi bolo — e.g. spicy veg under 300...' : 'Ask Genie to order, swap, track, or reply yes...'}
          />
          <button className="btn btn-primary" disabled={busy || !input.trim()} onClick={() => send()}>
            <Send size={15} /> Send
          </button>
        </div>
      </div>
    </div>
  )
}

import { useEffect, useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import { useNavigate, useOutletContext, useParams } from 'react-router-dom'
import type { LayoutContext } from '../components/Layout'
import { api, errorMessage } from '../api/client'
import type { ChatResponse, Conversation, Message, SourceChunk } from '../api/types'
import Markdown from '../components/Markdown'

interface ChatMessage extends Message {
  sources?: SourceChunk[]
  pending?: boolean
}

export default function ChatPage() {
  const { conversationId } = useParams()
  const navigate = useNavigate()

  const { conversations, reloadConversations: loadConversations } = useOutletContext<LayoutContext>()
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [draft, setDraft] = useState('')
  const [useDocuments, setUseDocuments] = useState(false)
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const bottomRef = useRef<HTMLDivElement>(null)

  const active = conversations.find((c) => c.id === conversationId)

  useEffect(() => {
    setError(null)
    if (!conversationId) {
      setMessages([])
      return
    }
    api<Message[]>(`/conversations/${conversationId}/messages`, { query: { limit: 200 } })
      .then(setMessages)
      .catch((err) => setError(errorMessage(err)))
  }, [conversationId])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const send = async (event?: FormEvent) => {
    event?.preventDefault()
    const content = draft.trim()
    if (!content || sending) return

    setSending(true)
    setError(null)

    try {
      let id = conversationId
      if (!id) {
        const created = await api<Conversation>('/conversations', { method: 'POST', body: {} })
        id = created.id
        navigate(`/chat/${id}`, { replace: true })
      }

      const optimistic: ChatMessage = {
        id: 'pending',
        conversation_id: id,
        role: 'user',
        content,
        model: null,
        created_at: new Date().toISOString(),
        pending: true,
      }
      setMessages((current) => [...current, optimistic])
      setDraft('')

      const response = await api<ChatResponse>(`/conversations/${id}/messages`, {
        method: 'POST',
        body: { content, use_documents: useDocuments },
      })

      setMessages((current) => [
        ...current.filter((m) => !m.pending),
        response.user_message,
        { ...response.assistant_message, sources: response.sources },
      ])
      await loadConversations()
    } catch (err) {
      // Nothing was saved on the server: restore the draft so it can be retried.
      setMessages((current) => current.filter((m) => !m.pending))
      setDraft(content)
      setError(errorMessage(err))
    } finally {
      setSending(false)
    }
  }

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      void send()
    }
  }

  return (
    <div className="chat">
      <section className="chat-main">
        <header className="chat-header">
          <h2>{active?.title ?? 'New conversation'}</h2>
        </header>

        <div className="messages">
          <div className="messages-inner">
            {messages.length === 0 && (
              <div className="empty">
                <h2>Start a conversation</h2>
                <p style={{ marginTop: 6 }}>Ask anything. Turn on “Use my documents” to answer from your uploaded files.</p>
              </div>
            )}
            {messages.map((m) => (
              <div key={m.id} className={m.role === 'user' ? 'msg-user' : 'msg-assistant'}>
                <div className="msg-role">{m.role === 'user' ? 'You' : 'Assistant'}</div>
                {m.role === 'user' ? (
                  <div className="msg-body" style={{ whiteSpace: 'pre-wrap' }}>{m.content}</div>
                ) : (
                  <Markdown text={m.content} />
                )}
                {m.sources && m.sources.length > 0 && (
                  <div className="sources">
                    {m.sources.map((s, i) => (
                      <span key={`${s.document_id}-${s.chunk_index}`} className="badge" title={`Similarity ${s.similarity.toFixed(2)}`}>
                        [{i + 1}] {s.document_title}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))}
            {sending && (
              <div className="msg-assistant">
                <div className="msg-role">Assistant</div>
                <p className="muted">Thinking…</p>
              </div>
            )}
            <div ref={bottomRef} />
          </div>
        </div>

        <form className="composer" onSubmit={send}>
          <div className="composer-inner">
            {error && <div className="alert alert-error">{error}</div>}
            <textarea
              className="textarea"
              placeholder="Message AI Nexus (Enter to send, Shift+Enter for a new line)"
              value={draft}
              maxLength={8000}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={onKeyDown}
            />
            <div className="row-between">
              <label className="checkbox">
                <input type="checkbox" checked={useDocuments} onChange={(e) => setUseDocuments(e.target.checked)} />
                Use my documents
              </label>
              <button className="btn btn-primary" disabled={sending || !draft.trim()}>
                {sending ? 'Sending…' : 'Send'}
              </button>
            </div>
          </div>
        </form>
      </section>
    </div>
  )
}

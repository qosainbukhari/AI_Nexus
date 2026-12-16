import { useCallback, useEffect, useState } from 'react'
import { NavLink, Outlet, useMatch, useNavigate } from 'react-router-dom'
import { api, errorMessage } from '../api/client'
import type { Conversation } from '../api/types'
import { useAuth } from '../auth/AuthContext'

export interface LayoutContext {
  conversations: Conversation[]
  reloadConversations: () => Promise<void>
}

export default function Layout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const chatMatch = useMatch('/chat/:conversationId')
  const activeId = chatMatch?.params.conversationId

  const [conversations, setConversations] = useState<Conversation[]>([])

  const reloadConversations = useCallback(async () => {
    setConversations(await api<Conversation[]>('/conversations', { query: { limit: 100 } }))
  }, [])

  useEffect(() => {
    reloadConversations().catch(() => undefined)
  }, [reloadConversations])

  const rename = async (c: Conversation) => {
    const title = window.prompt('Rename conversation', c.title)?.trim()
    if (!title || title === c.title) return
    try {
      await api(`/conversations/${c.id}`, { method: 'PATCH', body: { title } })
      await reloadConversations()
    } catch (err) {
      window.alert(errorMessage(err))
    }
  }

  const remove = async (c: Conversation) => {
    if (!window.confirm(`Delete "${c.title}"? This cannot be undone.`)) return
    try {
      await api(`/conversations/${c.id}`, { method: 'DELETE' })
      if (c.id === activeId) navigate('/chat')
      await reloadConversations()
    } catch (err) {
      window.alert(errorMessage(err))
    }
  }

  const link = ({ isActive }: { isActive: boolean }) => `nav-link${isActive ? ' active' : ''}`

  return (
    <div className="shell">
      <nav className="sidebar">
        <div className="auth-brand">
          <div className="logo">N</div>
          <strong>AI Nexus</strong>
        </div>

        <button className="new-chat" onClick={() => navigate('/chat')}>+ New chat</button>
        <NavLink to="/documents" className={link}>Documents</NavLink>
        {user?.role === 'admin' && <NavLink to="/admin" className={link}>Admin</NavLink>}

        <div className="side-section">Chats</div>
        <div className="side-chats">
          {conversations.length === 0 && <p className="side-empty">No conversations yet</p>}
          {conversations.map((c) => (
            <div key={c.id} className={`side-chat${c.id === activeId ? ' active' : ''}`}>
              <button className="side-chat-title" title={c.title} onClick={() => navigate(`/chat/${c.id}`)}>
                {c.title}
              </button>
              <span className="side-chat-actions">
                <button title="Rename" onClick={() => void rename(c)}>✎</button>
                <button title="Delete" onClick={() => void remove(c)}>🗑</button>
              </span>
            </div>
          ))}
        </div>

        <div className="sidebar-footer">
          <NavLink to="/settings" className={link}>Settings</NavLink>
          <div className="side-user">
            <div className="side-user-name">{user?.name}</div>
            <div className="side-user-email">{user?.email}</div>
          </div>
          <button className="side-signout" onClick={() => void logout()}>Sign out</button>
        </div>
      </nav>
      <main className="main">
        <Outlet context={{ conversations, reloadConversations } satisfies LayoutContext} />
      </main>
    </div>
  )
}

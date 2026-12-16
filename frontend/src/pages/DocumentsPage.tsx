import { useCallback, useEffect, useState } from 'react'
import type { ChangeEvent, FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, errorMessage } from '../api/client'
import type { DocumentInfo, DocumentSearchResult, MessageSearchResult } from '../api/types'

type Tab = 'library' | 'search'
type Scope = 'documents' | 'messages'

const MAX_FILE_BYTES = 1_000_000

export default function DocumentsPage() {
  const [tab, setTab] = useState<Tab>('library')

  return (
    <div className="page">
      <div className="page-header">
        <h1>Documents</h1>
        <p className="muted">Add text to your knowledge base and search it by meaning.</p>
      </div>
      <div className="tabs">
        <button className={`tab${tab === 'library' ? ' active' : ''}`} onClick={() => setTab('library')}>Library</button>
        <button className={`tab${tab === 'search' ? ' active' : ''}`} onClick={() => setTab('search')}>Semantic search</button>
      </div>
      {tab === 'library' ? <Library /> : <Search />}
    </div>
  )
}

function Library() {
  const [documents, setDocuments] = useState<DocumentInfo[]>([])
  const [title, setTitle] = useState('')
  const [content, setContent] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const load = useCallback(async () => {
    setDocuments(await api<DocumentInfo[]>('/documents', { query: { limit: 100 } }))
  }, [])

  useEffect(() => {
    load().catch((err) => setError(errorMessage(err)))
  }, [load])

  const onFile = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    if (file.size > MAX_FILE_BYTES) {
      setError('File is larger than 1 MB.')
      return
    }
    setContent(await file.text())
    if (!title) setTitle(file.name.replace(/\.[^.]+$/, ''))
  }

  const upload = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      const document = await api<DocumentInfo>('/documents', { method: 'POST', body: { title, content } })
      setNotice(`Added “${document.title}” (${document.chunk_count} chunks).`)
      setTitle('')
      setContent('')
      await load()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const remove = async (document: DocumentInfo) => {
    if (!window.confirm(`Delete "${document.title}"?`)) return
    try {
      await api(`/documents/${document.id}`, { method: 'DELETE' })
      await load()
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  return (
    <>
      <form className="card stack" onSubmit={upload}>
        <h2>Add a document</h2>
        {error && <div className="alert alert-error">{error}</div>}
        {notice && <div className="alert alert-success">{notice}</div>}
        <div className="field">
          <label htmlFor="doc-title">Title</label>
          <input id="doc-title" className="input" required maxLength={255} value={title} onChange={(e) => setTitle(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="doc-content">Content</label>
          <textarea id="doc-content" className="textarea" style={{ minHeight: 160 }} required value={content} onChange={(e) => setContent(e.target.value)} placeholder="Paste text, or load a .txt / .md file below." />
        </div>
        <div className="row-between">
          <input type="file" accept=".txt,.md,.markdown,.csv,text/plain" onChange={(e) => void onFile(e)} />
          <button className="btn btn-primary" disabled={busy || !title.trim() || !content.trim()}>
            {busy ? 'Processing…' : 'Add document'}
          </button>
        </div>
        <p className="hint">The first upload downloads the embedding model and can take a little longer.</p>
      </form>

      <div className="card">
        <h2 style={{ marginBottom: 10 }}>Your documents</h2>
        {documents.length === 0 ? (
          <p className="muted">No documents yet.</p>
        ) : (
          <table>
            <thead>
              <tr><th>Title</th><th>Size</th><th>Chunks</th><th>Added</th><th /></tr>
            </thead>
            <tbody>
              {documents.map((d) => (
                <tr key={d.id}>
                  <td>{d.title}</td>
                  <td className="muted">{d.content_chars.toLocaleString()} chars</td>
                  <td className="muted">{d.chunk_count}</td>
                  <td className="muted">{new Date(d.created_at).toLocaleDateString()}</td>
                  <td style={{ textAlign: 'right' }}>
                    <button className="btn btn-sm btn-danger" onClick={() => void remove(d)}>Delete</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  )
}

function Search() {
  const [scope, setScope] = useState<Scope>('documents')
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<(DocumentSearchResult | MessageSearchResult)[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const search = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      setResults(await api(`/search/${scope}`, { query: { q: query, limit: 10 } }))
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="stack">
      <form className="card stack" onSubmit={search}>
        <div className="row">
          <input className="input" placeholder="What are you looking for?" required maxLength={1000} value={query} onChange={(e) => setQuery(e.target.value)} />
          <select className="input" style={{ width: 170 }} value={scope} onChange={(e) => { setScope(e.target.value as Scope); setResults(null) }}>
            <option value="documents">My documents</option>
            <option value="messages">My chat history</option>
          </select>
          <button className="btn btn-primary" disabled={busy}>{busy ? 'Searching…' : 'Search'}</button>
        </div>
        {error && <div className="alert alert-error">{error}</div>}
      </form>

      {results && results.length === 0 && <p className="muted">No sufficiently similar results.</p>}
      {results && results.length > 0 && (
        <div>
          {results.map((r) =>
            'document_title' in r ? (
              <div key={`${r.document_id}-${r.chunk_index}`} className="result">
                <div className="row-between">
                  <strong>{r.document_title}</strong>
                  <span className="badge">{(r.similarity * 100).toFixed(0)}% match</span>
                </div>
                <div className="result-text">{r.content}</div>
              </div>
            ) : (
              <div key={r.message_id} className="result">
                <div className="row-between">
                  <Link to={`/chat/${r.conversation_id}`}>{r.role === 'user' ? 'You' : 'Assistant'} · {new Date(r.created_at).toLocaleString()}</Link>
                  <span className="badge">{(r.similarity * 100).toFixed(0)}% match</span>
                </div>
                <div className="result-text">{r.content}</div>
              </div>
            ),
          )}
        </div>
      )}
    </div>
  )
}

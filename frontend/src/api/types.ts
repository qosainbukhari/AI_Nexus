export interface TokenPair {
  access_token: string
  refresh_token: string
  token_type: 'bearer'
  expires_in: number
}

export interface User {
  id: string
  name: string
  email: string
  role: 'user' | 'admin'
  is_active: boolean
  created_at: string
}

export interface Conversation {
  id: string
  title: string
  created_at: string
  updated_at: string
}

export interface Message {
  id: string
  conversation_id: string
  role: 'user' | 'assistant'
  content: string
  model: string | null
  created_at: string
}

export interface SourceChunk {
  document_id: string
  document_title: string
  chunk_index: number
  similarity: number
}

export interface ChatResponse {
  conversation_id: string
  user_message: Message
  assistant_message: Message
  sources: SourceChunk[]
}

export interface DocumentInfo {
  id: string
  title: string
  content_chars: number
  chunk_count: number
  embedding_model: string
  created_at: string
}

export interface DocumentSearchResult {
  document_id: string
  document_title: string
  chunk_index: number
  content: string
  similarity: number
}

export interface MessageSearchResult {
  message_id: string
  conversation_id: string
  role: string
  content: string
  similarity: number
  created_at: string
}

export interface ApiKey {
  id: string
  name: string
  key_prefix: string
  is_active: boolean
  created_at: string
  expires_at: string | null
  last_used_at: string | null
}

export interface ApiKeyCreated extends ApiKey {
  api_key: string
}

export interface OAuthConnection {
  provider: string
  provider_account_id: string
  scopes: string
  created_at: string
}

export interface UsageSummary {
  total_requests: number
  successful_requests: number
  failed_requests: number
  input_tokens: number
  output_tokens: number
}

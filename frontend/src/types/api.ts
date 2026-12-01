export interface Organization {
  id: string;
  name: string;
  slug: string;
  created_at: string;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: "admin" | "member" | string;
  org_id: string;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
  organization: Organization;
}

export interface MeResponse {
  user: User;
  organization: Organization;
}

export type DocumentStatus = "processing" | "indexed" | "failed";

export interface DocumentItem {
  id: string;
  org_id?: string;
  uploaded_by?: string;
  filename: string;
  file_size_bytes: number;
  page_count: number;
  status: DocumentStatus;
  error_message: string | null;
  created_at: string;
  chunk_count?: number | null;
}

export interface Citation {
  document_id: string;
  filename: string;
  page_number: number;
  chunk_index: number;
  similarity_score: number;
  snippet: string;
}

export interface ChatSession {
  id: string;
  org_id?: string;
  user_id?: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id: string;
  session_id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[] | null;
  cached: boolean;
  latency_ms: number | null;
  created_at: string;
  streaming?: boolean;
  error?: string;
}

export interface ChatAskRequest {
  query: string;
  session_id?: string | null;
  document_ids?: string[] | null;
}

export interface ChatAskResponse {
  session_id: string;
  message_id: string;
  answer: string;
  citations: Citation[];
  cached: boolean;
  latency_ms: number;
}

export interface StreamCitationsEvent {
  session_id: string;
  citations: Citation[];
  cached: boolean;
}

export interface StreamTokenEvent {
  text: string;
}

export interface StreamDoneEvent {
  message_id: string;
  latency_ms: number;
  cached: boolean;
}

export interface StreamErrorEvent {
  detail: string;
}

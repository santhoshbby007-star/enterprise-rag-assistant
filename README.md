# Enterprise Policy & Document RAG Knowledge Assistant

A multi-tenant Retrieval-Augmented Generation (RAG) SaaS platform for querying internal company policies, handbooks, and compliance PDFs with strict tenant isolation, hybrid vector + keyword retrieval, Redis query caching, real-time SSE streaming, and clickable page-level source citations.

## Architecture Overview

```mermaid
flowchart LR
    UI["React 18 + TypeScript + Tailwind<br/>(localhost:5173)"] -->|JWT Bearer + SSE| API["FastAPI Async Backend<br/>(localhost:8000 / 8001)"]
    API -->|Cache Lookup / Invalidation| Redis["Redis 7<br/>rag:cache:{org_id}:{sha256}"]
    API -->|Tenant-Scoped HNSW + ts_rank| PG["PostgreSQL 16 + pgvector<br/>768-dim Cosine Similarity"]
    API -->|Embeddings| Emb["Gemini gemini-embedding-001<br/>(768 dims)"]
    API -->|Grounded Streaming| Gen["Gemini 3.x Fallback Chain<br/>3.8-flash -> 3.6-flash -> 3.5-flash -> 3.1-flash-lite"]
```

### Core Capabilities

- **Multi-Tenant Isolation:**
  - Every `User`, `Document`, `DocumentChunk`, `ChatSession`, and `ChatMessage` is bound to an `org_id` UUID.
  - JWT access tokens embed `user_id`, `org_id`, and `role`; `get_current_user` enforces `User.id == user_id AND User.org_id == org_id`.
  - Vector searches filter strictly by `DocumentChunk.org_id == org_id`, `Document.org_id == org_id`, and `Document.status == "indexed"`.
- **Hybrid Retrieval & Re-ranking:**
  - Queries are embedded with `gemini-embedding-001` (`output_dimensionality=768`, `RETRIEVAL_QUERY`).
  - Fetches top 15 pgvector HNSW cosine candidates (`1 - cosine_distance`), combines with PostgreSQL `ts_rank_cd` and term-overlap scoring, filters noise below `0.25`, and returns top 5 chunks.
  - Supports scoping Q&A to specific policy PDFs (`document_ids`) or searching the entire organization's knowledge base.
- **Redis Query Caching & Automatic Invalidation:**
  - Grounded answers and citations are cached at `rag:cache:{org_id}:{sha256(normalized_query||sorted_doc_ids)}` with a 1-hour TTL (`3600s`).
  - Uploading an indexed PDF or deleting a document automatically invalidates all `rag:cache:{org_id}:*` keys.
- **3-Pane React Workspace:**
  - **Left Sidebar:** Organization/user header, chat history with session deletion, drag-and-drop PDF upload, status badges (`indexed` / `processing` / `failed`), and checkbox document scoping.
  - **Center Chat Pane:** Real-time SSE token streaming (`fetch` + `ReadableStream`), starter prompt chips, Markdown + GFM table rendering, interactive `[Source N]` badges, and latency/cache telemetry (`⚡ Redis Cached` vs `🔍 Vector RAG`).
  - **Right Evidence Inspector:** Highlights and scrolls to clicked `[Source N]` cards showing PDF filename, page number, similarity %, and exact text excerpt.

---

## Quick Start

### 1. Configure Environment & Start Backend Stack

Update `GEMINI_API_KEY` in `backend/.env`, then start PostgreSQL (`pgvector`), Redis, and FastAPI from the project root:

```powershell
docker compose up -d --build
docker compose ps
```

> **Note on Backend Port:** By default `docker-compose.yml` exposes FastAPI on port `8000` (or `8001` if mapped accordingly). Update `frontend/.env` (`VITE_API_URL`) to match the host port where your backend is listening (currently set to `http://localhost:8001`).

### 2. Generate Sample Policy PDF (Optional)

Generate the 3-page **Acme Corp Employee Handbook & IT Security Policy** (`sample_docs/acme_employee_policy.pdf`):

```powershell
python sample_docs/generate_sample_policy.py
```

### 3. Run the Frontend (`http://localhost:5173`)

```powershell
cd frontend
npm install
npm run dev
```

Verify TypeScript and production bundle build:

```powershell
npm run build
```

---

## API Highlights

| Endpoint | Method | Auth | Description |
| --- | --- | --- | --- |
| `/health` | `GET` | No | Checks PostgreSQL + `pgvector` extension and Redis `PING` |
| `/api/auth/register` | `POST` | No | Creates organization + `admin` user (or joins via `org_slug`) and returns JWT |
| `/api/auth/login` | `POST` | No | Authenticates user and returns JWT + user/org profile |
| `/api/auth/me` | `GET` | Bearer | Validates token and returns current user & organization |
| `/api/documents/upload` | `POST` | Bearer | Uploads PDF (max 20 MB), chunks by page, embeds via Gemini, invalidates cache |
| `/api/documents` | `GET` | Bearer | Lists tenant-scoped documents and chunk counts |
| `/api/documents/{doc_id}` | `DELETE` | Bearer | Deletes tenant document, cascaded chunks, PDF file, and cache |
| `/api/chat/stream` | `POST` | Bearer | Streams SSE `citations`, `token`, and `done` events with Redis caching |
| `/api/chat/ask` | `POST` | Bearer | Non-streaming grounded RAG endpoint |
| `/api/chat/sessions` | `GET` | Bearer | Lists user's chat sessions ordered by `updated_at DESC` |
| `/api/chat/sessions/{id}/messages` | `GET` | Bearer | Returns full message history and citations for a session |
| `/api/chat/sessions/{id}` | `DELETE` | Bearer | Deletes a chat session and its messages |

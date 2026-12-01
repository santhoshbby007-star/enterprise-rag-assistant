# Enterprise Policy & Document RAG Knowledge Assistant — Backend (Stage 1)

Multi-tenant FastAPI backend with PostgreSQL + `pgvector` (768-dim HNSW cosine similarity index), Redis caching, JWT authentication, and Gemini-powered PDF ingestion.

## Prerequisites

- **Docker Desktop** (for PostgreSQL 16 + `pgvector` and Redis 7)
- **Python 3.11+** (verified on Python 3.12)
- **Gemini API Key** (required to generate `gemini-embedding-001` embeddings during PDF upload)

## Quick Start (Windows PowerShell)

### Option A: Run Full Stack in Docker (Recommended)

From the **project root** (`C:\Users\santh\OneDrive\Desktop\Enterprise RAG Assistant`), first set `GEMINI_API_KEY` in `backend/.env`, then start PostgreSQL, Redis, and the FastAPI backend together:

```powershell
docker compose up -d --build
docker compose ps
```

The `backend` container mounts `./backend:/app` for live reload on port `8000` and overrides `DATABASE_URL` and `REDIS_URL` to connect to the `postgres` and `redis` Docker service hostnames automatically.

---

### Option B: Run FastAPI Locally with `.venv`

### 1. Start PostgreSQL (`pgvector`) and Redis

From the **project root** (`C:\Users\santh\OneDrive\Desktop\Enterprise RAG Assistant`):

```powershell
docker compose up -d postgres redis
docker compose ps
```

Verify both `rag_postgres` and `rag_redis` show `healthy`.

### 2. Create & Activate Python Virtual Environment

Move into `backend/` and set up `.venv`:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

> If PowerShell blocks script execution for `Activate.ps1`, run:
> `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser`

### 3. Install Dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configure Environment Variables

`backend/.env` is pre-populated for local Docker development. Update `GEMINI_API_KEY` (and `JWT_SECRET` for non-dev use) in `backend/.env`:

```env
DATABASE_URL=postgresql+asyncpg://rag_user:rag_pass@localhost:5432/rag_db
REDIS_URL=redis://localhost:6379/0
JWT_SECRET=dev-super-secret-jwt-key-change-in-production-9f8e7d6c5b4a
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=1440
GEMINI_API_KEY=your_actual_gemini_api_key
UPLOAD_DIR=./uploads
CORS_ORIGINS=http://localhost:5173
```

### 5. Run the FastAPI Server

From `backend/` with `.venv` active:

```powershell
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Interactive API docs will be available at:
- Swagger UI: `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/health`

## Quick API Smoke Test (PowerShell)

```powershell
# 1. Check PostgreSQL + pgvector + Redis health
Invoke-RestMethod -Uri "http://localhost:8000/health" -Method Get

# 2. Register an organization & admin user
$reg = Invoke-RestMethod -Uri "http://localhost:8000/api/auth/register" -Method Post -ContentType "application/json" -Body (@{
    email = "admin@acme.com"
    password = "StrongPassword123!"
    full_name = "Alice Admin"
    org_name = "Acme Corp"
} | ConvertTo-Json)

$token = $reg.access_token
$headers = @{ Authorization = "Bearer $token" }

# 3. Verify authenticated profile
Invoke-RestMethod -Uri "http://localhost:8000/api/auth/me" -Method Get -Headers $headers

# 4. List tenant documents
Invoke-RestMethod -Uri "http://localhost:8000/api/documents" -Method Get -Headers $headers
```

## Stage 1 Endpoints

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/health` | No | Checks PostgreSQL (`SELECT 1` + `vector` extension) and Redis (`PING`) |
| `POST` | `/api/auth/register` | No | Creates user + organization (`admin` if new org, `member` if joining via `org_slug`) |
| `POST` | `/api/auth/login` | No | Authenticates user and returns JWT + profile |
| `GET` | `/api/auth/me` | Bearer | Returns current user and organization details |
| `POST` | `/api/documents/upload` | Bearer | Uploads PDF (<= 20 MB), extracts text, chunks, embeds, stores in `pgvector` |
| `GET` | `/api/documents` | Bearer | Lists documents scoped strictly to `current_user.org_id` |
| `DELETE` | `/api/documents/{doc_id}` | Bearer | Deletes tenant document, cascaded chunks, and local PDF file |

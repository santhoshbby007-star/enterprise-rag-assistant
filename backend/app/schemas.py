import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class OrganizationResponse(BaseModel):
    """Serialized organization representation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    created_at: datetime


class UserResponse(BaseModel):
    """Serialized user representation without sensitive credentials."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    role: str
    org_id: uuid.UUID
    created_at: datetime


class RegisterRequest(BaseModel):
    """Payload for registering a new user and creating or joining an organization."""

    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field(min_length=1, max_length=255)
    org_name: str | None = Field(default=None, min_length=1, max_length=255)
    org_slug: str | None = Field(default=None, min_length=1, max_length=255)


class LoginRequest(BaseModel):
    """Payload for email/password authentication."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class TokenResponse(BaseModel):
    """JWT access token paired with authenticated user and organization details."""

    access_token: str
    token_type: str = "bearer"
    user: UserResponse
    organization: OrganizationResponse


class MeResponse(BaseModel):
    """Current authenticated user and tenant organization profile."""

    user: UserResponse
    organization: OrganizationResponse


class DocumentResponse(BaseModel):
    """Serialized document metadata and ingestion status."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    uploaded_by: uuid.UUID
    filename: str
    file_size_bytes: int
    page_count: int
    status: str
    error_message: str | None = None
    created_at: datetime
    chunk_count: int | None = None


class DocumentListResponse(BaseModel):
    """Paginated or full tenant document listing."""

    documents: list[DocumentResponse]
    total: int


class DeleteDocumentResponse(BaseModel):
    """Confirmation payload after deleting a tenant document."""

    message: str
    document_id: uuid.UUID


class CitationSchema(BaseModel):
    """Source citation referencing a retrieved document chunk."""

    document_id: uuid.UUID
    filename: str
    page_number: int
    chunk_index: int
    similarity_score: float
    snippet: str


class ChatAskRequest(BaseModel):
    """Payload for asking a grounded policy/document question."""

    query: str = Field(min_length=1, max_length=4000)
    session_id: uuid.UUID | None = None
    document_ids: list[uuid.UUID] | None = None


class ChatAskResponse(BaseModel):
    """Non-streaming grounded RAG answer with citations and timing metadata."""

    session_id: uuid.UUID
    message_id: uuid.UUID
    answer: str
    citations: list[CitationSchema]
    cached: bool
    latency_ms: int


class ChatSessionResponse(BaseModel):
    """Serialized chat session metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    org_id: uuid.UUID
    user_id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ChatSessionListResponse(BaseModel):
    """List of chat sessions belonging to the authenticated user."""

    sessions: list[ChatSessionResponse]
    total: int


class ChatMessageResponse(BaseModel):
    """Serialized chat message including optional citations and telemetry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    org_id: uuid.UUID
    role: str
    content: str
    citations: list[CitationSchema] | None = None
    cached: bool
    latency_ms: int | None = None
    created_at: datetime


class ChatSessionMessagesResponse(BaseModel):
    """Chat session paired with its ordered message history."""

    session: ChatSessionResponse
    messages: list[ChatMessageResponse]


class DeleteSessionResponse(BaseModel):
    """Confirmation payload after deleting a chat session."""

    message: str
    session_id: uuid.UUID

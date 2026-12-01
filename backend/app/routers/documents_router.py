import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_user
from app.config import settings
from app.database import get_db
from app.models import Document, DocumentChunk, User
from app.schemas import DeleteDocumentResponse, DocumentListResponse, DocumentResponse
from app.services.cache import invalidate_org_cache
from app.services.ingestion import ingest_document

router = APIRouter(prefix="/api/documents", tags=["Documents"])

_ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "application/x-pdf",
    "application/octet-stream",
    "",
}
_READ_CHUNK_SIZE = 1024 * 1024  # 1 MB


async def _read_validated_pdf(file: UploadFile) -> tuple[str, bytes]:
    """Read an uploaded PDF file while enforcing extension, size limit, and magic header."""
    raw_filename = (file.filename or "").strip()
    safe_filename = Path(raw_filename).name
    if not safe_filename or not safe_filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files (.pdf) are supported.",
        )

    content_type = (file.content_type or "").lower()
    if content_type not in _ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported content type '{file.content_type}'. Upload a PDF file.",
        )

    buffer = bytearray()
    while True:
        chunk = await file.read(_READ_CHUNK_SIZE)
        if not chunk:
            break
        buffer.extend(chunk)
        if len(buffer) > settings.MAX_UPLOAD_SIZE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="File exceeds the maximum allowed size of 20 MB.",
            )

    if not buffer:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded PDF file is empty.",
        )

    if not bytes(buffer[:5]).startswith(b"%PDF-"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid PDF file: missing %PDF- signature.",
        )

    return safe_filename, bytes(buffer)


@router.post(
    "/upload",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentResponse:
    """Upload a PDF for the current organization and run ingestion/embedding."""
    filename, content = await _read_validated_pdf(file)

    doc_id = uuid.uuid4()
    org_upload_dir = settings.upload_path / str(current_user.org_id)
    org_upload_dir.mkdir(parents=True, exist_ok=True)
    saved_path = org_upload_dir / f"{doc_id}.pdf"
    saved_path.write_bytes(content)

    document = Document(
        id=doc_id,
        org_id=current_user.org_id,
        uploaded_by=current_user.id,
        filename=filename,
        file_size_bytes=len(content),
        page_count=0,
        status="processing",
    )
    db.add(document)
    await db.commit()
    await db.refresh(document)

    processed_doc, chunk_count = await ingest_document(db, document, saved_path)
    if processed_doc.status == "indexed":
        await invalidate_org_cache(current_user.org_id)

    response = DocumentResponse.model_validate(processed_doc)
    response.chunk_count = chunk_count
    return response


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentListResponse:
    """List all documents belonging strictly to the authenticated user's organization."""
    chunk_counts_subq = (
        select(
            DocumentChunk.document_id.label("document_id"),
            func.count(DocumentChunk.id).label("chunk_count"),
        )
        .where(DocumentChunk.org_id == current_user.org_id)
        .group_by(DocumentChunk.document_id)
        .subquery()
    )

    stmt = (
        select(
            Document,
            func.coalesce(chunk_counts_subq.c.chunk_count, 0).label("chunk_count"),
        )
        .outerjoin(chunk_counts_subq, Document.id == chunk_counts_subq.c.document_id)
        .where(Document.org_id == current_user.org_id)
        .order_by(Document.created_at.desc())
    )
    result = await db.execute(stmt)
    rows = result.all()

    documents: list[DocumentResponse] = []
    for doc, chunk_count in rows:
        item = DocumentResponse.model_validate(doc)
        item.chunk_count = int(chunk_count)
        documents.append(item)

    return DocumentListResponse(documents=documents, total=len(documents))


@router.delete("/{doc_id}", response_model=DeleteDocumentResponse)
async def delete_document(
    doc_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DeleteDocumentResponse:
    """Delete a document and its cascaded chunks if owned by the current organization."""
    stmt = select(Document).where(
        Document.id == doc_id,
        Document.org_id == current_user.org_id,
    )
    result = await db.execute(stmt)
    document = result.scalar_one_or_none()
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        )

    await db.delete(document)
    await db.commit()
    await invalidate_org_cache(current_user.org_id)

    pdf_path = settings.upload_path / str(current_user.org_id) / f"{doc_id}.pdf"
    if pdf_path.exists():
        pdf_path.unlink(missing_ok=True)

    return DeleteDocumentResponse(
        message="Document deleted successfully.",
        document_id=doc_id,
    )

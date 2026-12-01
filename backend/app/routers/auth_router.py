import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    slugify,
    verify_password,
)
from app.database import get_db
from app.models import Organization, User
from app.schemas import (
    LoginRequest,
    MeResponse,
    OrganizationResponse,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)

router = APIRouter(prefix="/api/auth", tags=["Auth"])


async def _generate_unique_slug(db: AsyncSession, base_name: str) -> str:
    """Generate a unique organization slug from a display name."""
    base_slug = slugify(base_name)
    candidate = base_slug
    for _ in range(5):
        existing = await db.execute(select(Organization.id).where(Organization.slug == candidate))
        if existing.scalar_one_or_none() is None:
            return candidate
        candidate = f"{base_slug}-{secrets.token_hex(3)}"
    return f"{base_slug}-{secrets.token_hex(6)}"


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    """Register a user and create a new admin organization or join an existing one by slug."""
    normalized_email = payload.email.strip().lower()
    full_name = payload.full_name.strip()
    if not full_name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="full_name cannot be blank.",
        )

    existing_user = await db.execute(select(User.id).where(User.email == normalized_email))
    if existing_user.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email address already exists.",
        )

    org_name = payload.org_name.strip() if payload.org_name else None
    org_slug = payload.org_slug.strip().lower() if payload.org_slug else None

    if org_name:
        slug = await _generate_unique_slug(db, org_name)
        organization = Organization(name=org_name, slug=slug)
        db.add(organization)
        await db.flush()
        role = "admin"
    elif org_slug:
        org_result = await db.execute(select(Organization).where(Organization.slug == org_slug))
        organization = org_result.scalar_one_or_none()
        if organization is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Organization with slug '{org_slug}' was not found.",
            )
        role = "member"
    else:
        default_org_name = f"{full_name}'s Organization"
        slug = await _generate_unique_slug(db, default_org_name)
        organization = Organization(name=default_org_name, slug=slug)
        db.add(organization)
        await db.flush()
        role = "admin"

    user = User(
        email=normalized_email,
        hashed_password=hash_password(payload.password),
        full_name=full_name,
        role=role,
        org_id=organization.id,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    await db.refresh(organization)

    access_token = create_access_token(
        user_id=user.id,
        org_id=organization.id,
        role=user.role,
    )
    return TokenResponse(
        access_token=access_token,
        user=UserResponse.model_validate(user),
        organization=OrganizationResponse.model_validate(organization),
    )


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)) -> TokenResponse:
    """Authenticate an existing user and return a tenant-scoped JWT."""
    normalized_email = payload.email.strip().lower()
    stmt = (
        select(User)
        .options(selectinload(User.organization))
        .where(User.email == normalized_email)
    )
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(
        user_id=user.id,
        org_id=user.org_id,
        role=user.role,
    )
    return TokenResponse(
        access_token=access_token,
        user=UserResponse.model_validate(user),
        organization=OrganizationResponse.model_validate(user.organization),
    )


@router.get("/me", response_model=MeResponse)
async def get_me(current_user: User = Depends(get_current_user)) -> MeResponse:
    """Return the authenticated user and organization profile."""
    return MeResponse(
        user=UserResponse.model_validate(current_user),
        organization=OrganizationResponse.model_validate(current_user.organization),
    )

"""Authentication endpoints."""

from datetime import datetime
from typing import Dict

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.models.enums import UserRole, VerificationStatus
from shared.utils.logging import get_logger

from ..auth_utils import create_access_token, get_current_user, verify_password
from ..models import AuditLogDB, UserDB
from ..schemas import LoginRequest, LoginResponse, TokenData, UserResponse

logger = get_logger(__name__)
router = APIRouter()

# In-memory session store (in production, use Redis or similar)
active_sessions: Dict[str, datetime] = {}


async def log_audit(
    db: AsyncSession,
    user_id: str,
    action: str,
    resource: str,
    request: Request,
) -> None:
    """Log an audit entry."""
    audit_log = AuditLogDB(
        user_id=user_id,
        action=action,
        resource=resource,
        ip_address=request.client.host if request else None,
        user_agent=request.headers.get("user-agent") if request else None,
    )
    db.add(audit_log)
    await db.flush()


@router.post("/login", response_model=LoginResponse)
async def login(
    login_data: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Authenticate user and generate JWT token.

    Requirements: 2.1, 10.1
    """
    logger.info("Login attempt", email=login_data.email)
    
    # Find user by email
    result = await db.execute(select(UserDB).where(UserDB.email == login_data.email))
    user = result.scalar_one_or_none()
    
    if not user:
        logger.warning("Login failed: user not found", email=login_data.email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    
    # Verify password
    if not verify_password(login_data.password, user.password_hash):
        logger.warning("Login failed: invalid password", email=login_data.email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    
    # Check if account is active
    if not user.is_active:
        logger.warning("Login failed: account inactive", email=login_data.email)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive",
        )
    
    # Generate access token
    access_token = create_access_token(user.id, user.role)
    
    # Store session
    active_sessions[access_token] = datetime.utcnow()
    
    # Log audit entry
    await log_audit(db, user.id, "login", "auth", request)
    await db.commit()
    
    logger.info("Login successful", user_id=user.id, email=login_data.email)
    
    user_response = UserResponse(
        id=user.id,
        role=UserRole(user.role),
        first_name=user.first_name,
        last_name=user.last_name,
        date_of_birth=user.date_of_birth,
        email=user.email,
        phone_number=user.phone_number,
        email_verified=user.email_verified,
        phone_verified=user.phone_verified,
        verification_status=VerificationStatus(user.verification_status),
        is_active=user.is_active,
        created_at=user.created_at,
        updated_at=user.updated_at,
        preferred_currency=user.preferred_currency,
        emergency_contact_name=user.emergency_contact_name,
        emergency_contact_phone=user.emergency_contact_phone,
        average_rating=user.average_rating,
        total_trips=user.total_trips,
        is_available=user.is_available,
    )
    
    return LoginResponse(
        access_token=access_token,
        token_type="bearer",
        user=user_response,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    token_data: TokenData = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Logout user and invalidate session.

    Requirements: 2.1, 10.1
    """
    # Get token from authorization header
    auth_header = request.headers.get("authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:]
        
        # Remove from active sessions
        if token in active_sessions:
            del active_sessions[token]
    
    # Log audit entry
    await log_audit(db, token_data.user_id, "logout", "auth", request)
    await db.commit()
    
    logger.info("Logout successful", user_id=token_data.user_id)
    
    return None


@router.get("/me", response_model=UserResponse)
async def get_current_user_profile(
    token_data: TokenData = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get current authenticated user's profile.

    Requirements: 2.1
    """
    result = await db.execute(select(UserDB).where(UserDB.id == token_data.user_id))
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    
    return UserResponse(
        id=user.id,
        role=UserRole(user.role),
        first_name=user.first_name,
        last_name=user.last_name,
        date_of_birth=user.date_of_birth,
        email=user.email,
        phone_number=user.phone_number,
        email_verified=user.email_verified,
        phone_verified=user.phone_verified,
        verification_status=VerificationStatus(user.verification_status),
        is_active=user.is_active,
        created_at=user.created_at,
        updated_at=user.updated_at,
        preferred_currency=user.preferred_currency,
        emergency_contact_name=user.emergency_contact_name,
        emergency_contact_phone=user.emergency_contact_phone,
        average_rating=user.average_rating,
        total_trips=user.total_trips,
        is_available=user.is_available,
    )


@router.post("/refresh", response_model=LoginResponse)
async def refresh_token(
    token_data: TokenData = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Refresh access token.

    Requirements: 2.1, 10.1
    """
    # Get user from database
    result = await db.execute(select(UserDB).where(UserDB.id == token_data.user_id))
    user = result.scalar_one_or_none()
    
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )
    
    # Generate new token
    new_token = create_access_token(user.id, user.role)
    
    # Store new session
    active_sessions[new_token] = datetime.utcnow()
    
    logger.info("Token refreshed", user_id=user.id)
    
    user_response = UserResponse(
        id=user.id,
        role=UserRole(user.role),
        first_name=user.first_name,
        last_name=user.last_name,
        date_of_birth=user.date_of_birth,
        email=user.email,
        phone_number=user.phone_number,
        email_verified=user.email_verified,
        phone_verified=user.phone_verified,
        verification_status=VerificationStatus(user.verification_status),
        is_active=user.is_active,
        created_at=user.created_at,
        updated_at=user.updated_at,
        preferred_currency=user.preferred_currency,
        emergency_contact_name=user.emergency_contact_name,
        emergency_contact_phone=user.emergency_contact_phone,
        average_rating=user.average_rating,
        total_trips=user.total_trips,
        is_available=user.is_available,
    )
    
    return LoginResponse(
        access_token=new_token,
        token_type="bearer",
        user=user_response,
    )

"""User registration and profile management endpoints."""

import uuid
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.models.enums import UserRole, VerificationStatus
from shared.utils.logging import get_logger

from ..auth_utils import get_current_user, hash_password
from ..models import AuditLogDB, UserDB
from ..schemas import (
    CustomerRegistrationRequest,
    DriverRegistrationRequest,
    TokenData,
    UserResponse,
    UserUpdateRequest,
)

logger = get_logger(__name__)
router = APIRouter()


def validate_age(date_of_birth: date, minimum_age: int) -> None:
    """Validate user age meets minimum requirement.

    Args:
        date_of_birth: User's date of birth
        minimum_age: Minimum required age

    Raises:
        HTTPException: If user is too young
    """
    today = date.today()
    age = today.year - date_of_birth.year - ((today.month, today.day) < (date_of_birth.month, date_of_birth.day))
    
    if age < minimum_age:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"User must be at least {minimum_age} years old",
        )


async def log_audit(
    db: AsyncSession,
    user_id: str,
    action: str,
    resource: str,
    details: Optional[dict] = None,
    request: Optional[Request] = None,
) -> None:
    """Log an audit entry.

    Args:
        db: Database session
        user_id: User ID performing the action
        action: Action performed
        resource: Resource accessed
        details: Additional details
        request: HTTP request object
    """
    audit_log = AuditLogDB(
        user_id=user_id,
        action=action,
        resource=resource,
        details=details,
        ip_address=request.client.host if request else None,
        user_agent=request.headers.get("user-agent") if request else None,
    )
    db.add(audit_log)
    await db.flush()


@router.post("/register/customer", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register_customer(
    request_data: CustomerRegistrationRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Register a new customer.

    Requirements: 2.1, 2.2
    """
    logger.info("Customer registration attempt", email=request_data.email)
    
    # Validate age (minimum 18 for customers)
    validate_age(request_data.date_of_birth, 18)
    
    # Check if email already exists
    result = await db.execute(select(UserDB).where(UserDB.email == request_data.email))
    if result.scalar_one_or_none():
        logger.warning("Registration failed: email already exists", email=request_data.email)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )
    
    # Check if phone number already exists
    result = await db.execute(select(UserDB).where(UserDB.phone_number == request_data.phone_number))
    if result.scalar_one_or_none():
        logger.warning("Registration failed: phone already exists", phone=request_data.phone_number)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Phone number already registered",
        )
    
    # Validate government ID expiry
    if request_data.government_id.expiry_date and request_data.government_id.expiry_date < date.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Government ID has expired",
        )
    
    # Create user
    user_id = str(uuid.uuid4())
    password_hash = hash_password(request_data.password)
    
    user = UserDB(
        id=user_id,
        role=UserRole.CUSTOMER.value,
        first_name=request_data.first_name,
        last_name=request_data.last_name,
        date_of_birth=request_data.date_of_birth,
        email=request_data.email,
        phone_number=request_data.phone_number,
        email_verified=False,
        phone_verified=False,
        government_id=request_data.government_id.model_dump(mode='json'),
        verification_status=VerificationStatus.PENDING.value,
        password_hash=password_hash,
        preferred_currency=request_data.preferred_currency,
        emergency_contact_name=request_data.emergency_contact_name,
        emergency_contact_phone=request_data.emergency_contact_phone,
    )
    
    db.add(user)
    await db.flush()
    
    # Log audit entry
    await log_audit(
        db,
        user_id,
        "register",
        "user",
        {"role": "customer"},
        request,
    )
    
    await db.commit()
    
    logger.info("Customer registered successfully", user_id=user_id, email=request_data.email)
    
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
    )


@router.post("/register/driver", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register_driver(
    request_data: DriverRegistrationRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Register a new driver.

    Requirements: 2.1, 2.2
    """
    logger.info("Driver registration attempt", email=request_data.email)
    
    # Validate age (minimum 21 for drivers)
    validate_age(request_data.date_of_birth, 21)
    
    # Check if email already exists
    result = await db.execute(select(UserDB).where(UserDB.email == request_data.email))
    if result.scalar_one_or_none():
        logger.warning("Registration failed: email already exists", email=request_data.email)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )
    
    # Check if phone number already exists
    result = await db.execute(select(UserDB).where(UserDB.phone_number == request_data.phone_number))
    if result.scalar_one_or_none():
        logger.warning("Registration failed: phone already exists", phone=request_data.phone_number)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Phone number already registered",
        )
    
    # Validate document expiry dates
    if request_data.government_id.expiry_date and request_data.government_id.expiry_date < date.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Government ID has expired",
        )
    
    if request_data.drivers_license.expiry_date and request_data.drivers_license.expiry_date < date.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Driver's license has expired",
        )
    
    if request_data.vehicle_registration.expiry_date and request_data.vehicle_registration.expiry_date < date.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Vehicle registration has expired",
        )
    
    if request_data.insurance.expiry_date < date.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Insurance has expired",
        )
    
    # Create user
    user_id = str(uuid.uuid4())
    password_hash = hash_password(request_data.password)
    
    user = UserDB(
        id=user_id,
        role=UserRole.DRIVER.value,
        first_name=request_data.first_name,
        last_name=request_data.last_name,
        date_of_birth=request_data.date_of_birth,
        email=request_data.email,
        phone_number=request_data.phone_number,
        email_verified=False,
        phone_verified=False,
        government_id=request_data.government_id.model_dump(mode='json'),
        verification_status=VerificationStatus.PENDING.value,
        password_hash=password_hash,
        drivers_license=request_data.drivers_license.model_dump(mode='json'),
        vehicle_registration=request_data.vehicle_registration.model_dump(mode='json'),
        insurance=request_data.insurance.model_dump(mode='json'),
        total_trips=0,
        is_available=False,
    )
    
    db.add(user)
    await db.flush()
    
    # Log audit entry
    await log_audit(
        db,
        user_id,
        "register",
        "user",
        {"role": "driver"},
        request,
    )
    
    await db.commit()
    
    logger.info("Driver registered successfully", user_id=user_id, email=request_data.email)
    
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
        average_rating=user.average_rating,
        total_trips=user.total_trips,
        is_available=user.is_available,
    )


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: str,
    request: Request,
    token_data: TokenData = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get user profile by ID.

    Requirements: 2.1, 10.3
    """
    # Users can only access their own profile (or admins can access any)
    if token_data.user_id != user_id and token_data.role != UserRole.ADMIN:
        logger.warning("Unauthorized profile access attempt", requester=token_data.user_id, target=user_id)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this profile",
        )
    
    result = await db.execute(select(UserDB).where(UserDB.id == user_id))
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    
    # Log audit entry
    await log_audit(
        db,
        token_data.user_id,
        "read",
        f"user:{user_id}",
        None,
        request,
    )
    await db.commit()
    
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


@router.put("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: str,
    update_data: UserUpdateRequest,
    request: Request,
    token_data: TokenData = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update user profile.

    Requirements: 2.1, 10.3
    """
    # Users can only update their own profile
    if token_data.user_id != user_id:
        logger.warning("Unauthorized profile update attempt", requester=token_data.user_id, target=user_id)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to update this profile",
        )
    
    result = await db.execute(select(UserDB).where(UserDB.id == user_id))
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    
    # Update fields
    update_dict = update_data.model_dump(exclude_unset=True)
    
    # Check if phone number is being changed and if it's already taken
    if "phone_number" in update_dict and update_dict["phone_number"] != user.phone_number:
        result = await db.execute(
            select(UserDB).where(
                UserDB.phone_number == update_dict["phone_number"],
                UserDB.id != user_id,
            )
        )
        if result.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Phone number already in use",
            )
        # Reset phone verification if phone number changed
        user.phone_verified = False
    
    for field, value in update_dict.items():
        setattr(user, field, value)
    
    await db.flush()
    
    # Log audit entry
    await log_audit(
        db,
        token_data.user_id,
        "update",
        f"user:{user_id}",
        {"fields": list(update_dict.keys())},
        request,
    )
    
    await db.commit()
    
    logger.info("User profile updated", user_id=user_id, fields=list(update_dict.keys()))
    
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

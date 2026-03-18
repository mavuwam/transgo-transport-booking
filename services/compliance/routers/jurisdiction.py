"""Jurisdiction rules, service availability, and privacy policy endpoints."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shared.database.base import get_db
from shared.utils.logging import get_logger

from ..models import JurisdictionRuleDB, PrivacyPolicyDB
from ..schemas import (
    JurisdictionRuleResponse,
    ServiceAvailabilityResponse,
    PrivacyPolicyResponse,
    RegulatoryAlertResponse,
)

router = APIRouter()
logger = get_logger(__name__)

# Default jurisdiction rules (seeded on first access)
DEFAULT_RULES = {
    "US": {"framework": "FTC/State", "max_hours": 12.0, "consent": False, "retention": 7},
    "EU": {"framework": "GDPR", "max_hours": 10.0, "consent": True, "retention": 5},
    "UK": {"framework": "UK-GDPR", "max_hours": 10.0, "consent": True, "retention": 6},
    "JP": {"framework": "APPI", "max_hours": 13.0, "consent": True, "retention": 5},
    "BR": {"framework": "LGPD", "max_hours": 10.0, "consent": True, "retention": 5},
    "AU": {"framework": "Privacy Act", "max_hours": 12.0, "consent": False, "retention": 7},
}

BLOCKED_JURISDICTIONS = {"KP", "SY", "IR"}


@router.get("/regulations/{jurisdiction}", response_model=JurisdictionRuleResponse)
async def get_regulations(jurisdiction: str, db: AsyncSession = Depends(get_db)):
    """Get compliance regulations for a jurisdiction."""
    jurisdiction = jurisdiction.upper()

    result = await db.execute(
        select(JurisdictionRuleDB).where(JurisdictionRuleDB.jurisdiction == jurisdiction)
    )
    rule = result.scalar_one_or_none()

    if rule:
        return JurisdictionRuleResponse(
            jurisdiction=rule.jurisdiction,
            regulation_framework=rule.regulation_framework,
            max_driver_hours=rule.max_driver_hours,
            min_customer_age=rule.min_customer_age,
            min_driver_age=rule.min_driver_age,
            service_available=rule.service_available,
            requires_dashcam_consent=rule.requires_dashcam_consent,
            data_retention_years=rule.data_retention_years,
        )

    # Return defaults if available
    defaults = DEFAULT_RULES.get(jurisdiction)
    if defaults:
        return JurisdictionRuleResponse(
            jurisdiction=jurisdiction,
            regulation_framework=defaults["framework"],
            max_driver_hours=defaults["max_hours"],
            min_customer_age=18,
            min_driver_age=21,
            service_available=jurisdiction not in BLOCKED_JURISDICTIONS,
            requires_dashcam_consent=defaults["consent"],
            data_retention_years=defaults["retention"],
        )

    # Unknown jurisdiction - return conservative defaults
    return JurisdictionRuleResponse(
        jurisdiction=jurisdiction,
        regulation_framework="Unknown",
        max_driver_hours=10.0,
        min_customer_age=18,
        min_driver_age=21,
        service_available=jurisdiction not in BLOCKED_JURISDICTIONS,
        requires_dashcam_consent=True,
        data_retention_years=7,
    )


@router.get("/service-available/{jurisdiction}", response_model=ServiceAvailabilityResponse)
async def check_service_availability(jurisdiction: str):
    """Check if service is available in a jurisdiction."""
    jurisdiction = jurisdiction.upper()

    if jurisdiction in BLOCKED_JURISDICTIONS:
        return ServiceAvailabilityResponse(
            jurisdiction=jurisdiction,
            service_available=False,
            reason="Service not available in this jurisdiction due to regulatory restrictions",
        )

    return ServiceAvailabilityResponse(
        jurisdiction=jurisdiction,
        service_available=True,
    )


@router.get("/privacy-policy/{language}", response_model=PrivacyPolicyResponse)
async def get_privacy_policy(language: str, db: AsyncSession = Depends(get_db)):
    """Get privacy policy in specified language."""
    language = language.lower()

    result = await db.execute(
        select(PrivacyPolicyDB).where(PrivacyPolicyDB.language == language)
    )
    policy = result.scalar_one_or_none()

    if policy:
        return PrivacyPolicyResponse(
            language=policy.language,
            version=policy.version,
            content=policy.content,
            effective_date=policy.effective_date,
        )

    # Return default English policy
    return PrivacyPolicyResponse(
        language=language,
        version="1.0.0",
        content="Privacy policy content for the transport booking platform. "
                "We collect and process personal data in accordance with applicable data protection laws. "
                "For full details, please contact our data protection officer.",
        effective_date=datetime(2025, 1, 1),
    )


@router.get("/regulatory-alerts/{jurisdiction}")
async def get_regulatory_alerts(jurisdiction: str):
    """Get pending regulatory change alerts for a jurisdiction."""
    # Simulated alerts - in production, these would come from a monitoring system
    return {
        "jurisdiction": jurisdiction.upper(),
        "alerts": [],
        "message": "No pending regulatory changes",
    }

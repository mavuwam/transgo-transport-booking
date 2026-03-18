"""Privacy compliance rules for dashcam recording by jurisdiction."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class JurisdictionRules:
    """Recording rules for a specific jurisdiction."""
    jurisdiction: str
    recording_allowed: bool
    cabin_recording_allowed: bool
    consent_required: bool
    consent_type: str  # explicit / implicit / not_required
    data_retention_max_days: Optional[int]
    notes: str


# Jurisdiction-based recording rules
JURISDICTION_RULES: dict[str, JurisdictionRules] = {
    "US": JurisdictionRules(
        jurisdiction="US",
        recording_allowed=True,
        cabin_recording_allowed=True,
        consent_required=False,
        consent_type="implicit",
        data_retention_max_days=None,
        notes="Federal level: generally allowed. State laws may vary.",
    ),
    "US-CA": JurisdictionRules(
        jurisdiction="US-CA",
        recording_allowed=True,
        cabin_recording_allowed=True,
        consent_required=True,
        consent_type="explicit",
        data_retention_max_days=None,
        notes="California requires all-party consent for audio recording.",
    ),
    "EU": JurisdictionRules(
        jurisdiction="EU",
        recording_allowed=True,
        cabin_recording_allowed=True,
        consent_required=True,
        consent_type="explicit",
        data_retention_max_days=90,
        notes="GDPR applies. Explicit consent required. Data minimization principle.",
    ),
    "UK": JurisdictionRules(
        jurisdiction="UK",
        recording_allowed=True,
        cabin_recording_allowed=True,
        consent_required=True,
        consent_type="explicit",
        data_retention_max_days=90,
        notes="UK GDPR applies. Similar to EU rules.",
    ),
    "JP": JurisdictionRules(
        jurisdiction="JP",
        recording_allowed=True,
        cabin_recording_allowed=False,
        consent_required=True,
        consent_type="explicit",
        data_retention_max_days=60,
        notes="Cabin recording restricted. Privacy laws strict.",
    ),
    "BR": JurisdictionRules(
        jurisdiction="BR",
        recording_allowed=True,
        cabin_recording_allowed=True,
        consent_required=True,
        consent_type="explicit",
        data_retention_max_days=None,
        notes="LGPD applies. Consent required for personal data.",
    ),
    "DEFAULT": JurisdictionRules(
        jurisdiction="DEFAULT",
        recording_allowed=True,
        cabin_recording_allowed=True,
        consent_required=False,
        consent_type="not_required",
        data_retention_max_days=None,
        notes="Default rules. Forward-facing recording generally permitted.",
    ),
}


def get_jurisdiction_rules(jurisdiction: str) -> JurisdictionRules:
    """Get recording rules for a jurisdiction."""
    return JURISDICTION_RULES.get(jurisdiction, JURISDICTION_RULES["DEFAULT"])


def is_recording_allowed(jurisdiction: str, camera_type: str = "forward") -> bool:
    """Check if recording is allowed in a jurisdiction for a camera type."""
    rules = get_jurisdiction_rules(jurisdiction)
    if not rules.recording_allowed:
        return False
    if camera_type == "cabin" and not rules.cabin_recording_allowed:
        return False
    return True


def requires_consent(jurisdiction: str) -> bool:
    """Check if explicit consent is required in a jurisdiction."""
    rules = get_jurisdiction_rules(jurisdiction)
    return rules.consent_required

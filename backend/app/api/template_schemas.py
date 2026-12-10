"""
Strict Pydantic v2 Schemas for Product A Public Business Configuration and Shared Validation Helpers.
"""
import re
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator, model_validator

HEX_COLOR_REGEX = re.compile(r"^#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")

DANGEROUS_PATTERNS = [
    re.compile(r"<\s*script", re.IGNORECASE),
    re.compile(r"javascript\s*:", re.IGNORECASE),
    re.compile(r"on\w+\s*=", re.IGNORECASE),
    re.compile(r"<\s*style", re.IGNORECASE),
    re.compile(r"<\s*iframe", re.IGNORECASE),
    re.compile(r"eval\s*\(", re.IGNORECASE),
    re.compile(r"expression\s*\(", re.IGNORECASE),
]


def validate_no_injection(value: Any, field_name: str = "field") -> None:
    """Recursively checks that strings do not contain executable script or style tags."""
    if isinstance(value, str):
        for pattern in DANGEROUS_PATTERNS:
            if pattern.search(value):
                raise ValueError(f"Unsafe content detected in {field_name}: executable code or arbitrary HTML/CSS is forbidden.")
    elif isinstance(value, dict):
        for k, v in value.items():
            validate_no_injection(k, f"{field_name}.key")
            validate_no_injection(v, f"{field_name}[{k}]")
    elif isinstance(value, list):
        for i, item in enumerate(value):
            validate_no_injection(item, f"{field_name}[{i}]")


class UpdateBusinessConfigRequest(BaseModel):
    logo_url: Optional[str] = None
    cover_image_url: Optional[str] = None
    primary_accent: Optional[str] = None
    custom_topics: Optional[List[Dict[str, Any]]] = None
    localized_content: Optional[Dict[str, Any]] = None
    google_review_url: Optional[str] = None
    default_language: Optional[str] = Field(default=None, max_length=20)

    @field_validator("default_language")
    @classmethod
    def validate_default_lang(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return None
        cleaned = str(v).strip().lower()
        mapping = {
            "auto": "auto",
            "en": "english",
            "english": "english",
            "hi": "hindi",
            "hindi": "hindi",
            "gu": "gujarati",
            "gujarati": "gujarati",
        }
        if cleaned not in mapping:
            raise ValueError(f"Unsupported default_language '{v}'. Expected auto, english, hindi, or gujarati.")
        return mapping[cleaned]

    @field_validator("google_review_url")
    @classmethod
    def validate_google_url(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return v
        from backend.app.core.tenants.google_reviews import validate_google_review_url
        return validate_google_review_url(str(v), allow_empty=True)

    @field_validator("primary_accent")
    @classmethod
    def validate_accent(cls, v: Optional[str]) -> Optional[str]:
        if v and not HEX_COLOR_REGEX.match(v.strip()):
            raise ValueError(f"Invalid primary accent HEX color: '{v}'")
        return v.strip().lower() if v else v

    @model_validator(mode="after")
    def validate_no_xss(self) -> "UpdateBusinessConfigRequest":
        if self.custom_topics:
            validate_no_injection(self.custom_topics, "custom_topics")
        if self.localized_content:
            validate_no_injection(self.localized_content, "localized_content")
        return self


class PublicBusinessConfigResponse(BaseModel):
    businessId: str
    businessName: str
    category: str
    googleReviewUrl: str
    antiGatingCompliant: bool = True
    industry: Dict[str, Any]
    template: Dict[str, Any]
    theme: Dict[str, Any]
    layout: Dict[str, Any] = Field(default_factory=dict)
    components: List[str] = Field(default_factory=list)
    topics: List[Dict[str, Any]]
    catalogItems: List[Dict[str, Any]] = Field(default_factory=list)
    ratingLabels: Dict[str, Any]
    experienceLabels: Dict[str, Any]
    localizedContent: Dict[str, Any]
    defaultLanguage: str = "auto"
    branding: Dict[str, Any] = Field(default_factory=dict)
    industryVisual: Dict[str, Any] = Field(default_factory=dict)
    studioVersion: Optional[int] = None
    compatibility_flags: Optional[Dict[str, Any]] = None
    customer_session: Optional[Dict[str, Any]] = None

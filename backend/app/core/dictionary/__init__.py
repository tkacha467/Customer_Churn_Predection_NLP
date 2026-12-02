"""
Product A — Structured Multilingual & Multi-Industry Dictionary Engine (AHRE).
Reused identically by AHRE DICTIONARY_MODE fallback and LocalLLMProvider.
"""

from backend.app.core.dictionary.engine import (
    compose_dictionary_ideas,
    compose_dictionary_review,
    normalize_language_with_status,
    validate_dictionary_composition,
)

__all__ = [
    "compose_dictionary_ideas",
    "compose_dictionary_review",
    "normalize_language_with_status",
    "validate_dictionary_composition",
]

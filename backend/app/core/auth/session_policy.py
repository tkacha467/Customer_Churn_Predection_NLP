"""Centralized, validated server-side session policies for Super Admin and Client Admin."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Literal

SessionScope = Literal["admin", "owner"]


def _read_int_env(name: str, default: int, *, min_value: int, max_value: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got {raw!r}") from exc
    if value < min_value or value > max_value:
        raise ValueError(f"{name} must be between {min_value} and {max_value}, got {value}")
    return value


@dataclass(frozen=True)
class SessionPolicy:
    scope: SessionScope
    inactivity_timeout_seconds: int
    absolute_lifetime_seconds: int
    warning_seconds: int
    activity_throttle_seconds: int
    persistent_login: bool = False
    remember_me: bool = False

    def clamp_inactivity_deadline(self, now: float, absolute_expires_at: float) -> float:
        return min(now + self.inactivity_timeout_seconds, absolute_expires_at)


def get_session_policy(scope: str) -> SessionPolicy:
    """Return validated session policy for 'admin' (Super Admin) or 'owner' (Client Admin)."""
    norm_scope: SessionScope = "admin" if scope == "admin" else "owner"
    warning_seconds = _read_int_env("VAJRA_SESSION_WARNING_SECONDS", 60, min_value=10, max_value=300)
    throttle_seconds = _read_int_env("VAJRA_SESSION_ACTIVITY_THROTTLE_SECONDS", 30, min_value=5, max_value=120)

    if norm_scope == "admin":
        inactivity = _read_int_env(
            "VAJRA_ADMIN_INACTIVITY_TIMEOUT_SECONDS", 5 * 60, min_value=30, max_value=3600
        )
        absolute = _read_int_env(
            "VAJRA_ADMIN_ABSOLUTE_LIFETIME_SECONDS", 60 * 60, min_value=60, max_value=86400
        )
    else:
        inactivity = _read_int_env(
            "VAJRA_CLIENT_INACTIVITY_TIMEOUT_SECONDS", 15 * 60, min_value=30, max_value=86400
        )
        absolute = _read_int_env(
            "VAJRA_CLIENT_ABSOLUTE_LIFETIME_SECONDS", 8 * 60 * 60, min_value=60, max_value=86400 * 7
        )

    if absolute < inactivity:
        raise ValueError(
            f"Absolute session lifetime ({absolute}s) must be >= inactivity timeout ({inactivity}s) for scope '{norm_scope}'."
        )

    return SessionPolicy(
        scope=norm_scope,
        inactivity_timeout_seconds=inactivity,
        absolute_lifetime_seconds=absolute,
        warning_seconds=min(warning_seconds, max(10, inactivity - 5)),
        activity_throttle_seconds=throttle_seconds,
        persistent_login=False,
        remember_me=False,
    )

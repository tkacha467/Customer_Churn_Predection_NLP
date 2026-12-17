"""Regression checks for AdminRecovery.jsx HTTP error message mapping."""

from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
ADMIN_RECOVERY_JSX = REPO_ROOT / "NastaGhar" / "frontend" / "src" / "components" / "admin" / "AdminRecovery.jsx"


def test_admin_recovery_400_distinguishes_request_from_reset():
    """Initial OTP request 400 must not show 'Invalid or expired code'."""
    src = ADMIN_RECOVERY_JSX.read_text(encoding="utf-8")
    assert "res.status === 400" in src
    assert "reset\n            ? 'Invalid or expired code. Request a new code after five failed attempts.'" in src
    assert "'Invalid recovery request. Please check your connection and try again.'" in src


def test_admin_recovery_handles_403_422_429_and_5xx_distinctly():
    """Recovery UI must distinguish origin/HTTPS, validation, throttling, and backend/SMTP failures."""
    src = ADMIN_RECOVERY_JSX.read_text(encoding="utf-8")
    assert "res.status === 403" in src
    assert "Secure HTTPS connection and authorized origin are required." in src
    assert "res.status === 422" in src
    assert "Enter six digits and a password of 12 to 256 characters." in src
    assert "res.status === 429" in src
    assert "Retry-After" in src
    assert "res.status === 503 || res.status >= 500" in src
    assert "Password recovery is unavailable or email delivery failed. Please try again later." in src

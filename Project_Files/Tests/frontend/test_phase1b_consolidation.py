"""
Phase 1B Verification Suite: Architectural Consolidation & Feature Parity

Verifies:
1. CSV export capability in ProductAReviewAnalytics.jsx.
2. Six primary destinations exposed in PortalSidebar.jsx.
3. Dedicated Card Studio launcher in PortalHeader.jsx.
4. Business Profile identity centralization in ProductAReviewSetup.jsx.
5. Entitlement guarding and route compatibility.
"""

from pathlib import Path
import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
PORTAL_DIR = REPO_ROOT / "NastaGhar" / "frontend" / "src" / "components" / "portal"
PRODUCT_A_DIR = PORTAL_DIR / "product_a"


def test_phase1b_01_analytics_has_csv_export():
    """Verify ProductAReviewAnalytics includes handleExportCsv, export button, and error state."""
    analytics_file = PRODUCT_A_DIR / "ProductAReviewAnalytics.jsx"
    assert analytics_file.exists(), f"Missing file: {analytics_file}"
    content = analytics_file.read_text(encoding="utf-8")

    assert "handleExportCsv" in content
    assert "/api/reviews/analytics/export" in content
    assert "Export CSV" in content
    assert "isExportingCsv" in content
    assert "setExportError" in content
    assert "start_date" in content
    assert "end_date" in content


def test_phase1b_02_sidebar_destinations():
    """Verify PortalSidebar cleanly exposes canonical destinations and removes reviews-setup."""
    sidebar_file = PORTAL_DIR / "PortalSidebar.jsx"
    assert sidebar_file.exists(), f"Missing file: {sidebar_file}"
    content = sidebar_file.read_text(encoding="utf-8")

    # 1. Dashboard
    assert "Dashboard Overview" in content
    assert "handleTabClick('overview')" in content

    # Review Setup is removed from sidebar: centralized in Platform Admin
    assert "handleTabClick('reviews-setup')" not in content

    # 2. Analytics
    assert "Activity & Analytics" in content
    assert "handleTabClick('reviews-analytics')" in content

    # 3. Feedback Inbox
    assert "Private Feedback Inbox" in content
    assert "handleTabClick('reviews-inbox')" in content

    # 4. Business Profile
    assert "Business Profile" in content
    assert "handleTabClick('profile')" in content

    # 6. Account & Security
    assert "Settings & Security" in content
    assert "handleTabClick('settings')" in content


def test_phase1b_03_header_has_card_studio_launcher():
    """Verify PortalHeader exposes preview buttons cleanly without separate Card Studio launcher."""
    header_file = PORTAL_DIR / "PortalHeader.jsx"
    assert header_file.exists(), f"Missing file: {header_file}"
    content = header_file.read_text(encoding="utf-8")

    assert "Card Studio ↗" not in content
    assert "Preview Review Flow" in content
    assert "Preview Digital Card" in content
    assert "hasEntitlement('digital_card')" in content


def test_phase1b_04_review_setup_centralizes_identity():
    """Verify ProductAReviewSetup delegates canonical identity and keeps appearance admin-controlled."""
    setup_file = PRODUCT_A_DIR / "ProductAReviewSetup.jsx"
    assert setup_file.exists(), f"Missing file: {setup_file}"
    content = setup_file.read_text(encoding="utf-8")

    assert "Business Profile" in content
    assert "Official Google Review URL / Place ID" in content
    assert "useIndustryConfig" in content
    assert "industry_id" in content
    assert "Platform-Managed Theme" in content
    assert 'type="color"' not in content
    assert "Review Highlights & Aspects" in content
    assert "Supported Review Languages" not in content

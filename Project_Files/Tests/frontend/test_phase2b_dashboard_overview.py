"""
test_phase2b_dashboard_overview.py
==================================
Unit and contract tests for Product A Owner Portal Phase 2B Task 1:
Dashboard Overview component structure, KPI integrity, and navigation.
"""

from pathlib import Path
import pytest

PORTAL_DIR = Path(__file__).resolve().parents[3] / "NastaGhar" / "frontend" / "src" / "components" / "portal"
PRODUCT_A_DIR = PORTAL_DIR / "product_a"


def test_dashboard_overview_component_file_exists():
    """Verify that ProductADashboardOverview.jsx is created in the product_a directory."""
    component_file = PRODUCT_A_DIR / "ProductADashboardOverview.jsx"
    assert component_file.exists(), f"Missing {component_file}"
    content = component_file.read_text(encoding="utf-8")
    assert "export function ProductADashboardOverview" in content


def test_dashboard_overview_four_kpi_cards():
    """Verify all 4 required KPI cards with exact labels and data bindings exist."""
    component_file = PRODUCT_A_DIR / "ProductADashboardOverview.jsx"
    content = component_file.read_text(encoding="utf-8")

    # 1. QR Sessions
    assert "QR Sessions" in content
    assert "qr_scans" in content
    assert "Customers who opened your review experience." in content

    # 2. Review Drafts Created
    assert "Review Drafts Created" in content
    assert "total_generations" in content
    assert "Customers who created a review draft." in content

    # 3. Google Review Link Clicks
    assert "Google Review Link Clicks" in content
    assert "google_clicks" in content
    assert "Customers redirected to Google Reviews." in content

    # 4. Draft-to-Link Conversion
    assert "Draft-to-Link Conversion" in content
    assert "conversion_rate_percent" in content
    assert "Share of drafts that continued to Google Reviews." in content


def test_dashboard_overview_data_integrity_disclaimer():
    """Verify prominent data integrity notice strictly abiding by AGENTS.md invariant."""
    component_file = PRODUCT_A_DIR / "ProductADashboardOverview.jsx"
    content = component_file.read_text(encoding="utf-8")

    assert "Data Integrity Notice" in content
    assert "Review-system usage reflects digital review assistant interactions" in content
    assert "never be represented as actual dining footfall" in content
    assert "Google Review link clicks represent customer journeys directed to Google Maps" in content
    assert "do not represent confirmed published reviews" in content


def test_dashboard_overview_activity_trend_and_recent_feed():
    """Verify daily activity trend bar chart and recent customer activity timeline."""
    component_file = PRODUCT_A_DIR / "ProductADashboardOverview.jsx"
    content = component_file.read_text(encoding="utf-8")

    assert "Daily Review Activity" in content
    assert "calendar_heatmap" in content
    assert "vraja-trend-bar-fill" in content
    assert "Recent Activity" in content
    assert "recent_activity" in content
    assert "vraja-activity-item" in content
    assert "All customer digital interactions (QR scans, drafts, ratings & redirects)" in content
    assert "total interactions" in content
    assert "daysToShow = 30" in content
    assert "daysToShow = 7" in content


def test_dashboard_overview_four_navigation_shortcuts():
    """Verify all 4 navigation shortcuts route to canonical owner tabs and Review Setup is removed."""
    component_file = PRODUCT_A_DIR / "ProductADashboardOverview.jsx"
    content = component_file.read_text(encoding="utf-8")

    assert "onNavigateTab?.('reviews-setup')" not in content
    assert "onNavigateTab?.('reviews-analytics')" in content
    assert "onNavigateTab?.('reviews-inbox')" in content
    assert "onNavigateTab?.('profile')" in content
    assert "onNavigateTab?.('settings')" in content


def test_dashboard_overview_period_selector():
    """Verify 7d, 30d, all period selector controls."""
    component_file = PRODUCT_A_DIR / "ProductADashboardOverview.jsx"
    content = component_file.read_text(encoding="utf-8")

    assert "selectedPeriod === '7d'" in content
    assert "selectedPeriod === '30d'" in content
    assert "selectedPeriod === 'all'" in content
    assert "Last 7 Days" in content
    assert "Last 30 Days" in content
    assert "All Time" in content


def test_unified_portal_mounts_dashboard_overview():
    """Verify UnifiedClientPortal mounts ProductADashboardOverview on overview tab."""
    portal_file = PORTAL_DIR / "UnifiedClientPortal.jsx"
    content = portal_file.read_text(encoding="utf-8")

    assert "import { ProductADashboardOverview } from './product_a/ProductADashboardOverview';" in content
    assert "<ProductADashboardOverview" in content
    assert "activeTab === 'overview'" in content


def test_dashboard_conversion_and_volume_semantics():
    """
    Verify conversion semantics:
    1. Verified funnel displays 'Draft-to-Link Conversion' and 'Share of drafts that continued to Google Reviews.'.
    2. Incomplete historical tracking displays 'Google Clicks / Drafts' and discloses that historical records lack session-level tracking.
    """
    component_file = PRODUCT_A_DIR / "ProductADashboardOverview.jsx"
    content = component_file.read_text(encoding="utf-8")

    # Both semantic paths supported conditionally based on eligible_generation_sessions
    assert "isVerifiedFunnel ? 'Draft-to-Link Conversion' : 'Google Clicks / Drafts'" in content or (
        "Draft-to-Link Conversion" in content and "Google Clicks / Drafts" in content
    )
    assert "Historical records lack session-level tracking for verified conversion." in content
    assert "Volume ratio of Google link clicks to drafts created." in content
    assert "Share of drafts that continued to Google Reviews." in content


def test_dashboard_chart_layout_and_balanced_grid():
    """Verify that CSS uses minmax(0, ...) to prevent grid blowout and excessive chart card height."""
    css_file = PORTAL_DIR / "UnifiedPortal.css"
    content = css_file.read_text(encoding="utf-8")

    assert "grid-template-columns: minmax(0, 3fr) minmax(0, 2fr);" in content
    assert ".vraja-trend-chart-wrap" in content
    assert ".vraja-trend-bar-col" in content


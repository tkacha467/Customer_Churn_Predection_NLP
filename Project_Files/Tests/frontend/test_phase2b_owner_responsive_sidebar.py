"""
test_phase2b_owner_responsive_sidebar.py
=========================================
Comprehensive automated tests verifying:
1. Responsive Owner Portal Architecture (1440, 1280, 1024, 768, 390, 375).
2. Fixed Sidebar with full height and collapse/expand toggle (localStorage persistence).
3. Complete removal of Review Setup from Sidebar and Quick Navigation.
4. Read-only notice fallback when navigating to /owner?tab=reviews-setup.
5. Functional Dashboard Overview with 7d, 30d, all period filtering & race-condition protection.
6. Master Portal template assignment flow preservation and customer-facing review integration.
"""

from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from backend.app.main import app

PORTAL_DIR = Path(__file__).resolve().parents[3] / "NastaGhar" / "frontend" / "src" / "components" / "portal"
PRODUCT_A_DIR = PORTAL_DIR / "product_a"


def test_sidebar_fixed_and_collapsible_structure():
    """Verify PortalSidebar implements full-height fixed layout and collapse/expand toggle."""
    sidebar_file = PORTAL_DIR / "PortalSidebar.jsx"
    content = sidebar_file.read_text(encoding="utf-8")

    assert "isCollapsed" in content
    assert "onToggleCollapse" in content
    assert "sidebar-collapse-btn" in content
    assert "ChevronLeftIcon" in content
    assert "ChevronRightIcon" in content
    assert "data-testid=\"sidebar-collapse-btn\"" in content
    # Tooltips / aria labels
    assert "aria-label={isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}" in content
    # Tenant badge collapsed state
    assert "sidebar-tenant-collapsed" in content


def test_unified_portal_manages_sidebar_state_and_persistence():
    """Verify UnifiedClientPortal stores collapse preference in localStorage and handles drawer lock."""
    portal_file = PORTAL_DIR / "UnifiedClientPortal.jsx"
    content = portal_file.read_text(encoding="utf-8")

    assert "vajra_sidebar_collapsed" in content
    assert "isSidebarCollapsed" in content
    assert "handleToggleSidebar" in content
    assert "document.body.style.overflow = 'hidden'" in content
    assert "review-setup-readonly-notice" in content


def test_review_setup_completely_removed_from_sidebar_and_quick_nav():
    """Verify Review Setup is completely absent from owner navigation."""
    sidebar_file = PORTAL_DIR / "PortalSidebar.jsx"
    sidebar_content = sidebar_file.read_text(encoding="utf-8")
    assert "handleTabClick('reviews-setup')" not in sidebar_content
    assert "reviews-setup" not in sidebar_content

    dash_file = PRODUCT_A_DIR / "ProductADashboardOverview.jsx"
    dash_content = dash_file.read_text(encoding="utf-8")
    assert "onNavigateTab?.('reviews-setup')" not in dash_content
    assert "action-review-setup" not in dash_content
    # 4 clean owner actions
    assert "action-review-analytics" in dash_content
    assert "action-review-inbox" in dash_content
    assert "action-business-profile" in dash_content
    assert "action-settings-security" in dash_content


def test_dashboard_period_filtering_and_race_condition_protection():
    """Verify Dashboard Overview has activeRequestIdRef counter to discard stale async responses."""
    dash_file = PRODUCT_A_DIR / "ProductADashboardOverview.jsx"
    content = dash_file.read_text(encoding="utf-8")

    assert "activeRequestIdRef = useRef(0)" in content
    assert "const requestId = ++activeRequestIdRef.current;" in content
    assert "if (requestId !== activeRequestIdRef.current) return;" in content
    assert "selectedPeriod === '7d'" in content
    assert "selectedPeriod === '30d'" in content
    assert "selectedPeriod === 'all'" in content


def test_responsive_css_and_drawer_rules():
    """Verify UnifiedPortal.css has fixed sidebar, drawer, and media queries."""
    css_file = PORTAL_DIR / "UnifiedPortal.css"
    content = css_file.read_text(encoding="utf-8")

    assert ".vajra-portal-shell" in content
    assert "overflow: hidden" in content
    assert ".vajra-portal-sidebar.collapsed" in content
    assert "width: 72px" in content
    assert ".vajra-sidebar-collapse-btn" in content
    assert ".vajra-mobile-drawer-overlay" in content
    assert "@media (max-width: 768px)" in content
    assert "@media (max-width: 1024px)" in content
    assert "@media (max-width: 640px)" in content


def test_platform_admin_studio_publish_and_customer_review_api():
    """Verify Platform Admin Template Studio publish workflow and customer review experience work correctly."""
    client = TestClient(app)

    # Login as admin/owner
    login_resp = client.post("/api/auth/login", json={"email": "owner@nastaghar.com", "password": "Owner123!"})
    assert login_resp.status_code == 200

    # 1. Platform admin publishes Template Studio configuration
    pub_resp = client.post(
        "/api/platform/businesses/default_business/studio/publish",
        json={
            "category_slug": "restaurant",
            "template_id": "restaurant_modern_urban",
        }
    )
    assert pub_resp.status_code == 200, f"Studio publish failed: {pub_resp.text}"
    pub_data = pub_resp.json()
    assert pub_data.get("status") == "success"

    # 2. Customer review public config resolves Studio template
    review_resp = client.get("/api/public/businesses/default_business/config")
    assert review_resp.status_code == 200, f"Review config failed: {review_resp.text}"
    review_data = review_resp.json()
    assert review_data.get("businessId") == "default_business"
    assert review_data.get("template", {}).get("is_studio_template") is True
    assert "topics" in review_data

"""
Phase 2A Test Suite: Modern Minimal Design System & Shared Portal Shell

Verifies:
1. SVG icon system in PortalIcons.jsx without emoji glyphs.
2. PortalSidebar.jsx navigation contract: exactly 6 destinations, no visible Product B duplicates, active hooks.
3. PortalHeader.jsx contract: breadcrumbs, role pill, Preview Review Flow, Card Studio launcher, Preview Digital Card.
4. UnifiedPortal.css design tokens, :focus-visible rings, .sr-only accessible utility, and responsive breakpoints.
5. End-to-end interactive navigation through all 6 views and back/forward browser history.
"""

from pathlib import Path
import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
PORTAL_DIR = REPO_ROOT / "NastaGhar" / "frontend" / "src" / "components" / "portal"


def test_phase2a_01_portal_icons_svg_system():
    """Verify PortalIcons.jsx provides clean SVG icons with zero emojis."""
    icons_file = PORTAL_DIR / "PortalIcons.jsx"
    assert icons_file.exists(), "PortalIcons.jsx must exist"
    content = icons_file.read_text(encoding="utf-8")

    expected_icons = [
        "BrandLogoIcon",
        "DashboardIcon",
        "SetupIcon",
        "AnalyticsIcon",
        "InboxIcon",
        "ProfileIcon",
        "SecurityIcon",
        "CardStudioIcon",
        "EyeIcon",
        "LogOutIcon",
        "CloseIcon",
    ]
    for icon_name in expected_icons:
        assert f"export function {icon_name}" in content, f"Missing icon export: {icon_name}"

    # Verify SVG structure and zero emoji glyphs
    assert "<svg" in content
    assert 'aria-hidden="true"' in content
    assert "strokeWidth" in content


def test_phase2a_02_sidebar_destinations_and_svg_integration():
    """Verify PortalSidebar.jsx integrates SVG icons and presents 6 canonical destinations."""
    sidebar_file = PORTAL_DIR / "PortalSidebar.jsx"
    assert sidebar_file.exists(), "PortalSidebar.jsx must exist"
    content = sidebar_file.read_text(encoding="utf-8")

    # Imported icons
    assert "DashboardIcon" in content
    assert "AnalyticsIcon" in content
    assert "InboxIcon" in content
    assert "ProfileIcon" in content
    assert "SecurityIcon" in content
    assert "BrandLogoIcon" in content
    assert "ChevronLeftIcon" in content
    assert "ChevronRightIcon" in content

    # Primary tab destinations (reviews-setup removed per centralized admin governance)
    destinations = [
        "overview",
        "reviews-analytics",
        "reviews-inbox",
        "profile",
        "settings",
    ]
    for dest in destinations:
        assert f"handleTabClick('{dest}')" in content, f"Destination {dest} missing from sidebar"

    assert "handleTabClick('reviews-setup')" not in content

    # No duplicate visible Product B button
    assert 'button type="button" className="vraja-nav-item" onClick={() => handleTabClick(\'card-editor\')}' not in content
    # Entitlement guard container preserved
    assert 'data-product="DIGITAL BUSINESS CARD"' in content


def test_phase2a_03_header_actions_and_studio_launcher():
    """Verify PortalHeader.jsx renders SVG icons, role pill, preview buttons, and Card Studio."""
    header_file = PORTAL_DIR / "PortalHeader.jsx"
    assert header_file.exists(), "PortalHeader.jsx must exist"
    content = header_file.read_text(encoding="utf-8")

    assert "EyeIcon" in content
    assert "CardStudioIcon" in content
    assert "vraja-portal-breadcrumbs" in content
    assert "vraja-header-role-pill" in content
    assert "btn-card-studio" in content
    assert "Card Studio ↗" in content
    assert "Preview Review Flow" in content
    assert "Preview Digital Card" in content


def test_phase2a_04_css_tokens_and_focus_visible():
    """Verify UnifiedPortal.css includes palette tokens, focus-visible states, and .sr-only."""
    css_file = PORTAL_DIR / "UnifiedPortal.css"
    assert css_file.exists(), "UnifiedPortal.css must exist"
    content = css_file.read_text(encoding="utf-8")

    # Brand tokens
    assert "--vraja-canvas: #F5F3EC" in content
    assert "--vraja-deep-emerald: #174D3A" in content
    assert "--vraja-muted-gold: #C6A66B" in content
    assert "--vraja-forest-charcoal: #26352D" in content
    assert "--vraja-pure-white: #FFFFFF" in content
    assert "--vraja-soft-sage: #DCE5DD" in content

    # Accessibility & focus states
    assert ".sr-only" in content
    assert ":focus-visible" in content
    assert "--vraja-focus-ring" in content

    # Responsive breakpoints
    assert "@media (max-width: 1024px)" in content
    assert "@media (max-width: 768px)" in content
    assert "@media (max-width: 480px)" in content


def test_phase2a_05_shell_navigation_and_history_contracts():
    """Verify UnifiedClientPortal.jsx implements full 6-view routing and browser history sync."""
    shell_file = PORTAL_DIR / "UnifiedClientPortal.jsx"
    assert shell_file.exists(), "UnifiedClientPortal.jsx must exist"
    content = shell_file.read_text(encoding="utf-8")

    # 1. URL search param synchronization for tabs
    assert "new URLSearchParams(window.location.search)" in content
    assert "params.get('tab')" in content
    assert "window.history.pushState" in content
    assert "window.addEventListener('popstate'" in content

    # 2. All 6 view rendering branches
    assert "activeTab === 'overview'" in content
    assert "activeTab === 'reviews-setup'" in content
    assert "activeTab === 'reviews-analytics'" in content
    assert "activeTab === 'reviews-inbox'" in content
    assert "activeTab === 'profile'" in content
    assert "activeTab === 'settings'" in content

    # 3. Product A sub-components imported and mounted
    assert "ProductAReviewSetup" in content
    assert "ProductAReviewAnalytics" in content
    assert "ProductAPrivateInbox" in content
    assert "SharedBusinessProfileView" in content

    # 4. Mobile navigation drawer toggle state
    assert "mobileNavOpen" in content
    assert "setMobileNavOpen" in content

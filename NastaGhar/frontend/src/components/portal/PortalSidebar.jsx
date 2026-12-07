import { usePortalSession } from './PortalSessionContext';
import {
  BrandLogoIcon,
  DashboardIcon,
  AnalyticsIcon,
  InboxIcon,
  ProfileIcon,
  SecurityIcon,
  CardStudioIcon,
  ExternalLinkIcon,
  QrCodeIcon,
  LogOutIcon,
  CloseIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
} from './PortalIcons';

export function PortalSidebar({
  activeTab = 'overview',
  onSelectTab,
  isOpen = false,
  onClose,
  isCollapsed = false,
  onToggleCollapse,
}) {
  const {
    activeTenant,
    availableTenants,
    switchTenant,
    user,
    hasEntitlement,
    logout,
  } = usePortalSession();

  const handleTabClick = (tabId) => {
    onSelectTab(tabId);
    if (onClose) onClose();
  };

  const handleTenantSelect = (e) => {
    const tid = e.target.value;
    if (tid && tid !== activeTenant?.id) {
      switchTenant(tid);
    }
  };

  const userRole = (activeTenant?.role || 'member').toUpperCase();
  const userName = user?.display_name || user?.email?.split('@')[0] || 'Client User';
  const userInitial = (userName[0] || 'U').toUpperCase();

  return (
    <>
      {/* Mobile Backdrop Overlay */}
      {isOpen && (
        <div
          className="vajra-portal-drawer-overlay"
          onClick={onClose}
          aria-hidden="true"
          data-testid="sidebar-drawer-overlay"
        />
      )}

      <aside
        className={`vajra-portal-sidebar ${isOpen ? 'open' : ''} ${isCollapsed ? 'collapsed' : ''}`}
        data-testid="portal-sidebar"
        aria-label="Portal Navigation Sidebar"
      >
        {/* Brand Header */}
        <div className="vajra-sidebar-brand-block">
          <div className="vajra-sidebar-brand-lockup">
            <span className="vajra-sidebar-logo" title="VAJRA AI">
              <BrandLogoIcon size={24} />
            </span>
            {!isCollapsed && (
              <div className="vajra-sidebar-brand-text">
                <span className="vajra-brand-title">VAJRA AI</span>
                <span className="vajra-brand-subtitle">Unified Client Portal</span>
              </div>
            )}
          </div>
          {onToggleCollapse && (
            <button
              type="button"
              className="vajra-sidebar-collapse-btn desktop-only"
              onClick={onToggleCollapse}
              aria-label={isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              title={isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              data-testid="sidebar-collapse-btn"
            >
              {isCollapsed ? <ChevronRightIcon size={16} /> : <ChevronLeftIcon size={16} />}
            </button>
          )}
          {onClose && (
            <button
              type="button"
              className="vajra-sidebar-close-btn mobile-only"
              onClick={onClose}
              aria-label="Close navigation menu"
              data-testid="sidebar-mobile-close-btn"
            >
              <CloseIcon size={18} />
            </button>
          )}
        </div>

        {/* Tenant Switcher / Identity Badge */}
        <div className="vajra-sidebar-tenant-section">
          {isCollapsed ? (
            <div
              className="vajra-single-tenant-badge collapsed"
              title={`${activeTenant?.business_name || 'Business Location'} (${userRole})`}
              data-testid="sidebar-tenant-collapsed"
            >
              <span className="tenant-icon">
                <ProfileIcon size={18} />
              </span>
            </div>
          ) : (
            availableTenants && availableTenants.length > 1 ? (
              <div className="vajra-tenant-selector-wrap">
                <label htmlFor="vajra-tenant-picker" className="vajra-tenant-label">
                  Active Business
                </label>
                <select
                  id="vajra-tenant-picker"
                  value={activeTenant?.id || ''}
                  onChange={handleTenantSelect}
                  className="vajra-tenant-select"
                >
                  {availableTenants.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.business_name} ({t.role})
                    </option>
                  ))}
                </select>
              </div>
            ) : (
              <div className="vajra-single-tenant-badge">
                <span className="tenant-icon">
                  <ProfileIcon size={18} />
                </span>
                <div className="tenant-info">
                  <span className="tenant-name">
                    {activeTenant?.business_name || 'Business Location'}
                  </span>
                  <span className="tenant-id-pill">ID: {activeTenant?.id || 'default'}</span>
                </div>
              </div>
            )
          )}
        </div>

        {/* Navigation Sections */}
        <nav className="vajra-sidebar-nav" aria-label="Portal Navigation">
          {/* Group 1: General Overview */}
          <div className="vajra-nav-group">
            {!isCollapsed && <span className="vajra-nav-group-title">OVERVIEW</span>}
            <ul className="vajra-nav-list">
              <li>
                <button
                  type="button"
                  className={`vajra-nav-item ${activeTab === 'overview' ? 'active' : ''}`}
                  onClick={() => handleTabClick('overview')}
                  title="Dashboard Overview"
                  aria-label="Dashboard Overview"
                  data-testid="nav-tab-overview"
                >
                  <span className="nav-icon">
                    <DashboardIcon size={16} />
                  </span>
                  {!isCollapsed && <span className="nav-label">Dashboard Overview</span>}
                </button>
              </li>
            </ul>
          </div>

          {/* Group 2: Product A — Google Review Manager */}
          {hasEntitlement('review_manager') && (
            <div className="vajra-nav-group">
              {!isCollapsed && (
                <div className="vajra-nav-group-header">
                  <span className="vajra-nav-group-title">GOOGLE REVIEW MANAGER</span>
                  <span className="nav-product-tag">Product A</span>
                </div>
              )}
              <ul className="vajra-nav-list">
                {/* Note: Review Setup removed per architectural invariant: centralized in Platform Admin */}
                <li>
                  <button
                    type="button"
                    className={`vajra-nav-item ${activeTab === 'reviews-content' ? 'active' : ''}`}
                    onClick={() => handleTabClick('reviews-content')}
                    title="Offerings & Review Aspects"
                    aria-label="Offerings & Review Aspects"
                    data-testid="nav-tab-content"
                  >
                    <span className="nav-icon">
                      <DashboardIcon size={16} />
                    </span>
                    {!isCollapsed && <span className="nav-label">Offerings & Aspects</span>}
                  </button>
                </li>
                <li>
                  <button
                    type="button"
                    className={`vajra-nav-item ${activeTab === 'reviews-analytics' ? 'active' : ''}`}
                    onClick={() => handleTabClick('reviews-analytics')}
                    title="Activity & Analytics"
                    aria-label="Activity & Analytics"
                    data-testid="nav-tab-analytics"
                  >
                    <span className="nav-icon">
                      <AnalyticsIcon size={16} />
                    </span>
                    {!isCollapsed && <span className="nav-label">Activity & Analytics</span>}
                  </button>
                </li>
                <li>
                  <button
                    type="button"
                    className={`vajra-nav-item ${activeTab === 'reviews-inbox' ? 'active' : ''}`}
                    onClick={() => handleTabClick('reviews-inbox')}
                    title="Private Feedback Inbox"
                    aria-label="Private Feedback Inbox"
                    data-testid="nav-tab-inbox"
                  >
                    <span className="nav-icon">
                      <InboxIcon size={16} />
                    </span>
                    {!isCollapsed && <span className="nav-label">Private Feedback Inbox</span>}
                  </button>
                </li>
              </ul>
            </div>
          )}

          {/* Group 3: Product B — Digital Business Card */}
          {hasEntitlement('digital_card') && (
            <div className="vajra-nav-group" data-product="DIGITAL BUSINESS CARD">
              {!isCollapsed && (
                <div className="vajra-nav-group-header">
                  <span className="vajra-nav-group-title">DIGITAL BUSINESS CARD</span>
                  <span className="nav-product-tag">Product B</span>
                </div>
              )}
              <ul className="vajra-nav-list">
                <li>
                  <button
                    type="button"
                    className={`vajra-nav-item ${activeTab === 'card-editor' ? 'active' : ''}`}
                    onClick={() => handleTabClick('card-editor')}
                    title="Card Details & Contact"
                    aria-label="Card Details & Contact"
                    data-testid="nav-tab-card-editor"
                  >
                    <span className="nav-icon">
                      <CardStudioIcon size={16} />
                    </span>
                    {!isCollapsed && <span className="nav-label">Card Details &amp; Contact</span>}
                  </button>
                </li>
                <li>
                  <button
                    type="button"
                    className={`vajra-nav-item ${activeTab === 'card-links' ? 'active' : ''}`}
                    onClick={() => handleTabClick('card-links')}
                    title="Links & Social Channels"
                    aria-label="Links & Social Channels"
                    data-testid="nav-tab-card-links"
                  >
                    <span className="nav-icon">
                      <ExternalLinkIcon size={16} />
                    </span>
                    {!isCollapsed && <span className="nav-label">Links &amp; Social</span>}
                  </button>
                </li>
                <li>
                  <button
                    type="button"
                    className={`vajra-nav-item ${activeTab === 'card-publish' ? 'active' : ''}`}
                    onClick={() => handleTabClick('card-publish')}
                    title="Documents & Card Publish"
                    aria-label="Documents & Card Publish"
                    data-testid="nav-tab-card-publish"
                  >
                    <span className="nav-icon">
                      <QrCodeIcon size={16} />
                    </span>
                    {!isCollapsed && <span className="nav-label">Documents &amp; Publish</span>}
                  </button>
                </li>
              </ul>
            </div>
          )}

          {/* Group 4: Identity & Account Settings */}
          <div className="vajra-nav-group">
            {!isCollapsed && <span className="vajra-nav-group-title">SETTINGS & IDENTITY</span>}
            <ul className="vajra-nav-list">
              <li>
                <button
                  type="button"
                  className={`vajra-nav-item ${activeTab === 'profile' ? 'active' : ''}`}
                  onClick={() => handleTabClick('profile')}
                  title="Business Profile"
                  aria-label="Business Profile"
                  data-testid="nav-tab-profile"
                >
                  <span className="nav-icon">
                    <ProfileIcon size={16} />
                  </span>
                  {!isCollapsed && <span className="nav-label">Business Profile</span>}
                  <span className="sr-only">Shared Profile & Logo</span>
                </button>
              </li>
              <li>
                <button
                  type="button"
                  className={`vajra-nav-item ${activeTab === 'settings' ? 'active' : ''}`}
                  onClick={() => handleTabClick('settings')}
                  title="Settings & Security"
                  aria-label="Settings & Security"
                  data-testid="nav-tab-settings"
                >
                  <span className="nav-icon">
                    <SecurityIcon size={16} />
                  </span>
                  {!isCollapsed && <span className="nav-label">Settings & Security</span>}
                </button>
              </li>
            </ul>
          </div>
        </nav>

        {/* User Card & Sign Out */}
        <div className="vajra-sidebar-footer">
          <div className={`vajra-user-card ${isCollapsed ? 'collapsed' : ''}`}>
            <div className="vajra-user-avatar" title={`${userName} (${userRole})`}>
              {userInitial}
            </div>
            {!isCollapsed && (
              <div className="vajra-user-details">
                <span className="vajra-user-name" title={userName}>
                  {userName}
                </span>
                <span className="vajra-user-role-badge">{userRole}</span>
              </div>
            )}
            <button
              type="button"
              className="vajra-logout-btn"
              onClick={logout}
              title="Sign Out"
              aria-label="Sign Out"
              data-testid="sidebar-logout-btn"
            >
              <LogOutIcon size={16} />
            </button>
          </div>
        </div>
      </aside>
    </>
  );
}

export default PortalSidebar;

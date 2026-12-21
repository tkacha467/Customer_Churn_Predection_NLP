import { useState, useEffect } from 'react';
import './index.css';
import CustomerReview from './components/CustomerReview';
import VajraAdmin from './components/VajraAdmin';
import VajraLandingPage from './components/VajraLandingPage';
import RouteStatusPage from './components/RouteStatusPage';
import { PortalSessionProvider } from './components/portal/PortalSessionContext';
import { PortalAuthGate } from './components/portal/PortalAuthGate';
import { UnifiedClientPortal } from './components/portal/UnifiedClientPortal';
import { ClientActivation } from './components/portal/ClientActivation';
import { applyPlatformAdminBranding } from './lib/browserBranding';

function getSubdomainBusinessId() {
  const hostname = window.location.hostname.toLowerCase();
  const isIp = /^(\d{1,3}\.){3}\d{1,3}$/.test(hostname) || hostname === '[::1]';
  if (!isIp && hostname !== 'localhost') {
    const parts = hostname.split('.');
    if (parts.length >= 2) {
      const isLvh = hostname.endsWith('.lvh.me') && parts.length >= 3;
      const isVajra = hostname.endsWith('.vajraai.com') && parts.length >= 3;
      const isSubdomain = isLvh || isVajra || parts.length > 2;

      if (isSubdomain) {
        const candidate = parts[0].trim().toLowerCase();
        const RESERVED_SUBDOMAINS = new Set([
          'app', 'admin', 'api', 'auth', 'ops', 'ops-qr', 'qr', 'www',
          'mail', 'status', 'cdn', 'static', 'staging', 'dev', 'test',
          'localhost', 'internal', 'dashboard', 'portal'
        ]);
        if (!RESERVED_SUBDOMAINS.has(candidate)) {
          return candidate;
        }
      }
    }
  }
  return null;
}

function App() {
  const getInitialBusinessId = () => {
    const params = new URLSearchParams(window.location.search);
    const queryId = params.get('business_id') || params.get('business') || params.get('b');
    if (queryId && queryId.trim()) return queryId.trim();

    const pathParts = window.location.pathname.split('/').filter(Boolean);
    const first = (pathParts[0] || '').toLowerCase();
    // e.g. /b/:business_id/review, /b/:business_id/login, /b/:business_id/activate
    if (first === 'b' && pathParts[1]) {
      return pathParts[1].trim();
    }
    // e.g. /owner/:business_id
    if (first === 'owner' && pathParts[1]) {
      return pathParts[1].trim();
    }
    // e.g. /review/:business_id
    if (first === 'review' && pathParts[1]) {
      return pathParts[1].trim();
    }

    // Subdomain resolution (never falls back to default_business)
    return getSubdomainBusinessId();
  };

  // Explicit route detection — never silently falls back to a legacy/default tenant.
  const getInitialView = () => {
    const path = window.location.pathname.toLowerCase();
    const params = new URLSearchParams(window.location.search);
    const view = (params.get('view') || '').toLowerCase();
    const explicitBusinessId = getInitialBusinessId();

    // Super Admin Console
    if (path === '/admin' || path === '/admin/' || path.startsWith('/admin/') || view === 'admin') {
      return 'admin';
    }

    // Client Activation & Email Verification: /b/:slug/activate or /b/:slug/verify-email
    if (/^\/b\/[^/]+\/activate\/?$/.test(path)) {
      return 'activate';
    }
    if (/^\/b\/[^/]+\/verify-email\/?$/.test(path)) {
      return 'verify-email';
    }

    // Generic VAJRA Business Sign-In: /login
    if (path === '/login' || path === '/login/') {
      return 'login';
    }

    // Tenant-scoped Client Login & Dashboard: /b/:slug/login, /b/:slug/dashboard, /owner, /owner/:tenant
    if (
      /^\/b\/[^/]+\/(login|dashboard)\/?$/.test(path) ||
      path === '/owner' ||
      path === '/owner/' ||
      /^\/owner\/[^/]+\/?$/.test(path) ||
      view === 'owner'
    ) {
      return 'owner';
    }

    // Tenant Digital Card route fallback if served by Product A origin
    if (/^\/b\/[^/]+\/card\/?$/.test(path)) {
      return 'card-redirect';
    }

    // Customer Review Page: /b/:slug/review, /review, /review/:slug, or ?view=review
    if (
      /^\/b\/[^/]+\/review\/?$/.test(path) ||
      path === '/review' ||
      path === '/review/' ||
      /^\/review\/[^/]+\/?$/.test(path) ||
      view === 'review'
    ) {
      return explicitBusinessId ? 'customer' : 'business-unavailable';
    }

    // Root route: company website unless explicitly addressed to a tenant via query param or subdomain
    if (path === '/' || path === '') {
      if (explicitBusinessId) {
        return 'customer';
      }
      return 'landing';
    }

    // All other unmatched routes return a proper 404 interface
    return 'not-found';
  };

  const [activeView, setActiveView] = useState(getInitialView);
  const [businessId, setBusinessId] = useState(getInitialBusinessId);
  const [isPreviewMode, setIsPreviewMode] = useState(() => {
    const params = new URLSearchParams(window.location.search);
    return params.get('preview') === 'true';
  });

  // Handle browser back/forward and platform admin browser tab branding
  useEffect(() => {
    const handlePopState = () => {
      const params = new URLSearchParams(window.location.search);
      setActiveView(getInitialView());
      setBusinessId(getInitialBusinessId());
      setIsPreviewMode(params.get('preview') === 'true');
    };
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, []);

  useEffect(() => {
    if (activeView === 'admin') {
      applyPlatformAdminBranding();
    }
  }, [activeView]);

  const getProductBBaseUrl = () => {
    const envBase = import.meta.env.VITE_PRODUCT_B_BASE_URL;
    if (envBase) return envBase.replace(/\/+$/, '');
    if (['127.0.0.1', 'localhost'].includes(window.location.hostname)) {
      return `${window.location.protocol}//${window.location.hostname}:5174`;
    }
    return window.location.origin.replace(/\/+$/, '');
  };

  const navigateToProductB = (tenantId) => {
    const base = getProductBBaseUrl();
    const targetTenant = tenantId || businessId;
    if (!targetTenant) return;
    const route = `/b/${encodeURIComponent(targetTenant)}/card`;
    window.open(`${base}${route}`, '_blank', 'noopener,noreferrer');
  };

  const navigateToView = (view, preview = false, targetBusinessId = null) => {
    const resolvedBusinessId = targetBusinessId || businessId || '';
    if (targetBusinessId && targetBusinessId !== businessId) {
      setBusinessId(targetBusinessId);
    }
    if (view === 'card') {
      navigateToProductB(resolvedBusinessId);
      return;
    }
    if (view === 'card-editor') {
      const targetPath = resolvedBusinessId
        ? `/owner/${encodeURIComponent(resolvedBusinessId)}?tab=card-editor`
        : '/owner?tab=card-editor';
      window.history.pushState({}, '', targetPath);
      setActiveView('owner');
      return;
    }
    setActiveView(view);
    setIsPreviewMode(preview);

    let newPath = '/';
    if (view === 'admin') {
      newPath = '/admin';
    } else if (view === 'login') {
      newPath = '/login';
    } else if (view === 'owner') {
      newPath = resolvedBusinessId ? `/owner/${encodeURIComponent(resolvedBusinessId)}` : '/owner';
    } else if (view === 'customer' && resolvedBusinessId) {
      newPath = `/b/${encodeURIComponent(resolvedBusinessId)}/review`;
    } else {
      newPath = '/';
    }

    const params = new URLSearchParams();
    if (preview) params.set('preview', 'true');
    const queryString = params.toString() ? `?${params.toString()}` : '';

    window.history.pushState({}, '', `${newPath}${queryString}`);
  };

  // ─── 0. INTERNAL PLATFORM ADMIN (/admin) ────────────────────────────────────
  if (activeView === 'admin') {
    return (
      <VajraAdmin
        onNavigateToOwner={(tid) => navigateToView('owner', false, tid)}
        onNavigateToCard={(tid) => navigateToProductB(tid)}
        onNavigateToReview={(tid) => navigateToView('customer', false, tid)}
      />
    );
  }

  // ─── 1. VAJRA COMPANY WEBSITE (/) ───────────────────────────────────────────
  if (activeView === 'landing') {
    return <VajraLandingPage />;
  }

  // ─── 2. CARD ROUTE REDIRECT (/b/:tenant/card) ───────────────────────────────
  if (activeView === 'card-redirect') {
    if (!businessId) {
      return <RouteStatusPage variant="unavailable" />;
    }
    const cardUrl = `${getProductBBaseUrl()}/b/${encodeURIComponent(businessId)}/card`;
    return (
      <RouteStatusPage
        variant="not-found"
        title="Opening Digital Business Card"
        message={`This digital business card is hosted at ${cardUrl}.`}
      />
    );
  }

  // ─── 3. UNAVAILABLE / NOT FOUND ROUTES ──────────────────────────────────────
  if (activeView === 'business-unavailable') {
    return <RouteStatusPage variant="unavailable" identifier={businessId || ''} />;
  }
  if (activeView === 'not-found') {
    return <RouteStatusPage variant="not-found" />;
  }

  // ─── 4. CUSTOMER REVIEW EXPERIENCE (/b/:tenant/review or /review?b=...) ─────
  if (activeView === 'customer') {
    if (!businessId) {
      return <RouteStatusPage variant="unavailable" />;
    }
    return (
      <div className="ng-app-root">
        <CustomerReview
          key={businessId}
          businessId={businessId}
          isPreview={isPreviewMode}
          onSwitchToOwner={() => navigateToView('owner', false, businessId)}
        />
        <footer className="ng-footer">
          <span>Powered by Vajra Tech</span>
        </footer>
      </div>
    );
  }

  if (activeView === 'activate' || activeView === 'verify-email') {
    if (!businessId) {
      return <RouteStatusPage variant="unavailable" />;
    }
    return <ClientActivation slug={businessId} mode={activeView} />;
  }

  // ─── 5. UNIFIED CLIENT PORTAL (/login, /b/:slug/login, /b/:slug/dashboard, /owner) ─
  const isTenantScopedPortal = activeView === 'owner' && Boolean(businessId);
  const portalInitialBusinessId = isTenantScopedPortal ? businessId : '';

  return (
    <PortalSessionProvider initialBusinessId={portalInitialBusinessId}>
      <PortalAuthGate
        initialBusinessId={portalInitialBusinessId}
        isTenantScoped={isTenantScopedPortal}
      >
        <UnifiedClientPortal
          onPreviewReview={(tid) => {
            const target = tid || businessId;
            if (!target) return;
            const reviewRoute = `/b/${encodeURIComponent(target)}/review?preview=true`;
            window.open(reviewRoute, '_blank', 'noopener,noreferrer');
          }}
          onPreviewCard={(tid) => navigateToProductB(tid || businessId)}
        />
      </PortalAuthGate>
    </PortalSessionProvider>
  );
}

export default App;

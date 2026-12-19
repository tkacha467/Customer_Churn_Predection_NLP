import { useState, useEffect } from 'react';
import './index.css';
import CustomerReview from './components/CustomerReview';
import VajraAdmin from './components/VajraAdmin';
import { PortalSessionProvider } from './components/portal/PortalSessionContext';
import { PortalAuthGate } from './components/portal/PortalAuthGate';
import { UnifiedClientPortal } from './components/portal/UnifiedClientPortal';
import { ClientActivation } from './components/portal/ClientActivation';
import { applyPlatformAdminBranding } from './lib/browserBranding';

function App() {
  // Route detection:
  // - Admin Console: /admin or ?view=admin
  // - Review Guest View: /b/:tenant/review or /review or ?view=review
  // - Owner Portal: /owner or /owner/:tenant or ?view=owner
  const getInitialView = () => {
    const path = window.location.pathname.toLowerCase();
    const params = new URLSearchParams(window.location.search);
    const view = params.get('view');

    // Admin Console
    if (path === '/admin' || path.startsWith('/admin') || view === 'admin') {
      return 'admin';
    }

    // Client Activation & Email Verification: /b/:slug/activate or /b/:slug/verify-email
    if (/^\/b\/[^/]+\/activate\/?$/.test(path)) {
      return 'activate';
    }
    if (/^\/b\/[^/]+\/verify-email\/?$/.test(path)) {
      return 'verify-email';
    }

    // Client Login & Dashboard: /b/:slug/login, /b/:slug/dashboard, /owner, /owner/:tenant
    if (
      /^\/b\/[^/]+\/(login|dashboard)\/?$/.test(path) ||
      path.startsWith('/owner') ||
      path.includes('/owner') ||
      view === 'owner'
    ) {
      return 'owner';
    }

    // Customer Review Page
    return 'customer';
  };

  const getInitialBusinessId = () => {
    const params = new URLSearchParams(window.location.search);
    const queryId = params.get('business_id') || params.get('business') || params.get('b');
    if (queryId && queryId.trim()) return queryId.trim();

    const pathParts = window.location.pathname.split('/').filter(Boolean);
    // e.g. /b/:business_id/review or /b/:business_id
    if (pathParts[0] === 'b' && pathParts[1]) {
      return pathParts[1].trim();
    }
    // e.g. /owner/:business_id
    if (pathParts[0] === 'owner' && pathParts[1]) {
      return pathParts[1].trim();
    }
    // e.g. /review/:business_id
    if (pathParts[0] === 'review' && pathParts[1]) {
      return pathParts[1].trim();
    }

    // Subdomain resolution (e.g. nastaghar.lvh.me, nastaghar.vajraai.com)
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
            // NEVER fall back to 'default_business' when on a custom subdomain!
            return candidate;
          }
        }
      }
    }

    return 'default_business';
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
    const targetTenant = tenantId || businessId || 'default_business';
    const route = `/b/${encodeURIComponent(targetTenant)}/card`;
    window.open(`${base}${route}`, '_blank', 'noopener,noreferrer');
  };

  const navigateToView = (view, preview = false, targetBusinessId = null) => {
    const resolvedBusinessId = targetBusinessId || businessId || 'default_business';
    if (targetBusinessId && targetBusinessId !== businessId) {
      setBusinessId(targetBusinessId);
    }
    if (view === 'card') {
      navigateToProductB(resolvedBusinessId);
      return;
    }
    if (view === 'card-editor') {
      const targetPath = resolvedBusinessId !== 'default_business'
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
    } else if (view === 'owner') {
      newPath = resolvedBusinessId !== 'default_business' ? `/owner/${encodeURIComponent(resolvedBusinessId)}` : '/owner';
    } else {
      newPath = resolvedBusinessId !== 'default_business' ? `/b/${encodeURIComponent(resolvedBusinessId)}/review` : '/review';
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

  // ─── 3. CUSTOMER REVIEW EXPERIENCE (/b/:tenant/review or /review) ───────────
  if (activeView === 'customer') {
    return (
      <div className="ng-app-root">
        <CustomerReview
          key={businessId}
          businessId={businessId}
          isPreview={isPreviewMode}
          onSwitchToOwner={() => navigateToView('owner')}
        />
        <footer className="ng-footer">
          <span>Powered by Vajra Tech</span>
        </footer>
      </div>
    );
  }

  if (activeView === 'activate' || activeView === 'verify-email') {
    return <ClientActivation slug={businessId} mode={activeView} />;
  }

  // ─── 4. UNIFIED CLIENT PORTAL (/b/:slug/login, /b/:slug/dashboard, /owner) ───
  return (
    <PortalSessionProvider initialBusinessId={businessId}>
      <PortalAuthGate initialBusinessId={businessId}>
        <UnifiedClientPortal
          onPreviewReview={(tid) => {
            const target = tid || businessId || 'default_business';
            const reviewRoute = target !== 'default_business'
              ? `/b/${encodeURIComponent(target)}/review?preview=true`
              : '/review?preview=true';
            window.open(reviewRoute, '_blank', 'noopener,noreferrer');
          }}
          onPreviewCard={(tid) => navigateToProductB(tid || businessId)}
        />
      </PortalAuthGate>
    </PortalSessionProvider>
  );
}

export default App;

import { useState, useEffect } from 'react';
import './index.css';
import DigitalCard from './components/DigitalCard';

function getUnifiedPortalUrl(businessId) {
  const envBase = import.meta.env.VITE_PRODUCT_A_BASE_URL;
  const fallbackBase =
    typeof window !== 'undefined' && ['127.0.0.1', 'localhost'].includes(window.location.hostname)
      ? `${window.location.protocol}//${window.location.hostname}:5173`
      : typeof window !== 'undefined'
        ? window.location.origin
        : '';
  const base = (envBase || fallbackBase).replace(/\/+$/, '');
  const cleanTenant = businessId && businessId !== 'default_business' ? `/${encodeURIComponent(businessId)}` : '';
  return `${base}/owner${cleanTenant}?tab=card-editor`;
}

function isLegacyEditorRoute() {
  const path = window.location.pathname.toLowerCase();
  const params = new URLSearchParams(window.location.search);
  const view = (params.get('view') || '').toLowerCase();
  return path.includes('/owner') || path.includes('/editor') || path.includes('/card-editor') || view === 'card-editor' || view === 'editor';
}

function getInitialBusinessId() {
  const params = new URLSearchParams(window.location.search);
  const queryId = params.get('business_id') || params.get('business') || params.get('b') || params.get('tenant');
  if (queryId && queryId.trim()) return queryId.trim();

  const pathParts = window.location.pathname.split('/').filter(Boolean);
  if (pathParts.length >= 2 && pathParts[0].toLowerCase() === 'b') {
    return pathParts[1];
  }
  if (pathParts.length >= 2 && pathParts[0].toLowerCase() === 'owner') {
    return pathParts[1];
  }
  if (pathParts.length >= 2 && pathParts[0].toLowerCase() === 'card') {
    return pathParts[1].trim();
  }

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

  return '';
}

function App() {
  const [businessId, setBusinessId] = useState(getInitialBusinessId);
  const [redirectPortalUrl, setRedirectPortalUrl] = useState(() =>
    isLegacyEditorRoute() ? getUnifiedPortalUrl(getInitialBusinessId()) : ''
  );

  useEffect(() => {
    const syncRoute = () => {
      const bid = getInitialBusinessId();
      setBusinessId(bid);
      if (isLegacyEditorRoute()) {
        const portalUrl = getUnifiedPortalUrl(bid);
        setRedirectPortalUrl(portalUrl);
        if (portalUrl && !portalUrl.startsWith(window.location.origin)) {
          window.location.replace(portalUrl);
        } else if (portalUrl && window.location.pathname !== '/owner') {
          window.location.replace(portalUrl);
        }
      } else {
        setRedirectPortalUrl('');
      }
    };

    syncRoute();
    window.addEventListener('popstate', syncRoute);
    return () => window.removeEventListener('popstate', syncRoute);
  }, []);

  if (redirectPortalUrl) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#0c1524] text-slate-100 p-6">
        <div style={{
          maxWidth: '460px',
          width: '100%',
          background: '#111c30',
          border: '1px solid #243656',
          borderRadius: '14px',
          padding: '28px',
          textAlign: 'center',
        }}>
          <h1 style={{ fontSize: '20px', fontWeight: 700, marginBottom: '10px', color: '#ffffff' }}>
            VAJRA AI Unified Client Portal
          </h1>
          <p style={{ fontSize: '14px', color: '#cbd5e1', marginBottom: '20px', lineHeight: 1.5 }}>
            Digital Business Card management has moved into the single VAJRA AI Unified Client Portal.
          </p>
          <a
            href={redirectPortalUrl}
            style={{
              display: 'inline-block',
              padding: '10px 18px',
              borderRadius: '8px',
              backgroundColor: '#174D3A',
              color: '#ffffff',
              fontWeight: 600,
              textDecoration: 'none',
            }}
          >
            Continue to Unified Client Portal →
          </a>
        </div>
      </div>
    );
  }

  if (!businessId) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#0c1524] text-slate-100 p-6">
        <div
          style={{
            maxWidth: '440px',
            width: '100%',
            background: '#111c30',
            border: '1px solid #243656',
            borderRadius: '14px',
            padding: '28px',
            textAlign: 'center',
          }}
        >
          <div style={{ fontSize: '12px', fontWeight: 700, letterSpacing: '0.08em', color: '#7dd3fc', marginBottom: '10px' }}>
            UNAVAILABLE
          </div>
          <h1 style={{ fontSize: '20px', fontWeight: 700, marginBottom: '10px', color: '#ffffff' }}>
            Business Card Unavailable
          </h1>
          <p style={{ fontSize: '14px', color: '#cbd5e1', marginBottom: '20px', lineHeight: 1.5 }}>
            No valid business identifier was provided for this digital business card link.
          </p>
          <a
            href="/"
            style={{
              display: 'inline-block',
              padding: '10px 18px',
              borderRadius: '8px',
              backgroundColor: '#0ea5e9',
              color: '#0b1220',
              fontWeight: 600,
              textDecoration: 'none',
            }}
          >
            Go to Home
          </a>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen font-sans antialiased bg-[#0c1524] text-slate-900">
      <DigitalCard key={businessId} businessId={businessId} />
    </div>
  );
}

export default App;

import { useState, useEffect } from 'react';
import './index.css';
import DigitalCard from './components/DigitalCard';
import DigitalCardEditor from './components/DigitalCardEditor';

function App() {
  const getInitialView = () => {
    const path = window.location.pathname.toLowerCase();
    const params = new URLSearchParams(window.location.search);
    const view = params.get('view');

    // Editor view: /owner or /card-editor or view === 'card-editor' or view === 'editor'
    if (path.includes('/owner') || path.includes('/editor') || view === 'card-editor' || view === 'editor') {
      return 'card-editor';
    }

    // Default to official public card view
    return 'card';
  };

  const getInitialBusinessId = () => {
    const params = new URLSearchParams(window.location.search);
    const queryId = params.get('business_id') || params.get('business') || params.get('b') || params.get('tenant');
    if (queryId && queryId.trim()) return queryId.trim();

    const pathParts = window.location.pathname.split('/').filter(Boolean);
    // Matching /b/:tenant/card
    if (pathParts.length >= 2 && pathParts[0].toLowerCase() === 'b') {
      return pathParts[1];
    }
    // Matching /owner/:tenant/card
    if (pathParts.length >= 2 && pathParts[0].toLowerCase() === 'owner') {
      return pathParts[1];
    }
    // Matching /card/:tenant
    if (pathParts.length >= 2 && pathParts[0].toLowerCase() === 'card') {
      return pathParts[1].trim();
    }

    // Subdomain resolution (e.g. nastaghar.lvh.me/card, nastaghar.vrajaai.com/card)
    const hostname = window.location.hostname.toLowerCase();
    const isIp = /^(\d{1,3}\.){3}\d{1,3}$/.test(hostname) || hostname === '[::1]';
    if (!isIp && hostname !== 'localhost') {
      const parts = hostname.split('.');
      if (parts.length >= 2) {
        const isLvh = hostname.endsWith('.lvh.me') && parts.length >= 3;
        const isVraja = hostname.endsWith('.vrajaai.com') && parts.length >= 3;
        const isSubdomain = isLvh || isVraja || parts.length > 2;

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

  const [view, setView] = useState(getInitialView);
  const [businessId, setBusinessId] = useState(getInitialBusinessId);

  useEffect(() => {
    const handlePopState = () => {
      setView(getInitialView());
      setBusinessId(getInitialBusinessId());
    };
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, []);

  return (
    <div className={`min-h-screen font-sans antialiased ${view === 'card-editor' ? 'bg-slate-900 text-slate-100' : 'bg-[#0c1524] text-slate-900'}`}>
      {view === 'card-editor' ? (
        <DigitalCardEditor
          businessId={businessId}
          onSwitchTenant={(newId) => setBusinessId(newId)}
        />
      ) : (
        <DigitalCard
          businessId={businessId}
          onOpenEditor={() => setView('card-editor')}
        />
      )}
    </div>
  );
}

export default App;

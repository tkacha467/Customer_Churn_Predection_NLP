export default function VajraLandingPage() {
  return (
    <div
      className="min-h-screen flex flex-col"
      style={{
        background: 'linear-gradient(160deg, #0b1220 0%, #111c30 55%, #0f172a 100%)',
        color: '#f8fafc',
        fontFamily: "'Inter', 'DM Sans', system-ui, -apple-system, sans-serif",
      }}
    >
      <header
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '1.25rem 2rem',
          borderBottom: '1px solid rgba(148, 163, 184, 0.14)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
          <span
            aria-hidden="true"
            style={{
              width: '34px',
              height: '34px',
              borderRadius: '10px',
              background: 'linear-gradient(135deg, #0ea5e9, #10b981)',
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontWeight: 800,
              fontSize: '1rem',
              color: '#0b1220',
            }}
          >
            V
          </span>
          <div>
            <div style={{ fontWeight: 700, fontSize: '1rem', letterSpacing: '0.02em' }}>
              VAJRA Techworks
            </div>
            <div style={{ fontSize: '0.72rem', color: '#94a3b8' }}>
              Digital Growth &amp; Reputation Platform
            </div>
          </div>
        </div>

        <nav style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
          <a
            href="/login"
            style={{
              padding: '0.55rem 1rem',
              borderRadius: '8px',
              backgroundColor: '#0ea5e9',
              color: '#0b1220',
              fontWeight: 600,
              fontSize: '0.88rem',
              textDecoration: 'none',
            }}
          >
            Business Sign In
          </a>
        </nav>
      </header>

      <main
        style={{
          flex: 1,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          padding: '4rem 1.5rem',
          textAlign: 'center',
          maxWidth: '860px',
          margin: '0 auto',
        }}
      >
        <span
          style={{
            display: 'inline-block',
            padding: '0.35rem 0.85rem',
            borderRadius: '999px',
            backgroundColor: 'rgba(14, 165, 233, 0.14)',
            border: '1px solid rgba(14, 165, 233, 0.35)',
            color: '#7dd3fc',
            fontSize: '0.78rem',
            fontWeight: 600,
            marginBottom: '1.5rem',
          }}
        >
          Multi-Tenant SaaS Platform
        </span>

        <h1
          style={{
            fontSize: 'clamp(2rem, 5vw, 3.25rem)',
            fontWeight: 800,
            lineHeight: 1.12,
            letterSpacing: '-0.025em',
            margin: '0 0 1.25rem',
            color: '#ffffff',
          }}
        >
          Smart Customer Reviews &amp; Digital Business Cards
        </h1>

        <p
          style={{
            fontSize: '1.05rem',
            lineHeight: 1.65,
            color: '#cbd5e1',
            maxWidth: '620px',
            margin: '0 0 2.25rem',
          }}
        >
          VAJRA Techworks helps local businesses collect authentic customer feedback, manage
          Google review workflows, and share modern digital business cards from one unified portal.
        </p>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.85rem', justifyContent: 'center' }}>
          <a
            href="/login"
            style={{
              padding: '0.8rem 1.6rem',
              borderRadius: '10px',
              backgroundColor: '#0ea5e9',
              color: '#0b1220',
              fontWeight: 700,
              fontSize: '0.95rem',
              textDecoration: 'none',
            }}
          >
            Sign In to Business Portal
          </a>
          <a
            href="mailto:vajra.techworks@gmail.com"
            style={{
              padding: '0.8rem 1.6rem',
              borderRadius: '10px',
              backgroundColor: 'rgba(255, 255, 255, 0.06)',
              border: '1px solid rgba(148, 163, 184, 0.28)',
              color: '#e2e8f0',
              fontWeight: 600,
              fontSize: '0.95rem',
              textDecoration: 'none',
            }}
          >
            Contact Support
          </a>
        </div>

        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
            gap: '1rem',
            width: '100%',
            marginTop: '3.5rem',
            textAlign: 'left',
          }}
        >
          <div
            style={{
              padding: '1.35rem',
              borderRadius: '12px',
              background: 'rgba(15, 23, 42, 0.7)',
              border: '1px solid rgba(148, 163, 184, 0.16)',
            }}
          >
            <h2 style={{ fontSize: '1rem', fontWeight: 700, margin: '0 0 0.45rem', color: '#fff' }}>
              Review Assistant
            </h2>
            <p style={{ fontSize: '0.88rem', lineHeight: 1.55, color: '#94a3b8', margin: 0 }}>
              Frictionless QR-powered review drafting, private feedback inbox, and timezone-accurate analytics.
            </p>
          </div>

          <div
            style={{
              padding: '1.35rem',
              borderRadius: '12px',
              background: 'rgba(15, 23, 42, 0.7)',
              border: '1px solid rgba(148, 163, 184, 0.16)',
            }}
          >
            <h2 style={{ fontSize: '1rem', fontWeight: 700, margin: '0 0 0.45rem', color: '#fff' }}>
              Digital Business Card
            </h2>
            <p style={{ fontSize: '0.88rem', lineHeight: 1.55, color: '#94a3b8', margin: 0 }}>
              Branded mobile-first contact cards with direct actions, links, and live portal editing.
            </p>
          </div>

          <div
            style={{
              padding: '1.35rem',
              borderRadius: '12px',
              background: 'rgba(15, 23, 42, 0.7)',
              border: '1px solid rgba(148, 163, 184, 0.16)',
            }}
          >
            <h2 style={{ fontSize: '1rem', fontWeight: 700, margin: '0 0 0.45rem', color: '#fff' }}>
              Unified Owner Portal
            </h2>
            <p style={{ fontSize: '0.88rem', lineHeight: 1.55, color: '#94a3b8', margin: 0 }}>
              Strict tenant isolation, role-guarded authentication, and secure account management.
            </p>
          </div>
        </div>
      </main>

      <footer
        style={{
          padding: '1.25rem 2rem',
          borderTop: '1px solid rgba(148, 163, 184, 0.12)',
          textAlign: 'center',
          fontSize: '0.82rem',
          color: '#64748b',
        }}
      >
        © {new Date().getFullYear()} VAJRA Techworks ·{' '}
        <a href="mailto:vajra.techworks@gmail.com" style={{ color: '#94a3b8', textDecoration: 'none' }}>
          vajra.techworks@gmail.com
        </a>
      </footer>
    </div>
  );
}

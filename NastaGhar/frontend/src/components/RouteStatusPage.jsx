export default function RouteStatusPage({
  variant = 'not-found',
  identifier = '',
  title = '',
  message = '',
}) {
  const isUnavailable = variant === 'unavailable';
  const heading = title || (isUnavailable ? 'Business Unavailable' : 'Page Not Found');
  const code = isUnavailable ? 'UNAVAILABLE' : '404';
  const description =
    message ||
    (isUnavailable
      ? identifier
        ? `The business "${identifier}" could not be found or is no longer active.`
        : 'This business link is unavailable or missing a valid business identifier.'
      : 'The page you requested does not exist or may have been moved.');

  return (
    <div
      style={{
        minHeight: '100vh',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '2rem 1.25rem',
        background: 'linear-gradient(160deg, #0b1220 0%, #111c30 60%, #0f172a 100%)',
        color: '#f8fafc',
        fontFamily: "'Inter', 'DM Sans', system-ui, -apple-system, sans-serif",
      }}
    >
      <main
        role="alert"
        style={{
          maxWidth: '460px',
          width: '100%',
          background: 'rgba(15, 23, 42, 0.9)',
          border: '1px solid rgba(148, 163, 184, 0.2)',
          borderRadius: '16px',
          padding: '2.25rem 1.75rem',
          textAlign: 'center',
          boxShadow: '0 20px 50px rgba(0, 0, 0, 0.35)',
        }}
      >
        <div
          style={{
            display: 'inline-block',
            padding: '0.25rem 0.7rem',
            borderRadius: '999px',
            backgroundColor: isUnavailable
              ? 'rgba(245, 158, 11, 0.14)'
              : 'rgba(14, 165, 233, 0.14)',
            border: isUnavailable
              ? '1px solid rgba(245, 158, 11, 0.35)'
              : '1px solid rgba(14, 165, 233, 0.35)',
            color: isUnavailable ? '#fcd34d' : '#7dd3fc',
            fontSize: '0.72rem',
            fontWeight: 700,
            letterSpacing: '0.08em',
            marginBottom: '1rem',
          }}
        >
          {code}
        </div>

        <h1 style={{ fontSize: '1.5rem', fontWeight: 700, margin: '0 0 0.75rem', color: '#ffffff' }}>
          {heading}
        </h1>
        <p style={{ fontSize: '0.94rem', lineHeight: 1.6, color: '#cbd5e1', margin: '0 0 1.75rem' }}>
          {description}
        </p>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.7rem', justifyContent: 'center' }}>
          <a
            href="/"
            style={{
              padding: '0.65rem 1.2rem',
              borderRadius: '8px',
              backgroundColor: '#0ea5e9',
              color: '#0b1220',
              fontWeight: 600,
              fontSize: '0.88rem',
              textDecoration: 'none',
            }}
          >
            Go to Home
          </a>
          <a
            href="/login"
            style={{
              padding: '0.65rem 1.2rem',
              borderRadius: '8px',
              backgroundColor: 'rgba(255, 255, 255, 0.06)',
              border: '1px solid rgba(148, 163, 184, 0.28)',
              color: '#e2e8f0',
              fontWeight: 600,
              fontSize: '0.88rem',
              textDecoration: 'none',
            }}
          >
            Business Sign In
          </a>
        </div>
      </main>

      <footer style={{ marginTop: '1.5rem', fontSize: '0.78rem', color: '#64748b' }}>
        Powered by VAJRA Techworks
      </footer>
    </div>
  );
}

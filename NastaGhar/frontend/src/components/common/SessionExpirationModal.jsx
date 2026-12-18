export function SessionExpirationModal({
  isOpen,
  remainingSeconds,
  isExtending,
  error,
  onStaySignedIn,
  onSignOut,
}) {
  if (!isOpen) return null;

  const mins = Math.floor(Math.max(0, remainingSeconds) / 60);
  const secs = Math.max(0, remainingSeconds) % 60;
  const formatted = `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="vajra-session-exp-title"
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 9999,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '1rem',
        background: 'rgba(12, 31, 23, 0.65)',
        backdropFilter: 'blur(4px)',
      }}
    >
      <div
        style={{
          width: '100%',
          maxWidth: '420px',
          background: '#FFFFFF',
          borderRadius: '16px',
          border: '1px solid #D4AF37',
          boxShadow: '0 24px 48px rgba(15, 44, 34, 0.25)',
          padding: '1.5rem',
          color: '#173A2C',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', marginBottom: '0.75rem' }}>
          <span
            style={{
              width: '36px',
              height: '36px',
              borderRadius: '10px',
              background: '#FEF3C7',
              color: '#92400E',
              display: 'inline-flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontSize: '1.15rem',
              flexShrink: 0,
            }}
          >
            ⏳
          </span>
          <h2
            id="vajra-session-exp-title"
            style={{ margin: 0, fontSize: '1.1rem', fontWeight: 700, color: '#0F2C22' }}
          >
            Your session is about to expire.
          </h2>
        </div>

        <p style={{ margin: '0 0 1rem', fontSize: '0.9rem', lineHeight: 1.5, color: '#475569' }}>
          For your security, you will be signed out automatically due to inactivity.
        </p>

        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            padding: '0.75rem 1rem',
            borderRadius: '10px',
            background: '#F4F8F5',
            border: '1px solid #DCE5DD',
            marginBottom: '1rem',
          }}
        >
          <span style={{ fontSize: '0.85rem', fontWeight: 600, color: '#174D3A' }}>
            Remaining session time
          </span>
          <span
            style={{
              fontSize: '1.2rem',
              fontWeight: 800,
              fontVariantNumeric: 'tabular-nums',
              color: remainingSeconds <= 15 ? '#B91C1C' : '#0F5132',
            }}
          >
            {formatted}
          </span>
        </div>

        {error && (
          <div
            role="alert"
            style={{
              marginBottom: '0.9rem',
              padding: '0.6rem 0.75rem',
              borderRadius: '8px',
              background: '#FEF2F2',
              border: '1px solid #FECACA',
              color: '#991B1B',
              fontSize: '0.83rem',
            }}
          >
            {error}
          </div>
        )}

        <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'flex-end', flexWrap: 'wrap' }}>
          <button
            type="button"
            onClick={onSignOut}
            disabled={isExtending}
            style={{
              padding: '0.6rem 1rem',
              borderRadius: '10px',
              border: '1px solid #CBD5E1',
              background: '#FFFFFF',
              color: '#334155',
              fontWeight: 600,
              fontSize: '0.88rem',
              cursor: 'pointer',
            }}
          >
            Sign Out
          </button>
          <button
            type="button"
            onClick={onStaySignedIn}
            disabled={isExtending}
            style={{
              padding: '0.6rem 1.15rem',
              borderRadius: '10px',
              border: '1px solid #0F5132',
              background: 'linear-gradient(135deg, #174D3A 0%, #0F392A 100%)',
              color: '#FFFFFF',
              fontWeight: 700,
              fontSize: '0.88rem',
              cursor: 'pointer',
            }}
          >
            {isExtending ? 'Extending...' : 'Stay Signed In'}
          </button>
        </div>
      </div>
    </div>
  );
}

export default SessionExpirationModal;

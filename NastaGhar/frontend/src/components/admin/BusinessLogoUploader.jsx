import { useState, useRef, useEffect } from 'react';
import { apiFetch } from '../../lib/api';

const MAX_LOGO_BYTES = 2 * 1024 * 1024;
const ALLOWED_MIME_TYPES = new Set(['image/png', 'image/jpeg', 'image/webp']);
const ALLOWED_EXT_RE = /\.(png|jpe?g|webp)$/i;

export function validateBusinessLogoFile(file) {
  if (!file) return 'Please choose an image file.';
  const type = String(file.type || '').toLowerCase();
  const name = String(file.name || '').toLowerCase();
  if (type === 'image/svg+xml' || name.endsWith('.svg')) {
    return 'SVG files are rejected for security. Upload a PNG, JPG, JPEG, or WebP image.';
  }
  if ((type && !ALLOWED_MIME_TYPES.has(type)) || (!type && !ALLOWED_EXT_RE.test(name))) {
    return 'Invalid file format. Please upload PNG, JPG, JPEG, or WebP.';
  }
  if (file.size > MAX_LOGO_BYTES) {
    return 'File is too large. Maximum allowed logo size is 2 MiB.';
  }
  return '';
}

export default function BusinessLogoUploader({
  businessId = '',
  logoUrl = '',
  onLogoUpdated,
  stagedMode = false,
  stagedFile = null,
  onStageFile,
  disabled = false,
}) {
  const fileInputRef = useRef(null);
  const [isUploading, setIsUploading] = useState(false);
  const [isRemoving, setIsRemoving] = useState(false);
  const [confirmRemove, setConfirmRemove] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [successMsg, setSuccessMsg] = useState('');
  const [previewFailed, setPreviewFailed] = useState(false);
  const [stagedPreviewUrl, setStagedPreviewUrl] = useState('');

  useEffect(() => {
    setPreviewFailed(false);
    setConfirmRemove(false);
  }, [logoUrl, businessId]);

  useEffect(() => {
    if (!stagedMode || !stagedFile) {
      setStagedPreviewUrl('');
      return undefined;
    }
    const objUrl = URL.createObjectURL(stagedFile);
    setStagedPreviewUrl(objUrl);
    return () => URL.revokeObjectURL(objUrl);
  }, [stagedMode, stagedFile]);

  const activePreviewUrl = stagedMode ? stagedPreviewUrl : (previewFailed ? '' : (logoUrl || '').trim());
  const hasLogo = Boolean(activePreviewUrl);

  const handleFileChange = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;

    setErrorMsg('');
    setSuccessMsg('');
    setConfirmRemove(false);

    const validationError = validateBusinessLogoFile(file);
    if (validationError) {
      setErrorMsg(validationError);
      return;
    }

    if (stagedMode) {
      onStageFile?.(file);
      setSuccessMsg(`Selected ${file.name} (will upload on create).`);
      return;
    }

    if (!businessId) {
      setErrorMsg('Save or select a business before uploading a logo.');
      return;
    }

    setIsUploading(true);
    try {
      const formData = new FormData();
      formData.append('file', file);
      const res = await apiFetch(
        `/api/platform/businesses/${encodeURIComponent(businessId)}/shared-profile/logo`,
        { method: 'POST', body: formData }
      );
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || 'Logo upload failed. Existing logo preserved.');
      }
      setPreviewFailed(false);
      onLogoUpdated?.(data.logo_path || '');
      setSuccessMsg('Business logo uploaded.');
    } catch (err) {
      setErrorMsg(err.message || 'Logo upload failed. Existing logo preserved.');
    } finally {
      setIsUploading(false);
    }
  };

  const handleRemove = async () => {
    setErrorMsg('');
    setSuccessMsg('');
    if (stagedMode) {
      onStageFile?.(null);
      setConfirmRemove(false);
      return;
    }
    if (!businessId) return;

    setIsRemoving(true);
    try {
      const res = await apiFetch(
        `/api/platform/businesses/${encodeURIComponent(businessId)}/shared-profile/logo`,
        { method: 'DELETE' }
      );
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || 'Failed to remove logo.');
      }
      setConfirmRemove(false);
      setPreviewFailed(false);
      onLogoUpdated?.('');
      setSuccessMsg('Business logo removed.');
    } catch (err) {
      setErrorMsg(err.message || 'Failed to remove logo.');
    } finally {
      setIsRemoving(false);
    }
  };

  const busy = disabled || isUploading || isRemoving;

  return (
    <div
      data-testid="business-logo-uploader"
      style={{
        gridColumn: '1 / -1',
        border: '1px solid #DDE4DE',
        borderRadius: '12px',
        padding: '14px 16px',
        backgroundColor: '#FAFBF9',
        display: 'flex',
        flexDirection: 'column',
        gap: '12px',
      }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
        <span className="vajra-form-label" style={{ margin: 0, fontWeight: 700, fontSize: '0.88rem' }}>
          Business Logo
        </span>
        <span
          data-testid="business-logo-status-badge"
          style={{
            fontSize: '0.74rem',
            fontWeight: 600,
            padding: '2px 9px',
            borderRadius: '9999px',
            backgroundColor: hasLogo ? '#E7F3ED' : '#EBF2FA',
            color: hasLogo ? '#174F3D' : '#1E4E8C',
          }}
        >
          {hasLogo ? 'Logo uploaded' : 'No logo uploaded'}
        </span>
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: '14px', flexWrap: 'wrap' }}>
        <div
          style={{
            width: '68px',
            height: '68px',
            borderRadius: '12px',
            border: '1px dashed #CBD5E1',
            backgroundColor: '#FFFFFF',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            overflow: 'hidden',
            flexShrink: 0,
          }}
        >
          {hasLogo ? (
            <img
              src={activePreviewUrl}
              alt="Business Logo Preview"
              data-testid="business-logo-preview-img"
              onError={() => setPreviewFailed(true)}
              style={{ width: '100%', height: '100%', objectFit: 'contain', padding: '4px' }}
            />
          ) : (
            <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#64748B" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <rect x="3" y="3" width="18" height="18" rx="3" />
              <circle cx="8.5" cy="8.5" r="1.5" />
              <path d="M21 15l-5-5L5 21" />
            </svg>
          )}
        </div>

        <div style={{ flex: '1 1 220px', minWidth: 0 }}>
          <div style={{ fontWeight: 700, fontSize: '0.92rem', color: '#0F172A' }}>
            {hasLogo ? 'Active business logo' : 'Upload your business logo'}
          </div>
          <div style={{ fontSize: '0.78rem', color: '#475569', marginTop: '2px' }}>
            PNG, JPG, JPEG, or WebP (max 2 MiB)
          </div>
          <div style={{ fontSize: '0.75rem', color: '#64748B', marginTop: '2px' }}>
            Recommended: square image with transparent background. SVG is rejected for security.
          </div>
        </div>
      </div>

      <input
        ref={fileInputRef}
        type="file"
        accept="image/png,image/jpeg,image/webp"
        data-testid="business-logo-file-input"
        style={{ display: 'none' }}
        onChange={handleFileChange}
        disabled={busy}
      />

      {!hasLogo ? (
        <button
          type="button"
          data-testid="business-logo-upload-btn"
          disabled={busy}
          onClick={() => fileInputRef.current?.click()}
          style={{
            width: '100%',
            padding: '9px 14px',
            borderRadius: '9999px',
            border: '1px solid #CBD5E1',
            backgroundColor: '#FFFFFF',
            color: '#0F172A',
            fontWeight: 600,
            fontSize: '0.86rem',
            cursor: busy ? 'not-allowed' : 'pointer',
            display: 'inline-flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: '8px',
          }}
        >
          <span aria-hidden="true">↑</span>
          <span>{isUploading ? 'Uploading Logo...' : 'Upload Logo'}</span>
        </button>
      ) : (
        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', alignItems: 'center' }}>
          <button
            type="button"
            data-testid="business-logo-replace-btn"
            disabled={busy}
            onClick={() => fileInputRef.current?.click()}
            style={{
              padding: '7px 14px',
              borderRadius: '8px',
              border: '1px solid #CBD5E1',
              backgroundColor: '#FFFFFF',
              color: '#0F172A',
              fontWeight: 600,
              fontSize: '0.82rem',
              cursor: busy ? 'not-allowed' : 'pointer',
            }}
          >
            {isUploading ? 'Uploading...' : 'Replace Logo'}
          </button>

          {!confirmRemove ? (
            <button
              type="button"
              data-testid="business-logo-remove-btn"
              disabled={busy}
              onClick={() => setConfirmRemove(true)}
              style={{
                padding: '7px 14px',
                borderRadius: '8px',
                border: '1px solid #FECACA',
                backgroundColor: '#FEF2F2',
                color: '#B91C1C',
                fontWeight: 600,
                fontSize: '0.82rem',
                cursor: busy ? 'not-allowed' : 'pointer',
              }}
            >
              Remove Logo
            </button>
          ) : (
            <div style={{ display: 'inline-flex', gap: '6px', alignItems: 'center' }}>
              <button
                type="button"
                data-testid="business-logo-confirm-remove-btn"
                disabled={busy}
                onClick={handleRemove}
                style={{
                  padding: '7px 12px',
                  borderRadius: '8px',
                  border: '1px solid #DC2626',
                  backgroundColor: '#DC2626',
                  color: '#FFFFFF',
                  fontWeight: 600,
                  fontSize: '0.8rem',
                  cursor: busy ? 'not-allowed' : 'pointer',
                }}
              >
                {isRemoving ? 'Removing...' : 'Confirm Remove'}
              </button>
              <button
                type="button"
                data-testid="business-logo-cancel-remove-btn"
                disabled={busy}
                onClick={() => setConfirmRemove(false)}
                style={{
                  padding: '7px 12px',
                  borderRadius: '8px',
                  border: '1px solid #CBD5E1',
                  backgroundColor: '#FFFFFF',
                  color: '#475569',
                  fontWeight: 600,
                  fontSize: '0.8rem',
                  cursor: busy ? 'not-allowed' : 'pointer',
                }}
              >
                Cancel
              </button>
            </div>
          )}
        </div>
      )}

      {errorMsg && (
        <div data-testid="business-logo-error" role="alert" style={{ fontSize: '0.8rem', color: '#B91C1C', fontWeight: 500 }}>
          {errorMsg}
        </div>
      )}
      {successMsg && (
        <div data-testid="business-logo-success" role="status" style={{ fontSize: '0.8rem', color: '#15803D', fontWeight: 500 }}>
          ✓ {successMsg}
        </div>
      )}
    </div>
  );
}

import { useState, useEffect, useCallback } from 'react';
import { apiFetch } from '../../lib/api';

const TABS = [
  { id: 'business', label: 'Business Info' },
  { id: 'owner', label: 'Owner' },
  { id: 'products', label: 'Products & Plan' },
  { id: 'billing', label: 'Billing' },
  { id: 'security', label: 'Security' },
  { id: 'identity', label: 'Identity & URLs' },
];

const PLAN_PRICES = { starter: 999, growth: 1699, 'business-pro': 2199 };

export default function EditTenantDrawer({
  tenantId,
  onClose,
  onUpdated,
  onRequestToggleStatus,
  onUpdateEntitlements,
}) {
  const [tab, setTab] = useState('business');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const [details, setDetails] = useState(null);
  const [lifecycle, setLifecycle] = useState(null);
  const [subs, setSubs] = useState([]);

  const [form, setForm] = useState({
    business_name: '',
    category: '',
    branch: '',
    description: '',
    tagline: '',
    contact_phone: '',
    contact_email: '',
    address: '',
    website_url: '',
    opening_hours: '',
    review_url: '',
    instagram_url: '',
    facebook_url: '',
    whatsapp_url: '',
    owner_name: '',
  });

  const [renewForm, setRenewForm] = useState({
    plan_code: 'starter',
    billing_cycle: '12_months',
    discount_amount: '0',
    payment_status: 'paid',
    payment_reference: '',
    action: 'renewed',
  });

  const [recoveryForm, setRecoveryForm] = useState({
    replacement_email: '',
    reason: '',
    admin_password: '',
  });

  const loadAll = useCallback(async () => {
    if (!tenantId) return;
    setLoading(true);
    setError('');
    try {
      const [detRes, lifeRes, subRes] = await Promise.all([
        apiFetch(`/api/platform/tenants/${encodeURIComponent(tenantId)}`),
        apiFetch(`/api/platform/tenants/${encodeURIComponent(tenantId)}/lifecycle`),
        apiFetch(`/api/platform/tenants/${encodeURIComponent(tenantId)}/subscriptions`),
      ]);
      if (detRes.ok) {
        const d = await detRes.json();
        setDetails(d);
        const p = d.profile || {};
        setForm({
          business_name: d.business_name || '',
          category: d.category || '',
          branch: d.branch || '',
          description: d.description || '',
          tagline: p.tagline || '',
          contact_phone: d.contact_phone || p.phone_number || '',
          contact_email: d.contact_email || p.email || '',
          address: p.address || '',
          website_url: p.website_url || '',
          opening_hours: p.opening_hours || '',
          review_url: d.review_url || '',
          instagram_url: p.instagram_url || '',
          facebook_url: p.facebook_url || '',
          whatsapp_url: p.whatsapp_url || '',
          owner_name: d.owner_name || '',
        });
        setDirty(false);
      } else {
        const err = await detRes.json().catch(() => ({}));
        setError(err.detail || 'Failed to load tenant details.');
      }
      if (lifeRes.ok) {
        const l = await lifeRes.json();
        setLifecycle(l);
        if (l?.subscription?.plan_code) {
          setRenewForm((prev) => ({ ...prev, plan_code: l.subscription.plan_code }));
        }
      }
      if (subRes.ok) {
        const s = await subRes.json();
        setSubs(Array.isArray(s) ? s : []);
      }
    } catch {
      setError('Network error loading tenant information.');
    } finally {
      setLoading(false);
    }
  }, [tenantId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleClose = () => {
    if (dirty && !window.confirm('You have unsaved changes. Discard them and close?')) {
      return;
    }
    onClose();
  };

  const setField = (key, val) => {
    setForm((p) => ({ ...p, [key]: val }));
    setDirty(true);
    setSuccess('');
  };

  const handleSaveBusiness = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const res = await apiFetch(`/api/platform/tenants/${encodeURIComponent(tenantId)}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(form),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setError(data.detail || 'Failed to save tenant changes.');
      } else {
        setDirty(false);
        setSuccess(`Saved changes (${(data.updated_fields || []).length} field(s) updated).`);
        await loadAll();
        if (onUpdated) onUpdated();
      }
    } catch {
      setError('Network error saving tenant changes.');
    } finally {
      setSaving(false);
    }
  };

  const handleRenewSubmit = async (e) => {
    e.preventDefault();
    if (!window.confirm(`Apply subscription ${renewForm.action} for '${details?.business_name || tenantId}'?`)) return;
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const res = await apiFetch(`/api/platform/tenants/${encodeURIComponent(tenantId)}/subscription/renew`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          plan_code: renewForm.plan_code,
          billing_cycle: renewForm.billing_cycle,
          discount_amount: Number(renewForm.discount_amount || 0) || 0,
          payment_status: renewForm.payment_status,
          payment_reference: renewForm.payment_reference.trim(),
          action: renewForm.action,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setError(data.detail || 'Failed to update subscription.');
      } else {
        setSuccess(`Subscription ${renewForm.action} successfully${data.subscription?.receipt_number ? ` (Receipt: ${data.subscription.receipt_number})` : ''}.`);
        await loadAll();
        if (onUpdated) onUpdated();
      }
    } catch {
      setError('Network error updating subscription.');
    } finally {
      setSaving(false);
    }
  };

  const handleRevokeSessions = async () => {
    if (!window.confirm(`Revoke ALL active sessions for '${details?.business_name || tenantId}'? Active owners will need to sign in again.`)) return;
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const res = await apiFetch(`/api/platform/tenants/${encodeURIComponent(tenantId)}/revoke-sessions`, { method: 'POST' });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setError(data.detail || 'Failed to revoke sessions.');
      } else {
        setSuccess(`Revoked ${data.revoked_sessions ?? 0} active session(s).`);
        await loadAll();
      }
    } catch {
      setError('Network error revoking sessions.');
    } finally {
      setSaving(false);
    }
  };

  const handleResendActivation = async () => {
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const res = await apiFetch(`/api/platform/tenants/${encodeURIComponent(tenantId)}/resend-activation`, { method: 'POST' });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) setError(data.detail || 'Could not resend activation email.');
      else {
        setSuccess(`Activation email status: ${data.status || 'queued'}.`);
        await loadAll();
      }
    } catch {
      setError('Network error resending activation.');
    } finally {
      setSaving(false);
    }
  };

  const handleManualRecovery = async (e) => {
    e.preventDefault();
    if (!window.confirm('Initiate verified owner email change? Existing active sessions for this owner will be revoked.')) return;
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      const res = await apiFetch(`/api/platform/tenants/${encodeURIComponent(tenantId)}/manual-recovery`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(recoveryForm),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) setError(data.detail || 'Manual recovery failed.');
      else {
        setSuccess(data.message || 'Verification sent to replacement email.');
        setRecoveryForm({ replacement_email: '', reason: '', admin_password: '' });
        await loadAll();
      }
    } catch {
      setError('Network error initiating recovery.');
    } finally {
      setSaving(false);
    }
  };

  const entitlements = details?.entitlements || [];
  const planPrice = PLAN_PRICES[renewForm.plan_code] || 999;
  const finalAmount = Math.max(0, planPrice - (Number(renewForm.discount_amount || 0) || 0));

  return (
    <div className="admin-modal-backdrop" onClick={handleClose} role="presentation">
      <div
        className="admin-modal"
        role="dialog"
        aria-modal="true"
        aria-label="Edit Tenant"
        data-testid="edit-tenant-drawer"
        onClick={(e) => e.stopPropagation()}
        style={{ maxWidth: '760px', width: '95vw', maxHeight: '90vh', display: 'flex', flexDirection: 'column', padding: 0, overflow: 'hidden' }}
      >
        {/* Header */}
        <div style={{ padding: '18px 24px', borderBottom: '1px solid #E3E8E3', display: 'flex', justifyContent: 'space-between', alignItems: 'center', background: '#FFFFFF' }}>
          <div>
            <h2 style={{ margin: 0, fontSize: '18px', color: '#26352D' }}>
              Edit Tenant{details?.business_name ? ` — ${details.business_name}` : ''}
            </h2>
            <p style={{ margin: '2px 0 0', fontSize: '12px', color: '#718078' }}>
              ID: <code>{tenantId}</code> {details?.slug ? <>&middot; Slug: <code>{details.slug}</code></> : null}
            </p>
          </div>
          <button type="button" className="admin-modal-close" onClick={handleClose} aria-label="Close Edit Tenant">×</button>
        </div>

        {/* Section Tabs */}
        <div role="tablist" style={{ display: 'flex', flexShrink: 0, gap: '4px', overflowX: 'auto', padding: '10px 24px', borderBottom: '1px solid #E3E8E3', background: '#F5F3EC' }}>
          {TABS.map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={tab === t.id}
              data-testid={`edit-tab-${t.id}`}
              onClick={() => setTab(t.id)}
              style={{
                padding: '7px 13px',
                borderRadius: '6px',
                border: '1px solid ' + (tab === t.id ? '#174D3A' : 'transparent'),
                background: tab === t.id ? '#174D3A' : 'transparent',
                color: tab === t.id ? '#FFFFFF' : '#26352D',
                fontSize: '13px',
                fontWeight: 600,
                cursor: 'pointer',
                whiteSpace: 'nowrap',
              }}
            >
              {t.label}
            </button>
          ))}
        </div>

        {/* Content */}
        <div style={{ padding: '20px 24px', overflowY: 'auto', flex: 1, background: '#FFFFFF' }}>
          {error && <div className="admin-alert admin-alert-danger" role="alert" style={{ marginBottom: '14px' }}>{error}</div>}
          {success && <div className="admin-alert" role="status" style={{ marginBottom: '14px', background: '#E8F5EE', color: '#1D7A4D', border: '1px solid #BFE4CE' }}>{success}</div>}

          {loading ? (
            <div style={{ padding: '32px', textAlign: 'center', color: '#718078' }}>Loading tenant configuration…</div>
          ) : tab === 'business' ? (
            <form onSubmit={handleSaveBusiness} style={{ display: 'grid', gap: '12px' }}>
              <div className="form-grid-2">
                <label className="admin-form-group"><span className="admin-label-text">Business Name *</span><input className="admin-input" required value={form.business_name} onChange={(e) => setField('business_name', e.target.value)} /></label>
                <label className="admin-form-group"><span className="admin-label-text">Category</span><input className="admin-input" value={form.category} onChange={(e) => setField('category', e.target.value)} /></label>
                <label className="admin-form-group"><span className="admin-label-text">Branch / Location</span><input className="admin-input" value={form.branch} onChange={(e) => setField('branch', e.target.value)} /></label>
                <label className="admin-form-group"><span className="admin-label-text">Tagline</span><input className="admin-input" value={form.tagline} onChange={(e) => setField('tagline', e.target.value)} /></label>
                <label className="admin-form-group"><span className="admin-label-text">Contact Phone</span><input className="admin-input" value={form.contact_phone} onChange={(e) => setField('contact_phone', e.target.value)} /></label>
                <label className="admin-form-group"><span className="admin-label-text">Business Email</span><input type="email" className="admin-input" value={form.contact_email} onChange={(e) => setField('contact_email', e.target.value)} /></label>
                <label className="admin-form-group"><span className="admin-label-text">Website</span><input className="admin-input" placeholder="https://..." value={form.website_url} onChange={(e) => setField('website_url', e.target.value)} /></label>
                <label className="admin-form-group"><span className="admin-label-text">Operating Hours</span><input className="admin-input" placeholder="Mon–Sun: 9 AM – 10 PM" value={form.opening_hours} onChange={(e) => setField('opening_hours', e.target.value)} /></label>
              </div>
              <label className="admin-form-group"><span className="admin-label-text">Address</span><input className="admin-input" value={form.address} onChange={(e) => setField('address', e.target.value)} /></label>
              <label className="admin-form-group"><span className="admin-label-text">Description</span><textarea className="admin-input" rows={3} value={form.description} onChange={(e) => setField('description', e.target.value)} /></label>
              <label className="admin-form-group"><span className="admin-label-text">Google Review URL (HTTPS)</span><input type="url" className="admin-input" placeholder="https://g.page/r/..." value={form.review_url} onChange={(e) => setField('review_url', e.target.value)} /></label>
              <div className="form-grid-2">
                <label className="admin-form-group"><span className="admin-label-text">Instagram URL</span><input className="admin-input" value={form.instagram_url} onChange={(e) => setField('instagram_url', e.target.value)} /></label>
                <label className="admin-form-group"><span className="admin-label-text">Facebook URL</span><input className="admin-input" value={form.facebook_url} onChange={(e) => setField('facebook_url', e.target.value)} /></label>
                <label className="admin-form-group"><span className="admin-label-text">WhatsApp URL</span><input className="admin-input" value={form.whatsapp_url} onChange={(e) => setField('whatsapp_url', e.target.value)} /></label>
              </div>
              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '8px', borderTop: '1px solid #E3E8E3', paddingTop: '14px' }}>
                <button type="button" className="vajra-btn vajra-btn-secondary" onClick={handleClose} disabled={saving}>Cancel</button>
                <button type="submit" className="vajra-btn vajra-btn-primary" data-testid="edit-save-business-btn" disabled={saving || !dirty}>
                  {saving ? 'Saving…' : 'Save Changes'}
                </button>
              </div>
            </form>
          ) : tab === 'owner' ? (
            <div style={{ display: 'grid', gap: '16px' }}>
              <form onSubmit={handleSaveBusiness} style={{ display: 'grid', gap: '12px' }}>
                <div className="form-grid-2">
                  <label className="admin-form-group"><span className="admin-label-text">Owner Name</span><input className="admin-input" value={form.owner_name} onChange={(e) => setField('owner_name', e.target.value)} /></label>
                  <label className="admin-form-group"><span className="admin-label-text">Registered Email (verified change required below)</span><input className="admin-input" value={details?.owner_email || '—'} disabled readOnly /></label>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px' }}>
                  <span style={{ fontSize: '13px', color: '#718078' }}>
                    Activation Status: <strong>{lifecycle?.owners?.[0]?.activated ? 'Activated' : 'Pending Activation'}</strong>
                  </span>
                  <div style={{ display: 'flex', gap: '8px' }}>
                    <button type="button" className="vajra-btn vajra-btn-secondary" onClick={handleResendActivation} disabled={saving}>Resend Activation</button>
                    <button type="submit" className="vajra-btn vajra-btn-primary" disabled={saving || !dirty}>{saving ? 'Saving…' : 'Save Owner Name'}</button>
                  </div>
                </div>
              </form>

              <form onSubmit={handleManualRecovery} style={{ borderTop: '1px solid #E3E8E3', paddingTop: '14px', display: 'grid', gap: '10px' }}>
                <h3 style={{ margin: 0, fontSize: '14px', color: '#26352D' }}>Verified Owner Email Change (Support Recovery)</h3>
                <div className="form-grid-2">
                  <input type="email" required className="admin-input" placeholder="Replacement email address" value={recoveryForm.replacement_email} onChange={(e) => setRecoveryForm((p) => ({ ...p, replacement_email: e.target.value }))} />
                  <input type="text" required minLength={5} className="admin-input" placeholder="Verification reason (audit log)" value={recoveryForm.reason} onChange={(e) => setRecoveryForm((p) => ({ ...p, reason: e.target.value }))} />
                </div>
                <input type="password" required className="admin-input" placeholder="Super Admin current password (reauthentication)" value={recoveryForm.admin_password} onChange={(e) => setRecoveryForm((p) => ({ ...p, admin_password: e.target.value }))} />
                <div>
                  <button type="submit" className="vajra-btn vajra-btn-secondary" disabled={saving}>Initiate Verified Email Change</button>
                </div>
              </form>
            </div>
          ) : tab === 'products' ? (
            <div style={{ display: 'grid', gap: '18px' }}>
              <div>
                <h3 style={{ margin: '0 0 8px', fontSize: '14px', color: '#26352D' }}>Product Package Access</h3>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                  {[
                    { label: 'Full Suite (A + B)', ents: ['review_manager', 'digital_card'] },
                    { label: 'Review System Only (A)', ents: ['review_manager'] },
                    { label: 'Digital Card Only (B)', ents: ['digital_card'] },
                  ].map((opt) => {
                    const isActive = opt.ents.length === entitlements.length && opt.ents.every((e) => entitlements.includes(e));
                    return (
                      <button
                        key={opt.label}
                        type="button"
                        className={`vajra-btn ${isActive ? 'vajra-btn-selected' : 'vajra-btn-secondary'}`}
                        disabled={isActive || saving}
                        onClick={async () => {
                          if (!window.confirm(`Change product access for '${details?.business_name || tenantId}' to ${opt.label}?`)) return;
                          if (onUpdateEntitlements) await onUpdateEntitlements(details, opt.ents);
                          await loadAll();
                        }}
                      >
                        {opt.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              <form onSubmit={handleRenewSubmit} style={{ borderTop: '1px solid #E3E8E3', paddingTop: '14px', display: 'grid', gap: '12px' }}>
                <h3 style={{ margin: 0, fontSize: '14px', color: '#26352D' }}>Renew, Upgrade or Downgrade Subscription</h3>
                <div className="form-grid-2">
                  <label className="admin-form-group"><span className="admin-label-text">Action</span>
                    <select className="admin-input" value={renewForm.action} onChange={(e) => setRenewForm((p) => ({ ...p, action: e.target.value }))}>
                      <option value="renewed">Renew</option>
                      <option value="upgraded">Upgrade Plan</option>
                      <option value="downgraded">Downgrade Plan</option>
                    </select>
                  </label>
                  <label className="admin-form-group"><span className="admin-label-text">Plan</span>
                    <select className="admin-input" value={renewForm.plan_code} onChange={(e) => setRenewForm((p) => ({ ...p, plan_code: e.target.value }))}>
                      <option value="starter">Starter (₹999/yr)</option>
                      <option value="growth">Growth (₹1,699/yr)</option>
                      <option value="business-pro">Business Pro (₹2,199/yr)</option>
                    </select>
                  </label>
                  <label className="admin-form-group"><span className="admin-label-text">Duration</span>
                    <select className="admin-input" value={renewForm.billing_cycle} onChange={(e) => setRenewForm((p) => ({ ...p, billing_cycle: e.target.value }))}>
                      <option value="12_months">12 Months</option>
                      <option value="6_months">6 Months</option>
                    </select>
                  </label>
                  <label className="admin-form-group"><span className="admin-label-text">Payment Status</span>
                    <select className="admin-input" value={renewForm.payment_status} onChange={(e) => setRenewForm((p) => ({ ...p, payment_status: e.target.value }))}>
                      <option value="paid">Paid / Confirmed</option>
                      <option value="manual_confirmed">Manually Confirmed</option>
                      <option value="pending">Pending Payment</option>
                    </select>
                  </label>
                  <label className="admin-form-group"><span className="admin-label-text">Discount (INR)</span>
                    <input type="number" min={0} max={planPrice} className="admin-input" value={renewForm.discount_amount} onChange={(e) => setRenewForm((p) => ({ ...p, discount_amount: e.target.value }))} />
                  </label>
                  <label className="admin-form-group"><span className="admin-label-text">Payment Reference</span>
                    <input className="admin-input" placeholder="UPI / Bank Ref" value={renewForm.payment_reference} onChange={(e) => setRenewForm((p) => ({ ...p, payment_reference: e.target.value }))} />
                  </label>
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span style={{ fontSize: '13px', color: '#26352D' }}>Final Payable: <strong>₹{finalAmount.toLocaleString('en-IN')} INR</strong></span>
                  <button type="submit" className="vajra-btn vajra-btn-primary" disabled={saving}>{saving ? 'Updating…' : 'Apply Subscription Change'}</button>
                </div>
              </form>
            </div>
          ) : tab === 'billing' ? (
            <div style={{ display: 'grid', gap: '12px' }}>
              <h3 style={{ margin: 0, fontSize: '14px', color: '#26352D' }}>Immutable Subscription &amp; Payment History</h3>
              {subs.length === 0 ? (
                <p style={{ fontSize: '13px', color: '#718078' }}>No subscription or payment records exist for this tenant.</p>
              ) : (
                <div style={{ overflowX: 'auto' }}>
                  <table className="admin-table" style={{ fontSize: '12.5px' }}>
                    <thead>
                      <tr><th>Plan</th><th>Period</th><th>Amount</th><th>Provider / Mode</th><th>Reference</th><th>Status</th><th>Receipt</th></tr>
                    </thead>
                    <tbody>
                      {subs.map((s) => (
                        <tr key={s.id}>
                          <td><strong>{s.plan_name}</strong></td>
                          <td>{s.activation_date_str} → {s.expiry_date_str}</td>
                          <td>{s.final_amount != null ? `${s.currency} ${Number(s.final_amount).toLocaleString('en-IN')}` : '—'}</td>
                          <td>{s.payment_provider || 'manual'} ({s.payment_mode || 'live'})</td>
                          <td style={{ fontFamily: 'monospace', fontSize: '11.5px' }}>
                            {s.razorpay_payment_id || s.payment_reference || '—'}
                            {s.razorpay_order_id ? <div style={{ color: '#718078' }}>{s.razorpay_order_id}</div> : null}
                          </td>
                          <td>{s.payment_status} ({s.status})</td>
                          <td>
                            {s.receipt_number ? (
                              <a href={`/api/platform/tenants/${encodeURIComponent(tenantId)}/subscriptions/${encodeURIComponent(s.id)}/receipt`} target="_blank" rel="noopener noreferrer" style={{ color: '#174D3A', fontWeight: 600 }}>
                                {s.receipt_number} PDF
                              </a>
                            ) : '—'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          ) : tab === 'security' ? (
            <div style={{ display: 'grid', gap: '16px' }}>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '10px' }}>
                <button
                  type="button"
                  className={`vajra-btn ${details?.status === 'active' ? 'vajra-btn-danger' : 'vajra-btn-primary'}`}
                  onClick={() => { if (onRequestToggleStatus && details) onRequestToggleStatus(details); }}
                >
                  {details?.status === 'active' ? 'Suspend Tenant' : 'Reactivate Tenant'}
                </button>
                <button type="button" className="vajra-btn vajra-btn-secondary" onClick={handleRevokeSessions} disabled={saving}>
                  Revoke All Active Sessions
                </button>
              </div>
              <div>
                <h3 style={{ margin: '0 0 8px', fontSize: '14px', color: '#26352D' }}>Recent Security Audit Events</h3>
                {Array.isArray(lifecycle?.security_audit) && lifecycle.security_audit.length > 0 ? (
                  <div style={{ display: 'grid', gap: '6px', fontSize: '12.5px' }}>
                    {lifecycle.security_audit.slice(0, 10).map((a) => (
                      <div key={a.id} style={{ padding: '8px 10px', border: '1px solid #E3E8E3', borderRadius: '6px', display: 'flex', justifyContent: 'space-between', gap: '8px' }}>
                        <span><strong>{a.event_type}</strong> — {a.reason}</span>
                        <span style={{ color: '#718078', whiteSpace: 'nowrap' }}>{a.created_at ? new Date(a.created_at * 1000).toLocaleString() : ''}</span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p style={{ fontSize: '13px', color: '#718078' }}>No security audit events recorded yet.</p>
                )}
              </div>
            </div>
          ) : (
            <div style={{ display: 'grid', gap: '12px' }}>
              <div className="form-grid-2">
                <label className="admin-form-group"><span className="admin-label-text">Internal Tenant ID (Immutable)</span><input className="admin-input" value={details?.id || tenantId} disabled readOnly /></label>
                <label className="admin-form-group"><span className="admin-label-text">Business URL Slug (Locked to preserve QR codes)</span><input className="admin-input" value={details?.slug || '—'} disabled readOnly /></label>
              </div>
              <p style={{ margin: 0, fontSize: '12.5px', color: '#718078' }}>
                Tenant ID and URL slug remain read-only after creation to prevent breaking printed QR codes and previously distributed customer links.
              </p>
              {lifecycle?.urls && (
                <div style={{ borderTop: '1px solid #E3E8E3', paddingTop: '12px', display: 'grid', gap: '6px', fontSize: '13px' }}>
                  <div><strong>Login URL:</strong> <a href={lifecycle.urls.login_url} target="_blank" rel="noopener noreferrer">{lifecycle.urls.login_url}</a></div>
                  {lifecycle.urls.review_url && <div><strong>Review URL:</strong> <a href={lifecycle.urls.review_url} target="_blank" rel="noopener noreferrer">{lifecycle.urls.review_url}</a></div>}
                  {lifecycle.urls.card_url && <div><strong>Digital Card URL:</strong> <a href={lifecycle.urls.card_url} target="_blank" rel="noopener noreferrer">{lifecycle.urls.card_url}</a></div>}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

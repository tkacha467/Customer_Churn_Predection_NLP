import { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import { usePortalSession } from '../PortalSessionContext';
import { apiFetch } from '../../../lib/api';
import {
  QrCodeIcon,
  DraftIcon,
  MapPinIcon,
  TrendingUpIcon,
  AnalyticsIcon,
  InboxIcon,
  ProfileIcon,
  SecurityIcon,
  RefreshIcon,
  ShieldIcon,
  InfoIcon,
  ArrowRightIcon,
} from '../PortalIcons';

/**
 * Format a Date object to YYYY-MM-DD
 */
function formatDate(d) {
  const year = d.getFullYear();
  const month = String(d.getMonth() + 1).padStart(2, '0');
  const day = String(d.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}

/**
 * Format date string (YYYY-MM-DD) to friendly short label (e.g. "Nov 21" or "Fri 21")
 */
function formatShortDate(dateStr) {
  try {
    const [year, month, day] = dateStr.split('-').map(Number);
    const d = new Date(year, month - 1, day);
    return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  } catch {
    return dateStr;
  }
}

/**
 * Format year-month string (YYYY-MM) to month label (e.g. "Oct '26")
 */
function formatMonthLabel(yearMonthStr) {
  try {
    const [year, month] = yearMonthStr.split('-').map(Number);
    const d = new Date(year, month - 1, 1);
    return d.toLocaleDateString('en-US', { month: 'short', year: '2-digit' });
  } catch {
    return yearMonthStr;
  }
}

/**
 * ProductADashboardOverview
 * Premium, minimal, executive overview for business owners to understand review activity in 5-10 seconds.
 */
/**
 * Helper to select appropriate icon for an activity feed item
 */
function getActivityIcon(desc) {
  const lower = (desc || '').toLowerCase();
  if (lower.includes('google') || lower.includes('link') || lower.includes('redirect')) {
    return <MapPinIcon size={14} />;
  }
  if (lower.includes('qr') || lower.includes('session')) {
    return <QrCodeIcon size={14} />;
  }
  if (lower.includes('draft') || lower.includes('review') || lower.includes('created')) {
    return <DraftIcon size={14} />;
  }
  if (lower.includes('feedback') || lower.includes('note')) {
    return <InboxIcon size={14} />;
  }
  return <TrendingUpIcon size={14} />;
}

export function ProductADashboardOverview({
  businessId: propBusinessId,
  businessName: propBusinessName,
  branchName: propBranchName,
  onNavigateTab,
}) {
  const {
    activeTenant,
    sharedProfile,
    handleSessionExpired,
  } = usePortalSession();

  const businessId = propBusinessId || activeTenant?.id || 'default_business';
  const businessName = propBusinessName || sharedProfile?.business_name || activeTenant?.name || 'Your Restaurant';
  const branchName = propBranchName || sharedProfile?.branch_name || activeTenant?.branch || '';

  // Reporting Period: '7d' (default), '30d', 'all'
  const [selectedPeriod, setSelectedPeriod] = useState('7d');
  const [analytics, setAnalytics] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const activeRequestIdRef = useRef(0);

  // Fetch real analytics data for the selected period
  const fetchDashboardData = useCallback(async (isSilent = false) => {
    const requestId = ++activeRequestIdRef.current;
    if (!isSilent) {
      setIsLoading(true);
    } else {
      setIsRefreshing(true);
    }
    setErrorMsg('');

    try {
      const params = new URLSearchParams();
      if (businessId) params.append('business_id', businessId);

      const today = new Date();
      if (selectedPeriod === '7d') {
        const start = new Date();
        start.setDate(today.getDate() - 6);
        params.append('start_date', formatDate(start));
        params.append('end_date', formatDate(today));
      } else if (selectedPeriod === '30d') {
        const start = new Date();
        start.setDate(today.getDate() - 29);
        params.append('start_date', formatDate(start));
        params.append('end_date', formatDate(today));
      }
      // 'all' passes no date boundaries (lifetime)

      const query = params.toString() ? `?${params.toString()}` : '';
      const res = await apiFetch(`/api/reviews/analytics${query}`);

      if (res.status === 401) {
        handleSessionExpired?.();
        return;
      }

      if (!res.ok) {
        const errJson = await res.json().catch(() => ({}));
        throw new Error(errJson.detail || 'Could not load authentic review activity data.');
      }

      const data = await res.json();
      if (requestId !== activeRequestIdRef.current) {
        // Discard stale response from prior slower request
        return;
      }
      setAnalytics(data);
    } catch (err) {
      if (requestId !== activeRequestIdRef.current) return;
      console.error('[ProductADashboardOverview] Fetch error:', err);
      setErrorMsg(err.message || 'Failed to load dashboard data. Please try again.');
    } finally {
      if (requestId === activeRequestIdRef.current) {
        setIsLoading(false);
        setIsRefreshing(false);
      }
    }
  }, [businessId, selectedPeriod, handleSessionExpired]);

  useEffect(() => {
    fetchDashboardData(false);
  }, [fetchDashboardData]);

  // Derived KPI metrics with safe zero handling
  const qrScans = analytics?.qr_scans ?? 0;
  const totalGenerations = analytics?.total_generations ?? 0;
  const googleClicks = analytics?.google_clicks ?? 0;

  // Conversion Rate & Volume Ratio Semantics
  // When verified funnel tracking is available, display the verified conversion rate.
  // When verified funnel tracking is unavailable, do not label the volume ratio as a verified conversion rate.
  const conversionRateData = useMemo(() => {
    const rawRate = analytics?.conversion_rate_percent != null ? Number(analytics.conversion_rate_percent) : null;
    const eligibleGen = analytics?.eligible_generation_sessions ?? 0;
    const eligibleHandoff = analytics?.eligible_handoff_sessions ?? 0;
    const volumeRate = totalGenerations > 0 ? (googleClicks / totalGenerations) * 100 : 0;
    const isVerifiedFunnel = eligibleGen > 0;

    if (isVerifiedFunnel && rawRate != null && Number.isFinite(rawRate)) {
      return {
        title: 'Draft-to-Link Conversion',
        rateStr: rawRate.toFixed(1),
        description: 'Share of drafts that continued to Google Reviews.',
        subtext: `${eligibleHandoff} of ${eligibleGen} verified sessions reached Google`,
        tooltip: `Strict session funnel: ${eligibleHandoff} converted sessions out of ${eligibleGen} sessions that completed drafts (${rawRate.toFixed(1)}%).`,
        isVerifiedFunnel: true,
      };
    }

    if (totalGenerations > 0) {
      const volStr = volumeRate.toFixed(1);
      return {
        title: 'Google Clicks / Drafts',
        rateStr: volStr,
        description: 'Volume ratio of Google link clicks to drafts created.',
        subtext: 'Historical records lack session-level tracking for verified conversion.',
        tooltip: `Historical records do not have complete session-level tracking. Showing overall volume ratio: ${googleClicks} Google link clicks divided by ${totalGenerations} drafts (${volStr}%).`,
        isVerifiedFunnel: false,
      };
    }

    return {
      title: isVerifiedFunnel ? 'Draft-to-Link Conversion' : 'Google Clicks / Drafts',
      rateStr: '0.0',
      description: isVerifiedFunnel
        ? 'Share of drafts that continued to Google Reviews.'
        : 'Volume ratio of Google link clicks to drafts created.',
      subtext: 'No review drafts recorded in this period.',
      tooltip: 'No review drafts were recorded in this period.',
      isVerifiedFunnel: false,
    };
  }, [analytics, totalGenerations, googleClicks]);

  // Trend Bar Chart Data (Adaptive Day/Month Resolution for Complete Historical Integrity)
  const trendBars = useMemo(() => {
    const heatmap = analytics?.calendar_heatmap || {};
    const monthlyTrends = analytics?.monthly_trends || {};
    const today = new Date();

    let bars = [];
    let isMonthly = false;
    let subtitleText = '';

    if (selectedPeriod === '7d') {
      const daysToShow = 7;
      for (let i = daysToShow - 1; i >= 0; i--) {
        const d = new Date();
        d.setDate(today.getDate() - i);
        const dateKey = formatDate(d);
        bars.push({
          date: dateKey,
          label: formatShortDate(dateKey),
          count: heatmap[dateKey] || 0,
        });
      }
      subtitleText = 'All customer digital interactions (QR scans, drafts, ratings & redirects) over the last 7 days';
    } else if (selectedPeriod === '30d') {
      const daysToShow = 30;
      for (let i = daysToShow - 1; i >= 0; i--) {
        const d = new Date();
        d.setDate(today.getDate() - i);
        const dateKey = formatDate(d);
        bars.push({
          date: dateKey,
          label: formatShortDate(dateKey),
          count: heatmap[dateKey] || 0,
        });
      }
      subtitleText = 'All customer digital interactions (QR scans, drafts, ratings & redirects) over the last 30 days';
    } else {
      // 'all' (All Time / Lifetime)
      const dateKeys = Object.keys(heatmap).sort();
      if (dateKeys.length === 0) {
        bars = [];
        subtitleText = 'All customer digital interactions across recorded history';
      } else {
        const [ey, em, ed] = dateKeys[0].split('-').map(Number);
        const earliest = new Date(ey, em - 1, ed);
        const diffDays = Math.max(1, Math.round((today - earliest) / (1000 * 60 * 60 * 24)) + 1);

        if (diffDays <= 60) {
          // Full daily sequence: preserves all days and events for histories up to 60 days
          for (let i = diffDays - 1; i >= 0; i--) {
            const d = new Date();
            d.setDate(today.getDate() - i);
            const dateKey = formatDate(d);
            bars.push({
              date: dateKey,
              label: formatShortDate(dateKey),
              count: heatmap[dateKey] || 0,
            });
          }
          subtitleText = `All customer digital interactions across all ${diffDays} days of recorded history`;
        } else {
          // Adaptive monthly resolution for multi-month histories: guarantees zero events discarded
          isMonthly = true;
          const monthKeys = Object.keys(monthlyTrends).sort();
          if (monthKeys.length > 0) {
            monthKeys.forEach((mKey) => {
              bars.push({
                date: mKey,
                label: formatMonthLabel(mKey),
                count: monthlyTrends[mKey] || 0,
              });
            });
          } else {
            const monthMap = {};
            dateKeys.forEach((dKey) => {
              const mKey = dKey.slice(0, 7);
              monthMap[mKey] = (monthMap[mKey] || 0) + (heatmap[dKey] || 0);
            });
            Object.keys(monthMap).sort().forEach((mKey) => {
              bars.push({
                date: mKey,
                label: formatMonthLabel(mKey),
                count: monthMap[mKey] || 0,
              });
            });
          }
          subtitleText = 'All customer digital interactions grouped by month across entire lifetime history';
        }
      }
    }

    const maxCount = Math.max(...bars.map((b) => b.count), 1);
    // Invariant: total includes 100% of all events in the selected lifetime range
    const totalActivity = Object.values(heatmap).reduce(
      (acc, c) => acc + (typeof c === 'number' ? c : 0),
      0
    );

    return {
      bars,
      maxCount,
      totalActivity,
      isMonthly,
      subtitleText,
    };
  }, [analytics?.calendar_heatmap, analytics?.monthly_trends, selectedPeriod]);

  // Recent activity list
  const recentActivities = useMemo(() => {
    const list = analytics?.recent_activity || [];
    return list.slice(0, 5);
  }, [analytics?.recent_activity]);

  return (
    <div className="vraja-portal-view-container" data-testid="dashboard-overview-container">
      {/* 1. Welcome Section & Reporting Period Selector */}
      <div className="vraja-dashboard-header-row">
        <div className="vraja-view-header" style={{ marginBottom: 0 }}>
          <h1 className="vraja-view-title" data-testid="dashboard-welcome-heading">
            Welcome back, {businessName}
          </h1>
          <p className="vraja-view-subtitle">
            Here's how your customer review experience is performing
            {branchName && <span className="branch-tag" style={{ marginLeft: 8 }}>Branch: {branchName}</span>}
          </p>
        </div>

        <div className="vraja-dashboard-header-actions">
          <div className="vraja-period-selector" role="group" aria-label="Reporting period">
            <button
              type="button"
              className={`vraja-period-btn ${selectedPeriod === '7d' ? 'active' : ''}`}
              onClick={() => setSelectedPeriod('7d')}
              data-testid="period-7d-btn"
            >
              Last 7 Days
            </button>
            <button
              type="button"
              className={`vraja-period-btn ${selectedPeriod === '30d' ? 'active' : ''}`}
              onClick={() => setSelectedPeriod('30d')}
              data-testid="period-30d-btn"
            >
              Last 30 Days
            </button>
            <button
              type="button"
              className={`vraja-period-btn ${selectedPeriod === 'all' ? 'active' : ''}`}
              onClick={() => setSelectedPeriod('all')}
              data-testid="period-all-btn"
            >
              All Time
            </button>
          </div>

          <button
            type="button"
            className={`vraja-refresh-btn ${isRefreshing ? 'spinning' : ''}`}
            onClick={() => fetchDashboardData(true)}
            title="Refresh dashboard metrics"
            aria-label="Refresh dashboard metrics"
            disabled={isLoading || isRefreshing}
          >
            <RefreshIcon size={16} />
          </button>
        </div>
      </div>

      {/* Error State Banner */}
      {errorMsg && (
        <div className="vraja-notification error" role="alert" style={{ marginTop: 16 }}>
          <span>{errorMsg}</span>
          <button
            type="button"
            className="vraja-btn-secondary"
            style={{ marginLeft: 12, padding: '4px 10px', fontSize: 12 }}
            onClick={() => fetchDashboardData(false)}
          >
            Retry
          </button>
        </div>
      )}

      {/* 2. Four Main KPI Cards & Details (hidden when API fails to prevent showing false zeros) */}
      {!errorMsg && (
        <>
      <div className="vraja-kpi-grid" data-testid="dashboard-kpi-grid" style={{ marginTop: 24 }}>
        {/* KPI 1: QR Sessions */}
        <div className="vraja-kpi-card" data-testid="kpi-qr-sessions">
          <div className="vraja-kpi-header">
            <span className="vraja-kpi-title">QR Sessions</span>
            <div className="vraja-kpi-icon-wrap" aria-hidden="true">
              <QrCodeIcon size={20} />
            </div>
          </div>
          <div className="vraja-kpi-value">
            {isLoading ? '...' : qrScans.toLocaleString()}
          </div>
          <p className="vraja-kpi-desc">
            Customers who opened your review experience.
          </p>
        </div>

        {/* KPI 2: Review Drafts Created */}
        <div className="vraja-kpi-card" data-testid="kpi-review-drafts">
          <div className="vraja-kpi-header">
            <span className="vraja-kpi-title">Review Drafts Created</span>
            <div className="vraja-kpi-icon-wrap" aria-hidden="true">
              <DraftIcon size={20} />
            </div>
          </div>
          <div className="vraja-kpi-value">
            {isLoading ? '...' : totalGenerations.toLocaleString()}
          </div>
          <p className="vraja-kpi-desc">
            Customers who created a review draft.
          </p>
        </div>

        {/* KPI 3: Google Review Link Clicks */}
        <div className="vraja-kpi-card" data-testid="kpi-google-clicks">
          <div className="vraja-kpi-header">
            <span className="vraja-kpi-title">Google Review Link Clicks</span>
            <div className="vraja-kpi-icon-wrap" aria-hidden="true">
              <MapPinIcon size={20} />
            </div>
          </div>
          <div className="vraja-kpi-value">
            {isLoading ? '...' : googleClicks.toLocaleString()}
          </div>
          <p className="vraja-kpi-desc">
            Customers redirected to Google Reviews.
          </p>
        </div>

        {/* KPI 4: Draft-to-Link Conversion */}
        <div className="vraja-kpi-card" data-testid="kpi-conversion-rate" title={conversionRateData.tooltip}>
          <div className="vraja-kpi-header">
            <span className="vraja-kpi-title">{conversionRateData.title}</span>
            <div className="vraja-kpi-icon-wrap" aria-hidden="true">
              <TrendingUpIcon size={20} />
            </div>
          </div>
          <div className="vraja-kpi-value">
            {isLoading ? '...' : `${conversionRateData.rateStr}%`}
          </div>
          <p className="vraja-kpi-desc">
            {conversionRateData.description}
          </p>
          <span className="vraja-kpi-subtext" style={{ fontSize: '11.5px', color: '#52665B', fontWeight: 500 }}>
            {conversionRateData.subtext}
          </span>
        </div>
      </div>

      {/* Mandatory Data Integrity Disclaimer */}
      <div className="vraja-integrity-banner" style={{ marginTop: 18 }} data-testid="data-integrity-notice">
        <div className="vraja-integrity-icon-wrap" aria-hidden="true">
          <ShieldIcon size={18} />
        </div>
        <div className="vraja-integrity-content">
          <strong>Data Integrity Notice:</strong> Review-system usage reflects digital review assistant interactions and must never be represented as actual dining footfall. Google Review link clicks represent customer journeys directed to Google Maps; they do not represent confirmed published reviews.
        </div>
      </div>

      {/* Historical Provenance Disclosure for Unverified Legacy Records */}
      {analytics?.provenance_summary?.has_unverified_historical_data && (
        <div
          role="note"
          data-testid="historical-provenance-warning"
          style={{
            marginTop: 12,
            padding: '12px 16px',
            backgroundColor: '#FEF7E6',
            border: '1px solid #F9DF9C',
            borderRadius: '10px',
            color: '#945B09',
            fontSize: '13px',
            lineHeight: 1.5,
          }}
        >
          <strong>Historical Provenance Notice:</strong>{' '}
          {analytics.provenance_summary.historical_warning ||
            'Historical records created before server-side event provenance tracking have unknown origin and are not confirmed customer activity.'}{' '}
          ({analytics.provenance_summary.historical_unknown_events} unverified legacy event
          {analytics.provenance_summary.historical_unknown_events === 1 ? '' : 's'} in range.)
        </div>
      )}

      {/* 3. Review Activity Trend & Recent Customer Activity Feed */}
      <div className="vraja-dashboard-split" style={{ marginTop: 24 }}>
        {/* Activity Trend Bar Chart */}
        <div className="vraja-dashboard-card" data-testid="dashboard-trend-card">
          <div className="vraja-dashboard-card-header">
            <div>
              <h2 className="vraja-dashboard-card-title">Daily Review Activity</h2>
              <p className="vraja-dashboard-card-subtitle">
                {trendBars.subtitleText}
              </p>
            </div>
            <span className="vraja-badge-total">
              {trendBars.totalActivity} total interactions
            </span>
          </div>

          <div className="vraja-trend-chart-wrap">
            <div className="vraja-trend-bars" role="img" aria-label="Daily review activity bar chart">
              {trendBars.bars.map((bar, idx) => {
                const heightPct = bar.count === 0 ? 4 : Math.max(12, Math.round((bar.count / trendBars.maxCount) * 100));
                const showCount = trendBars.bars.length <= 14 && bar.count > 0;
                
                let showLabel = false;
                if (trendBars.bars.length <= 7) {
                  showLabel = true;
                } else if (trendBars.bars.length <= 15) {
                  showLabel = idx % 2 === 0;
                } else if (trendBars.bars.length <= 31) {
                  showLabel = idx === 0 || idx === Math.floor(trendBars.bars.length / 2) || idx === trendBars.bars.length - 1 || idx % 6 === 0;
                } else {
                  showLabel = idx === 0 || idx === Math.floor(trendBars.bars.length / 2) || idx === trendBars.bars.length - 1 || idx % 7 === 0;
                }

                return (
                  <div key={bar.date} className="vraja-trend-bar-col" style={{ minWidth: 0 }}>
                    {showCount && (
                      <span className="vraja-trend-bar-count">{bar.count}</span>
                    )}
                    <div
                      className="vraja-trend-bar-fill"
                      style={{ height: `${heightPct}%` }}
                      title={`${bar.label} (${bar.date}): ${bar.count} interaction${bar.count === 1 ? '' : 's'}`}
                    />
                    {showLabel ? (
                      <span className="vraja-trend-bar-label">
                        {bar.label}
                      </span>
                    ) : (
                      <span className="vraja-trend-bar-spacer" aria-hidden="true" style={{ height: 16 }} />
                    )}
                  </div>
                );
              })}
            </div>

            {trendBars.totalActivity === 0 && !isLoading && (
              <div className="vraja-empty-placeholder">
                <InfoIcon size={18} />
                <span>No customer interactions recorded in this reporting period.</span>
              </div>
            )}
          </div>
        </div>

        {/* Recent Customer Activity Feed */}
        <div className="vraja-dashboard-card" data-testid="dashboard-activity-feed-card">
          <div className="vraja-dashboard-card-header">
            <div>
              <h2 className="vraja-dashboard-card-title">Recent Activity</h2>
              <p className="vraja-dashboard-card-subtitle">
                Live timeline in local restaurant timezone ({analytics?.timezone || 'Asia/Kolkata'})
              </p>
            </div>
          </div>

          <div className="vraja-activity-feed" role="list">
            {recentActivities.length > 0 ? (
              recentActivities.map((act, idx) => {
                // Parse timestamp and description if formatted as "HH:MM • Description"
                const parts = act.split(' • ');
                const timeStr = parts.length > 1 ? parts[0] : '';
                const descStr = parts.length > 1 ? parts.slice(1).join(' • ') : act;

                return (
                  <div key={idx} className="vraja-activity-item" role="listitem">
                    <div className="vraja-activity-icon-badge" aria-hidden="true">
                      {getActivityIcon(descStr)}
                    </div>
                    <div className="vraja-activity-text-wrap">
                      <span className="vraja-activity-desc-text">{descStr}</span>
                      {timeStr && <span className="vraja-activity-time">{timeStr}</span>}
                    </div>
                  </div>
                );
              })
            ) : (
              <div className="vraja-empty-placeholder">
                <InfoIcon size={18} />
                <span>No customer review activity recorded yet.</span>
              </div>
            )}
          </div>

          <div className="vraja-activity-card-footer">
            <button
              type="button"
              className="vraja-feed-link-btn"
              onClick={() => onNavigateTab?.('reviews-analytics')}
              data-testid="link-full-analytics"
            >
              View full activity history in Analytics <ArrowRightIcon size={13} />
            </button>
          </div>
        </div>
      </div>

      {/* 4. Four Quick Action Shortcuts */}
      <div style={{ marginTop: 28 }}>
        <h2 className="vraja-section-title" style={{ fontSize: 16, fontWeight: 700, color: '#26352D', marginBottom: 14 }}>
          Quick Navigation
        </h2>

        <div className="vraja-quick-actions-grid" data-testid="dashboard-quick-actions">
          {/* Action 1: View Analytics */}
          <button
            type="button"
            className="vraja-action-card"
            onClick={() => onNavigateTab?.('reviews-analytics')}
            data-testid="action-review-analytics"
          >
            <div className="vraja-action-card-header">
              <div className="vraja-action-icon-wrap" aria-hidden="true">
                <AnalyticsIcon size={18} />
              </div>
              <span className="vraja-action-title">Deep Analytics</span>
            </div>
            <p className="vraja-action-desc">
              Explore hourly peak usage, weekly patterns, and rating distributions.
            </p>
            <span className="vraja-action-link">
              View Full Analytics <ArrowRightIcon size={14} />
            </span>
          </button>

          {/* Action 2: Feedback Inbox */}
          <button
            type="button"
            className="vraja-action-card"
            onClick={() => onNavigateTab?.('reviews-inbox')}
            data-testid="action-review-inbox"
          >
            <div className="vraja-action-card-header">
              <div className="vraja-action-icon-wrap" aria-hidden="true">
                <InboxIcon size={18} />
              </div>
              <span className="vraja-action-title">Feedback Inbox</span>
            </div>
            <p className="vraja-action-desc">
              Manage private customer feedback notes, complaints, and resolution status.
            </p>
            <span className="vraja-action-link">
              Open Inbox <ArrowRightIcon size={14} />
            </span>
          </button>

          {/* Action 3: Edit Business Profile */}
          <button
            type="button"
            className="vraja-action-card"
            onClick={() => onNavigateTab?.('profile')}
            data-testid="action-business-profile"
          >
            <div className="vraja-action-card-header">
              <div className="vraja-action-icon-wrap" aria-hidden="true">
                <ProfileIcon size={18} />
              </div>
              <span className="vraja-action-title">Business Profile</span>
            </div>
            <p className="vraja-action-desc">
              Manage business identity, contact details, address, and operating hours.
            </p>
            <span className="vraja-action-link">
              Edit Profile <ArrowRightIcon size={14} />
            </span>
          </button>

          {/* Action 4: Settings & Security */}
          <button
            type="button"
            className="vraja-action-card"
            onClick={() => onNavigateTab?.('settings')}
            data-testid="action-settings-security"
          >
            <div className="vraja-action-card-header">
              <div className="vraja-action-icon-wrap" aria-hidden="true">
                <SecurityIcon size={18} />
              </div>
              <span className="vraja-action-title">Settings & Security</span>
            </div>
            <p className="vraja-action-desc">
              Manage account credentials, tenant details, and security preferences.
            </p>
            <span className="vraja-action-link">
              Manage Settings <ArrowRightIcon size={14} />
            </span>
          </button>
        </div>
      </div>
        </>
      )}
    </div>
  );
}

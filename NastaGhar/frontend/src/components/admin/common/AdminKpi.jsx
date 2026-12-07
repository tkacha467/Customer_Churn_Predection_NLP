/**
 * Reusable KPI Metric Card Component
 */

export function AdminKpi({
  label,
  value,
  trend,
  trendDirection = 'positive', // positive, negative, neutral
  subtext,
  icon,
  goldIcon = false,
  className = '',
}) {
  return (
    <div className={`vajra-kpi-card ${className}`.trim()}>
      <div className="vajra-kpi-top">
        <span className="vajra-kpi-label">{label}</span>
        {icon && (
          <div className={`vajra-kpi-icon-wrap ${goldIcon ? 'gold' : ''}`}>
            {icon}
          </div>
        )}
      </div>

      <div className="vajra-kpi-value-row">
        <div className="vajra-kpi-value">{value}</div>
        {trend && (
          <span className={`vajra-kpi-trend ${trendDirection}`}>
            {trendDirection === 'positive' && '▲ '}
            {trendDirection === 'negative' && '▼ '}
            {trend}
          </span>
        )}
      </div>

      {subtext && <div className="vajra-kpi-subtext">{subtext}</div>}
    </div>
  );
}

export default AdminKpi;

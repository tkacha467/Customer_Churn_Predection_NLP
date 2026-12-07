/**
 * Reusable Content Card Component
 */

export function AdminCard({
  title,
  subtitle,
  actions,
  children,
  footer,
  className = '',
  bodyStyle = {},
}) {
  const hasHeader = Boolean(title || subtitle || actions);

  return (
    <div className={`vajra-card ${className}`.trim()}>
      {hasHeader && (
        <div className="vajra-card-header">
          <div className="vajra-card-title-group">
            {title && <h3 className="vajra-card-title">{title}</h3>}
            {subtitle && <p className="vajra-card-subtitle">{subtitle}</p>}
          </div>
          {actions && <div className="vajra-card-actions">{actions}</div>}
        </div>
      )}
      <div className="vajra-card-body" style={bodyStyle}>
        {children}
      </div>
      {footer && <div className="vajra-card-footer">{footer}</div>}
    </div>
  );
}

export default AdminCard;

import React, { Component } from 'react';
import DynamicStudioTemplate from './DynamicStudioTemplate';
import FallbackTemplate from './FallbackTemplate';
import './templates.css';

class TemplateErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, error: null, lastTemplateData: props.templateData };
  }

  static getDerivedStateFromProps(nextProps, prevState) {
    if (nextProps.templateData !== prevState.lastTemplateData) {
      return { hasError: false, error: null, lastTemplateData: nextProps.templateData };
    }
    return null;
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error };
  }

  componentDidCatch(error, errorInfo) {
    console.error('Template rendering error caught by boundary:', error, errorInfo);
  }

  render() {
    if (this.state.hasError) {
      return (
        <FallbackTemplate
          templateData={this.props.templateData}
          journeyState={this.props.journeyState}
        />
      );
    }
    return this.props.children;
  }
}

const LANG_OPTIONS = [
  { key: 'english', label: 'English', shortLabel: 'EN' },
  { key: 'hindi', label: 'Hindi', shortLabel: 'HI' },
  { key: 'gujarati', label: 'Gujarati', shortLabel: 'GU' },
];

/**
 * TemplateRenderer
 * Mounts DynamicStudioTemplate cleanly with the review journey state, callbacks,
 * and floating language switcher, guarded by an error boundary.
 */
export default function TemplateRenderer({ templateData, journeyState, previewViewport }) {
  const activeLanguage = (journeyState?.language || 'english').toLowerCase();
  const onChangeLanguage = journeyState?.onChangeLanguage;

  return (
    <TemplateErrorBoundary templateData={templateData} journeyState={journeyState}>
      <div
        className="vt-renderer-wrapper"
        data-template-slug={templateData?.template?.slug || 'default'}
        style={{ position: 'relative' }}
      >
        {typeof onChangeLanguage === 'function' && (
          <div className="vt-language-bar vt-language-bar--floating">
            <div
              className="vt-language-pill-group"
              data-testid="product-a-language-switcher"
              role="group"
              aria-label="Review language"
            >
              <span className="vt-lang-globe" aria-hidden="true">🌐</span>
              {LANG_OPTIONS.map((opt) => {
                const active = activeLanguage === opt.key;
                return (
                  <button
                    key={opt.key}
                    type="button"
                    data-testid={`lang-pill-${opt.key}`}
                    aria-pressed={active}
                    onClick={() => onChangeLanguage(opt.key)}
                    className={`vt-lang-pill ${active ? 'active' : ''}`}
                  >
                    {opt.label}
                  </button>
                );
              })}
            </div>
          </div>
        )}
        <DynamicStudioTemplate
          templateData={templateData}
          journeyState={journeyState}
          previewViewport={previewViewport}
        />
      </div>
    </TemplateErrorBoundary>
  );
}

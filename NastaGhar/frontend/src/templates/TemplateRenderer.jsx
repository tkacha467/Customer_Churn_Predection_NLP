import React, { Component } from 'react';
import { resolveTemplateComponent } from './registry';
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

/**
 * TemplateRenderer
 * Normalizes template configuration and mounts the exact visual skin
 * passing the complete 7-stage review journey state and callbacks.
 */
export default function TemplateRenderer({ templateData, journeyState, previewViewport }) {
  const branding = templateData?.branding;
  const hasStudioBranding = Boolean(
    branding &&
    (
      branding.logo_url ||
      branding.logoUrl ||
      branding.cover_image_url ||
      branding.coverImageUrl ||
      branding.tagline ||
      branding.badge_text
    )
  );
  const isStudio = Boolean(
    templateData?.template?.is_studio_template ||
    templateData?.layout?.layout_variant ||
    hasStudioBranding
  );
  const ResolvedComponent = isStudio ? DynamicStudioTemplate : resolveTemplateComponent(templateData);

  return (
    <TemplateErrorBoundary templateData={templateData} journeyState={journeyState}>
      <div className="vt-renderer-wrapper" data-template-slug={templateData?.template?.slug || 'default'}>
        <ResolvedComponent
          templateData={templateData}
          journeyState={journeyState}
          previewViewport={previewViewport}
        />
      </div>
    </TemplateErrorBoundary>
  );
}

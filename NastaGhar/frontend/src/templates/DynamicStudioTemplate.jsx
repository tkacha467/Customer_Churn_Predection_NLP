import React, { useEffect, useRef, useState } from 'react';
import {
  IndustryCoverBackdrop,
  IndustryEmblemSvg,
} from './IndustryVisuals';
import {
  getContrastTextColor,
  isDarkColor,
  resolveBorderRadius,
  resolveFontFamily,
} from './studioCatalog';

function sanitizeHex(val) {
  const s = String(val || '').trim();
  return /^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/.test(s) ? s : '';
}

function hexToRgba(hex, alpha = 1) {
  const clean = sanitizeHex(hex).replace('#', '');
  if (!clean) return '';
  const full = clean.length === 3 ? clean.split('').map((c) => c + c).join('') : clean;
  const r = parseInt(full.slice(0, 2), 16);
  const g = parseInt(full.slice(2, 4), 16);
  const b = parseInt(full.slice(4, 6), 16);
  if (Number.isNaN(r) || Number.isNaN(g) || Number.isNaN(b)) return '';
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function buildTranslucentGlassGradient(hexOrCss, topAlpha = 0.56, bottomAlpha = 0.70, isDark = false) {
  const cleanHex = sanitizeHex(hexOrCss);
  if (cleanHex) {
    return `linear-gradient(180deg, ${hexToRgba(cleanHex, topAlpha)} 0%, ${hexToRgba(cleanHex, bottomAlpha)} 100%)`;
  }
  return isDark
    ? `linear-gradient(180deg, rgba(16, 20, 30, ${topAlpha}) 0%, rgba(16, 20, 30, ${bottomAlpha}) 100%)`
    : `linear-gradient(180deg, rgba(255, 250, 242, ${topAlpha}) 0%, rgba(255, 248, 238, ${bottomAlpha}) 100%)`;
}

/**
 * DynamicStudioTemplate — 70% Full-Bleed Hero Image + 30% Light Frosted-Glass Panel
 *
 * Initial Screen Composition:
 *   - Top ~70%: Edge-to-edge cover photograph (with object-fit: cover & focal object-position,
 *     or clean theme-specific architectural/culinary fallback if no cover exists).
 *   - Bottom ~30%: Light frosted-glass panel overlapping the hero bottom edge with backdrop blur,
 *     housing the business logo, business name, optional tagline, rating question, 5 stars,
 *     rating feedback text, Continue CTA, and subtle "Powered by Vajra Tech" attribution.
 *
 * Theme Variants (all share the 70/30 light-glass composition):
 *   1. Option 1 — Premium Dining (classic): Warm ivory light glass, editorial serif title,
 *      rich gold stars & amber-gold CTA.
 *   2. Option 2 — Traditional (minimal): Warm cream light glass, traditional heritage serif,
 *      terracotta stars & warm terracotta-brown CTA.
 *   3. Option 3 — Modern & Bold (modern): Crisp pearl-white light glass, bold contemporary
 *      sans typography, high-contrast amber stars & sleek obsidian CTA.
 *
 * Subsequent Steps (Highlights, Notes, 3 AI Review Suggestions, Edit, Handoff, Private Feedback):
 *   Revealed cleanly beneath the glass header in matching light glassmorphism panels.
 */
export default function DynamicStudioTemplate({ templateData, journeyState = {}, previewViewport }) {
  const {
    rating = 5,
    setRating = () => {},
    hoverRating = 0,
    setHoverRating = () => {},
    ratingLabel,
    reviewStarted,
    onContinueReview,
    isAdminPreview = false,
    availableTopics = [],
    selectedTopics = [],
    toggleTopic = () => {},
    nothingSpecific = false,
    setNothingSpecific = () => {},
    personalNote = '',
    setPersonalNote = () => {},
    ideas = [],
    loadingIdeas = false,
    selectedIdeaId = null,
    onSelectIdea = () => {},
    onUpdateIdeaText = null,
    onLoadDraftFromIdea,
    draftReview = '',
    setDraftReview = () => {},
    onMakeNatural,
    isRegenerating = false,
    onDirectGoogleHandoff = () => {},
    onOpenPrivateFeedback = () => {},
    showFeedbackChoice = false,
    onDismissFeedbackChoice = () => {},
    privateSent = false,
    businessDescription = '',
    catalogItems = [],
    localizeTopic = (lbl) => lbl,
    formatStyleLabel = (f) => f,
    notePlaceholder,
    t = {},
  } = journeyState || {};

  const [logoLoadError, setLogoLoadError] = useState(false);
  const [coverLoadError, setCoverLoadError] = useState(false);
  const [showEditorMode, setShowEditorMode] = useState(false);
  const [editingIdeaId, setEditingIdeaId] = useState(null);
  const [localStarted, setLocalStarted] = useState(Boolean(reviewStarted));
  const [activeProgressStep, setActiveProgressStep] = useState(
    (isAdminPreview || reviewStarted) ? 2 : 1
  );

  const aspectsSectionRef = useRef(null);
  const suggestionsSectionRef = useRef(null);
  const editorTextareaRef = useRef(null);
  const pendingScrollRef = useRef(null);

  const isJourneyExpanded = Boolean(
    isAdminPreview || (reviewStarted !== undefined ? reviewStarted : localStarted)
  );

  useEffect(() => {
    if (reviewStarted !== undefined) {
      setLocalStarted(Boolean(reviewStarted));
      if (reviewStarted && activeProgressStep < 2) {
        setActiveProgressStep(2);
      }
    }
  }, [reviewStarted, activeProgressStep]);

  const scrollToElement = (ref) => {
    if (!ref?.current || typeof ref.current.scrollIntoView !== 'function') return;
    const prefersReduced =
      typeof window !== 'undefined' &&
      window.matchMedia &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    ref.current.scrollIntoView({
      behavior: prefersReduced ? 'auto' : 'smooth',
      block: 'start',
    });
  };

  useEffect(() => {
    if (!isJourneyExpanded || pendingScrollRef.current !== 'aspects') return undefined;
    pendingScrollRef.current = null;
    const rafId = window.requestAnimationFrame(() => {
      const timerId = window.setTimeout(() => {
        scrollToElement(aspectsSectionRef);
      }, 65);
      return () => window.clearTimeout(timerId);
    });
    return () => window.cancelAnimationFrame(rafId);
  }, [isJourneyExpanded]);

  const handleContinueStep = () => {
    pendingScrollRef.current = 'aspects';
    setActiveProgressStep(2);
    if (typeof onContinueReview === 'function') {
      onContinueReview();
    } else {
      setLocalStarted(true);
    }
    if (isJourneyExpanded) {
      pendingScrollRef.current = null;
      scrollToElement(aspectsSectionRef);
    }
  };

  const handleScrollToSuggestions = () => {
    setActiveProgressStep(3);
    scrollToElement(suggestionsSectionRef);
  };

  const theme = templateData?.theme || {};
  const layout = templateData?.layout || {};
  const branding = templateData?.branding || {};
  const industry = templateData?.industry || {};

  const bizName = templateData?.businessName || 'Nasta Ghar';
  const categorySlug =
    industry.studioCategorySlug || templateData?.template?.category_slug || industry.slug || 'restaurant';
  const designDirection = (templateData?.template?.design_direction || 'classic').toLowerCase();
  const tagline = (branding.tagline || businessDescription || templateData?.description || '').trim();
  const rawLogoUrl = branding.logo_url || branding.logoUrl || theme.logo_url || '';
  const rawCoverUrl = branding.cover_image_url || branding.coverImageUrl || theme.cover_image_url || '';
  const logoUrl = (!logoLoadError && rawLogoUrl) || '';
  const coverUrl = (!coverLoadError && rawCoverUrl) || '';
  const showLogo = branding.show_logo !== false;
  const showCover = branding.show_cover_image !== false;
  const coverPosition = branding.cover_position || branding.coverPosition || '50% 50%';
  const coverZoom = Math.min(2.2, Math.max(1.0, Number(branding.cover_zoom ?? branding.coverZoom ?? 1.0) || 1.0));

  useEffect(() => { setLogoLoadError(false); }, [rawLogoUrl]);
  useEffect(() => { setCoverLoadError(false); }, [rawCoverUrl]);

  const isForcedMobile = previewViewport === 'mobile';
  const isTraditionalTheme = designDirection === 'minimal';
  const isModernTheme = designDirection === 'modern';
  const isPremiumTheme = !isTraditionalTheme && !isModernTheme;

  const headingFont = resolveFontFamily(
    theme.heading_font_key ||
      theme.headingFontKey ||
      (isModernTheme ? 'space_grotesk' : 'playfair_display')
  );
  const bodyFont = resolveFontFamily(theme.body_font_key || theme.bodyFontKey || 'lato');

  const layoutVariant = (layout.layout_variant || 'editorial_split').toLowerCase();
  const headerStyle = (layout.header_style || 'centered_crest').toLowerCase();
  const ratingStyle = (layout.rating_style || 'classic_stars').toLowerCase();
  const topicStyle = (layout.topic_style || 'outlined_chips').toLowerCase();
  const buttonStyle = (layout.button_style || 'solid').toLowerCase();
  const buttonShape = (layout.button_shape || (isModernTheme ? 'rounded' : 'pill')).toLowerCase();

  // Light Frosted-Glass Design Tokens calibrated per restaurant theme
  const basePalette = isTraditionalTheme
    ? {
        stageBg: 'linear-gradient(180deg, #FBF4E8 0%, #F5E8D5 100%)',
        outerBackdrop: 'radial-gradient(circle at 50% 15%, rgba(194, 109, 45, 0.14) 0%, transparent 58%), #EFE4D2',
        heroOverlay:
          'linear-gradient(180deg, rgba(28,12,5,0.10) 0%, rgba(28,12,5,0.02) 40%, rgba(42,18,8,0.34) 72%, rgba(26,11,5,0.58) 100%)',
        glassBg: 'rgba(255, 249, 238, 0.64)',
        glassBackground: buildTranslucentGlassGradient('#FFF9EE', 0.56, 0.70, false),
        glassBorder: 'rgba(255, 255, 255, 0.58)',
        stepGlassBg: 'rgba(255, 250, 242, 0.90)',
        stepBorder: 'rgba(154, 52, 18, 0.18)',
        subtleFill: 'rgba(154, 52, 18, 0.055)',
        headingInk: '#24120A',
        textInk: '#331A0E',
        mutedInk: '#614231',
        accentInk: '#92400E',
        starLit: '#EA580C',
        starOff: 'rgba(154, 52, 18, 0.24)',
        ctaBg: '#9A3412',
        ctaSolid: '#9A3412',
        ctaText: '#FFFFFF',
        ctaRadius: resolveBorderRadius(buttonShape || 'pill'),
        ctaShadow: '0 8px 20px -4px rgba(154, 52, 18, 0.44)',
        panelRadius: '24px',
        emblemDark: false,
      }
    : isModernTheme
      ? {
          stageBg: 'linear-gradient(180deg, #F4F5F7 0%, #E7EAF0 100%)',
          outerBackdrop: 'radial-gradient(circle at 50% 15%, rgba(15, 23, 42, 0.10) 0%, transparent 58%), #E2E5EC',
          heroOverlay:
            'linear-gradient(180deg, rgba(9,9,11,0.14) 0%, rgba(9,9,11,0.02) 42%, rgba(15,23,42,0.36) 72%, rgba(9,9,11,0.62) 100%)',
          glassBg: 'rgba(252, 252, 254, 0.64)',
          glassBackground: buildTranslucentGlassGradient('#FCFCFE', 0.56, 0.70, false),
          glassBorder: 'rgba(255, 255, 255, 0.62)',
          stepGlassBg: 'rgba(255, 255, 255, 0.90)',
          stepBorder: 'rgba(15, 23, 42, 0.13)',
          subtleFill: 'rgba(15, 23, 42, 0.05)',
          headingInk: '#09090B',
          textInk: '#18181B',
          mutedInk: '#475569',
          accentInk: '#92400E',
          starLit: '#EAB308',
          starOff: 'rgba(15, 23, 42, 0.20)',
          ctaBg: '#09090B',
          ctaSolid: '#09090B',
          ctaText: '#FFFFFF',
          ctaRadius: resolveBorderRadius(buttonShape || 'rounded'),
          ctaShadow: '0 8px 22px -4px rgba(9, 9, 11, 0.36)',
          panelRadius: '20px',
          emblemDark: true,
        }
      : {
          stageBg: 'linear-gradient(180deg, #FBF5EC 0%, #F1E5D3 100%)',
          outerBackdrop: 'radial-gradient(circle at 50% 15%, rgba(217, 119, 6, 0.14) 0%, transparent 58%), #EADFCE',
          heroOverlay:
            'linear-gradient(180deg, rgba(16,10,6,0.14) 0%, rgba(16,10,6,0.02) 42%, rgba(18,11,6,0.34) 72%, rgba(14,8,5,0.60) 100%)',
          glassBg: 'rgba(255, 250, 242, 0.64)',
          glassBackground: buildTranslucentGlassGradient('#FFFAF2', 0.56, 0.70, false),
          glassBorder: 'rgba(255, 255, 255, 0.56)',
          stepGlassBg: 'rgba(255, 251, 245, 0.90)',
          stepBorder: 'rgba(217, 119, 6, 0.22)',
          subtleFill: 'rgba(180, 83, 9, 0.06)',
          headingInk: '#1E120B',
          textInk: '#2B1B12',
          mutedInk: '#5B3F2E',
          accentInk: '#92400E',
          starLit: '#F59E0B',
          starOff: 'rgba(146, 64, 14, 0.24)',
          ctaBg: 'linear-gradient(180deg, #F59E0B 0%, #D97706 100%)',
          ctaSolid: '#D97706',
          ctaText: '#FFFFFF',
          ctaRadius: resolveBorderRadius(buttonShape || 'pill'),
          ctaShadow: '0 10px 24px -4px rgba(217, 119, 6, 0.45), inset 0 1px 0 rgba(255,255,255,0.28)',
          panelRadius: '24px',
          emblemDark: true,
        };

  // Apply authoritative Master Admin / theme tokens independently
  const explicitPrimary = sanitizeHex(
    theme.primary_color || theme.primaryColor || theme.primary_accent || theme.primaryAccent
  );
  const explicitSecondary = sanitizeHex(
    theme.secondary_color || theme.secondaryColor || theme.secondary_accent || theme.secondaryAccent
  );
  const explicitButton = sanitizeHex(theme.button_color || theme.buttonColor) || explicitPrimary;
  const explicitBg = sanitizeHex(theme.background_color || theme.backgroundColor);
  const explicitSurface = sanitizeHex(theme.card_surface_color || theme.cardSurfaceColor);
  const explicitText = sanitizeHex(theme.text_color || theme.textColor);
  const explicitBorder = sanitizeHex(theme.border_color || theme.borderColor);

  const isBgDark = explicitBg ? isDarkColor(explicitBg) : false;
  const isTextLight = explicitText ? !isDarkColor(explicitText) : isBgDark;
  const surfaceConflictsWithText = explicitSurface
    ? (isTextLight ? !isDarkColor(explicitSurface) : isDarkColor(explicitSurface))
    : false;
  const usableSurface = surfaceConflictsWithText ? '' : explicitSurface;

  const effectiveGlassBg = usableSurface
    ? (hexToRgba(usableSurface, 0.66) || usableSurface)
    : (explicitBg || isTextLight)
      ? (isTextLight
          ? (explicitBg ? (hexToRgba(explicitBg, 0.64) || 'rgba(20, 24, 34, 0.66)') : 'rgba(20, 24, 34, 0.66)')
          : 'rgba(255, 255, 255, 0.66)')
      : basePalette.glassBg;
  const effectiveGlassBackground = usableSurface
    ? buildTranslucentGlassGradient(usableSurface, 0.56, 0.72, isTextLight)
    : (explicitBg || isTextLight)
      ? buildTranslucentGlassGradient(isTextLight ? (explicitBg || '') : '#FFFFFF', 0.56, 0.72, isTextLight)
      : basePalette.glassBackground;
  const effectiveStepGlassBg = usableSurface
    ? (hexToRgba(usableSurface, 0.92) || usableSurface)
    : (explicitBg || isTextLight)
      ? (isTextLight
          ? (explicitBg ? (hexToRgba(explicitBg, 0.90) || 'rgba(24, 28, 38, 0.92)') : 'rgba(24, 28, 38, 0.92)')
          : 'rgba(255, 255, 255, 0.92)')
      : basePalette.stepGlassBg;
  const effectiveBorder = explicitBorder
    || (explicitPrimary ? `${explicitPrimary}33` : basePalette.stepBorder);

  const resolvedPanelRadius =
    layoutVariant === 'modern_hero'
      ? '16px'
      : layoutVariant === 'minimal_zen'
        ? '22px'
        : basePalette.panelRadius;

  const palette = {
    ...basePalette,
    panelRadius: resolvedPanelRadius,
    ...(explicitBg
      ? {
          stageBg: explicitBg,
          outerBackdrop: explicitPrimary
            ? `radial-gradient(circle at 50% 15%, ${hexToRgba(explicitPrimary, 0.16)} 0%, transparent 58%), ${explicitBg}`
            : explicitBg,
          glassBg: effectiveGlassBg,
          glassBackground: effectiveGlassBackground,
          stepGlassBg: effectiveStepGlassBg,
          glassBorder: explicitBorder || (isBgDark ? 'rgba(255,255,255,0.20)' : 'rgba(255,255,255,0.58)'),
        }
      : explicitSurface
        ? {
            glassBg: effectiveGlassBg,
            glassBackground: effectiveGlassBackground,
            stepGlassBg: effectiveStepGlassBg,
          }
        : {}),
    ...(explicitText
      ? {
          headingInk: explicitText,
          textInk: explicitText,
          mutedInk: hexToRgba(explicitText, 0.72) || explicitText,
        }
      : {}),
    ...(explicitPrimary
      ? {
          accentInk: explicitPrimary,
          stepBorder: effectiveBorder,
          subtleFill: `${explicitPrimary}14`,
        }
      : {}),
    ...(explicitSecondary
      ? {
          starLit: explicitSecondary,
          starOff: hexToRgba(explicitSecondary, 0.28) || basePalette.starOff,
        }
      : explicitPrimary
        ? {
            starLit: explicitPrimary,
          }
        : {}),
    ...(explicitButton
      ? {
          ctaBg: explicitButton,
          ctaSolid: explicitButton,
          ctaText: getContrastTextColor(explicitButton),
          ctaShadow: `0 10px 24px -4px ${explicitButton}55`,
        }
      : {}),
    ctaRadius: resolveBorderRadius(buttonShape || (isModernTheme ? 'rounded' : 'pill')),
  };

  const btnRadius = palette.ctaRadius;

  const placeholder =
    notePlaceholder ||
    templateData?.experienceLabels?.notePlaceholder ||
    t.notePlaceholder ||
    'Share a few highlights from your visit...';

  const getCtaButtonStyles = (compact = false) => {
    const base = {
      width: '100%',
      minHeight: compact ? '44px' : '48px',
      padding: compact ? '10px 18px' : '12px 22px',
      borderRadius: btnRadius,
      fontWeight: 700,
      fontSize: compact ? '0.94rem' : '0.98rem',
      cursor: 'pointer',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      gap: '8px',
      transition: 'transform 0.15s ease, box-shadow 0.15s ease, filter 0.15s ease',
      fontFamily: bodyFont,
      letterSpacing: isModernTheme ? '0.01em' : '0.015em',
    };
    if (buttonStyle === 'outline') {
      return {
        ...base,
        backgroundColor: 'transparent',
        color: palette.ctaSolid,
        border: `2px solid ${palette.ctaSolid}`,
        boxShadow: 'none',
      };
    }
    if (buttonStyle === 'soft') {
      return {
        ...base,
        backgroundColor: `${palette.ctaSolid}1F`,
        color: palette.ctaSolid,
        border: `1px solid ${palette.ctaSolid}55`,
        boxShadow: 'none',
      };
    }
    if (buttonStyle === 'elevated') {
      return {
        ...base,
        background: palette.ctaBg,
        color: palette.ctaText,
        border: explicitButton ? `1px solid ${explicitButton}88` : 'none',
        boxShadow: `0 14px 28px -4px ${palette.ctaSolid}66, inset 0 1px 0 rgba(255,255,255,0.28)`,
      };
    }
    return {
      ...base,
      background: palette.ctaBg,
      color: palette.ctaText,
      border: explicitButton
        ? `1px solid ${explicitButton}66`
        : isPremiumTheme
          ? '1px solid rgba(251, 191, 36, 0.45)'
          : 'none',
      boxShadow: `0 4px 12px -2px ${palette.ctaSolid}3D`,
    };
  };

  const renderCoverMedia = (altLabel) => {
    if (showCover && coverUrl) {
      return (
        <img
          src={coverUrl}
          alt={altLabel}
          loading="eager"
          decoding="async"
          onError={() => setCoverLoadError(true)}
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            objectPosition: coverPosition,
            transform: coverZoom > 1 ? `scale(${coverZoom})` : undefined,
            transformOrigin: coverPosition,
            display: 'block',
            transition: 'transform 0.2s ease, object-position 0.2s ease',
          }}
        />
      );
    }
    return (
      <IndustryCoverBackdrop
        categorySlug={categorySlug}
        primaryColor={palette.ctaSolid}
        secondaryColor={palette.starLit}
        darkMode={palette.emblemDark}
        designDirection={designDirection}
      />
    );
  };

  const renderLogoLockup = () => {
    if (!showLogo) return null;

    if (logoUrl) {
      return (
        <div
          data-testid="studio-logo-container"
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            justifyContent: 'center',
            margin: '0 auto 4px',
            maxWidth: 'min(168px, 70%)',
          }}
        >
          <img
            src={logoUrl}
            alt={`${bizName} logo`}
            loading="eager"
            decoding="async"
            onError={() => setLogoLoadError(true)}
            style={{
              display: 'block',
              width: 'auto',
              height: 'auto',
              maxWidth: '156px',
              maxHeight: '36px',
              objectFit: 'contain',
            }}
          />
        </div>
      );
    }

    return (
      <div
        data-testid="studio-logo-fallback"
        style={{
          width: '34px',
          height: '34px',
          borderRadius: isModernTheme ? '10px' : '9999px',
          backgroundColor: 'rgba(255, 255, 255, 0.72)',
          border: `1px solid ${palette.stepBorder}`,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          margin: '0 auto 4px',
          boxShadow: '0 2px 8px rgba(15, 10, 6, 0.08)',
        }}
      >
        <IndustryEmblemSvg
          categorySlug={categorySlug}
          primaryColor={palette.accentInk}
          secondaryColor={palette.starLit}
          size={19}
        />
      </div>
    );
  };

  const renderStarsAndPrompt = () => {
    const activeVal = hoverRating || rating;
    const labelStr =
      typeof ratingLabel === 'string'
        ? ratingLabel
        : `${ratingLabel?.emoji || ''} ${ratingLabel?.text || ''}`.trim();

    return (
      <div data-testid="step-rating" style={{ textAlign: 'center' }}>
        <p
          style={{
            margin: '7px 0 3px',
            fontFamily: isTraditionalTheme ? headingFont : bodyFont,
            fontSize: '0.88rem',
            fontWeight: 600,
            color: palette.textInk,
          }}
        >
          {t.howWasVisit || 'How was your visit?'}
        </p>

        {ratingStyle === 'segmented_score' ? (
          <div
            role="radiogroup"
            aria-label={t.howWasVisit || 'Rating'}
            style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: '6px', marginBottom: '6px' }}
          >
            {[1, 2, 3, 4, 5].map((val) => {
              const isSel = val <= activeVal;
              const isExact = val === rating;
              return (
                <button
                  key={val}
                  type="button"
                  role="radio"
                  aria-checked={isExact}
                  aria-label={`${val} star${val > 1 ? 's' : ''}`}
                  onMouseEnter={() => setHoverRating(val)}
                  onMouseLeave={() => setHoverRating(0)}
                  onClick={() => setRating(val)}
                  style={{
                    minHeight: '40px',
                    borderRadius: '10px',
                    border: isSel ? `2px solid ${palette.starLit}` : `1px solid ${palette.stepBorder}`,
                    backgroundColor: isSel ? palette.starLit : palette.subtleFill,
                    color: isSel ? getContrastTextColor(palette.starLit) : palette.textInk,
                    fontWeight: 800,
                    fontSize: '0.9rem',
                    cursor: 'pointer',
                  }}
                >
                  {val}★
                </button>
              );
            })}
          </div>
        ) : (
          <div
            role="radiogroup"
            aria-label={t.howWasVisit || 'Rating'}
            style={{
              display: 'flex',
              justifyContent: 'center',
              alignItems: 'center',
              gap: '4px',
              marginBottom: '2px',
            }}
          >
            {[1, 2, 3, 4, 5].map((star) => {
              const lit = star <= activeVal;
              const isExact = star === rating;
              return (
                <button
                  key={star}
                  type="button"
                  role="radio"
                  aria-checked={isExact}
                  aria-label={`${star} star${star > 1 ? 's' : ''}`}
                  className={`vt-star-btn ${lit ? 'lit' : ''} ${isExact ? 'selected-exact' : ''}`}
                  onMouseEnter={() => setHoverRating(star)}
                  onMouseLeave={() => setHoverRating(0)}
                  onClick={() => setRating(star)}
                  style={{
                    minWidth: '42px',
                    minHeight: '40px',
                    padding: '2px',
                    fontSize: '1.9rem',
                    lineHeight: 1,
                    color: lit ? palette.starLit : palette.starOff,
                    filter: lit ? `drop-shadow(0 2px 6px ${palette.starLit}55)` : 'none',
                  }}
                >
                  ★
                </button>
              );
            })}
          </div>
        )}

        {labelStr && (
          <div
            style={{
              fontSize: '0.82rem',
              fontWeight: 700,
              color: palette.accentInk,
              marginBottom: showFeedbackChoice || !isJourneyExpanded ? '9px' : '2px',
            }}
          >
            {labelStr}
          </div>
        )}

        {showFeedbackChoice && !privateSent && (
          <div
            role="region"
            aria-label="Private feedback option"
            data-testid="feedback-choice-card"
            style={{
              margin: '0 0 10px',
              padding: '9px 11px',
              borderRadius: '14px',
              border: `1px solid ${palette.stepBorder}`,
              backgroundColor: 'rgba(255, 255, 255, 0.72)',
              textAlign: 'left',
            }}
          >
            <p style={{ margin: '0 0 7px', fontSize: '0.8rem', color: palette.textInk, lineHeight: 1.38 }}>
              {t.feedbackChoiceQuestion || 'We value your feedback. Would you also like to share a private message with the business?'}
            </p>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '7px' }}>
              <button
                type="button"
                onClick={onOpenPrivateFeedback}
                style={{
                  padding: '6px 11px',
                  borderRadius: '9999px',
                  border: `1px solid ${palette.accentInk}`,
                  backgroundColor: `${palette.accentInk}18`,
                  color: palette.accentInk,
                  fontSize: '0.75rem',
                  fontWeight: 700,
                  cursor: 'pointer',
                }}
              >
                {t.yesSendFeedback || 'Yes, send private feedback'}
              </button>
              <button
                type="button"
                onClick={onDismissFeedbackChoice}
                style={{
                  padding: '6px 11px',
                  borderRadius: '9999px',
                  border: `1px solid ${palette.stepBorder}`,
                  backgroundColor: 'transparent',
                  color: palette.mutedInk,
                  fontSize: '0.75rem',
                  fontWeight: 600,
                  cursor: 'pointer',
                }}
              >
                {t.noContinue || 'No, continue'}
              </button>
            </div>
          </div>
        )}

        {!isJourneyExpanded && (
          <button
            type="button"
            className="vt-cta-btn"
            data-testid="review-continue-btn"
            onClick={handleContinueStep}
            style={getCtaButtonStyles(true)}
          >
            <span>{t.continueBtn || 'Continue →'}</span>
          </button>
        )}
        {!showFeedbackChoice && !privateSent && (
          <div style={{ marginTop: '8px', textAlign: 'center' }}>
            <button
              type="button"
              data-testid="share-private-feedback-link"
              onClick={onOpenPrivateFeedback}
              style={{
                background: 'none',
                border: 'none',
                padding: '2px 6px',
                fontSize: '0.75rem',
                fontWeight: 600,
                color: palette.mutedInk,
                textDecoration: 'underline',
                textUnderlineOffset: '3px',
                cursor: 'pointer',
              }}
            >
              {t.sharePrivateFeedbackLink || 'Share private feedback'}
            </button>
          </div>
        )}
      </div>
    );
  };

  // ── UNIFIED HERO + GLASS PANEL (RESPONDS TO LAYOUT STRUCTURE & HEADER STYLE) ──
  const isCompactHeroLayout = layoutVariant === 'minimal_zen' || headerStyle === 'left_minimal';
  const heroHeightOverride = isJourneyExpanded
    ? (isCompactHeroLayout
        ? { height: isForcedMobile ? '190px' : '210px' }
        : headerStyle === 'hero_banner'
          ? { height: isForcedMobile ? '280px' : '310px' }
          : undefined)
    : undefined;

  const isHorizontalHeader = headerStyle === 'left_minimal' || headerStyle === 'split_showcase';

  const renderInitialHeroAndGlass = () => (
    <div className="vt-initial-hero-layout" data-testid="studio-initial-screen">
      {/* FULL-BLEED BACKGROUND: Spans entire initial frame behind floating translucent card */}
      <div
        className="vt-split70-hero"
        data-testid="studio-hero-banner"
        style={heroHeightOverride}
      >
        {renderCoverMedia(`${bizName} hospitality`)}
        <div
          aria-hidden="true"
          style={{
            position: 'absolute',
            inset: 0,
            background: palette.heroOverlay,
            pointerEvents: 'none',
          }}
        />
      </div>

      {/* COMPACT FLOATING FROSTED-GLASS OVERLAY */}
      <div
        className="vt-glass-panel"
        data-testid="studio-glass-panel"
        style={{
          backgroundColor: palette.glassBg,
          backgroundImage: palette.glassBackground,
          border: `1px solid ${palette.glassBorder}`,
          borderRadius: palette.panelRadius,
        }}
      >
        <header
          data-testid="step-business-intro"
          data-header-style={headerStyle}
          style={
            isHorizontalHeader
              ? {
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: headerStyle === 'split_showcase' ? 'space-between' : 'flex-start',
                  flexDirection: headerStyle === 'split_showcase' ? 'row-reverse' : 'row',
                  gap: '12px',
                  textAlign: 'left',
                }
              : { textAlign: 'center' }
          }
        >
          {renderLogoLockup()}
          <div style={isHorizontalHeader ? { minWidth: 0, flex: 1 } : undefined}>
            <h1
              style={{
                fontFamily: headingFont,
                fontSize: 'clamp(1.22rem, 4.6vw, 1.48rem)',
                fontWeight: isModernTheme ? 800 : 700,
                color: palette.headingInk,
                margin: 0,
                lineHeight: 1.14,
                letterSpacing: isModernTheme ? '-0.025em' : '0.005em',
              }}
            >
              {bizName}
            </h1>
            {tagline && (
              <p
                style={{
                  margin: '2px 0 0',
                  fontSize: '0.75rem',
                  fontWeight: isTraditionalTheme ? 600 : 500,
                  fontStyle: isTraditionalTheme ? 'italic' : 'normal',
                  color: palette.accentInk,
                  letterSpacing: isModernTheme ? '0.02em' : '0.01em',
                  lineHeight: 1.25,
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  whiteSpace: 'nowrap',
                }}
              >
                {tagline}
              </p>
            )}
          </div>
        </header>

        {renderStarsAndPrompt()}
      </div>

      {!isJourneyExpanded && (
        <footer
          data-testid="vajra-tech-footer"
          className="vt-glass-footer-outside"
          style={{
            color: 'rgba(255, 255, 255, 0.90)',
            textShadow: '0 1px 4px rgba(0, 0, 0, 0.55)',
          }}
        >
          <span>Powered by Vajra Tech</span>
        </footer>
      )}
    </div>
  );

  // ── SHARED COMPACT PROGRESS BAR (VISIBLE DURING EXPANDED STEPS) ────────────
  const renderProgressIndicator = () => {
    const steps = [
      { id: 1, label: t.stepRateLabel || 'Rate' },
      { id: 2, label: t.stepHighlightsLabel || 'Highlights' },
      { id: 3, label: t.stepShareLabel || 'Share' },
    ];
    const currentStep = Math.max(2, activeProgressStep);

    return (
      <div
        aria-label="Review progress"
        className="vt-section-pad"
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          gap: '8px',
          marginTop: '12px',
          marginBottom: '12px',
        }}
      >
        {steps.map((s, idx) => {
          const isCurrent = s.id === currentStep;
          const isDone = s.id < currentStep;
          return (
            <React.Fragment key={s.id}>
              <span
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '5px',
                  fontSize: '0.72rem',
                  fontWeight: isCurrent || isDone ? 700 : 500,
                  color: isCurrent ? palette.accentInk : isDone ? palette.headingInk : palette.mutedInk,
                }}
              >
                <span
                  style={{
                    width: '17px',
                    height: '17px',
                    borderRadius: '9999px',
                    display: 'inline-flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    fontSize: '0.62rem',
                    fontWeight: 800,
                    backgroundColor: isCurrent || isDone ? palette.ctaSolid : palette.subtleFill,
                    color: isCurrent || isDone ? palette.ctaText : palette.mutedInk,
                    border: `1px solid ${isCurrent || isDone ? palette.ctaSolid : palette.stepBorder}`,
                  }}
                >
                  {isDone ? '✓' : s.id}
                </span>
                <span>{s.label}</span>
              </span>
              {idx < steps.length - 1 && (
                <span aria-hidden="true" style={{ width: '16px', height: '1px', backgroundColor: palette.stepBorder }} />
              )}
            </React.Fragment>
          );
        })}
      </div>
    );
  };

  // ── STEP 2: HIGHLIGHTS & PERSONAL NOTE (MATCHING LIGHT GLASSMORPHISM) ──────
  const renderTopicsAndNote = () => (
    <div
      ref={aspectsSectionRef}
      id="vt-step-aspects"
      data-testid="step-aspects"
      className="vt-scroll-anchor vt-step-reveal vt-section-pad"
      style={{ marginBottom: '14px' }}
    >
      <section
        className="vt-step-panel"
        style={{
          backgroundColor: palette.stepGlassBg,
          border: `1px solid ${palette.stepBorder}`,
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px', gap: '8px', flexWrap: 'wrap' }}>
          <h3 style={{ fontFamily: headingFont, fontSize: '1.06rem', fontWeight: 700, color: palette.headingInk, margin: 0 }}>
            {t.whatStoodOut || templateData?.experienceLabels?.whatStoodOut || 'What stood out?'}
          </h3>
          {setNothingSpecific && (
            <button
              type="button"
              onClick={() => setNothingSpecific(!nothingSpecific)}
              aria-pressed={nothingSpecific}
              style={{
                background: nothingSpecific ? `${palette.ctaSolid}18` : 'transparent',
                border: `1px solid ${nothingSpecific ? palette.ctaSolid : palette.stepBorder}`,
                borderRadius: '9999px',
                padding: '4px 11px',
                fontSize: '0.74rem',
                fontWeight: 600,
                color: nothingSpecific ? palette.accentInk : palette.mutedInk,
                cursor: 'pointer',
              }}
            >
              {t.nothingSpecific || 'Nothing specific'}
            </button>
          )}
        </div>
        <p style={{ margin: '0 0 12px', fontSize: '0.81rem', color: palette.mutedInk }}>
          {t.pickMatched || templateData?.experienceLabels?.pickMatched || 'Pick anything that matched your visit'}
        </p>

        <div
          style={{
            display: topicStyle === 'grid_tiles' ? 'grid' : 'flex',
            gridTemplateColumns: topicStyle === 'grid_tiles' ? 'repeat(auto-fill, minmax(130px, 1fr))' : undefined,
            flexWrap: 'wrap',
            gap: '8px',
            marginBottom: '14px',
          }}
        >
          {(availableTopics || []).map((top) => {
            const isSel = selectedTopics.includes(top.label) && !nothingSpecific;
            return (
              <button
                key={top.label}
                type="button"
                className="vt-chip-btn"
                aria-pressed={isSel}
                onClick={() => toggleTopic(top.label)}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: '7px',
                  minHeight: '38px',
                  padding: '7px 12px',
                  borderRadius: topicStyle === 'pill_tags' ? '9999px' : '12px',
                  border: isSel ? `1.5px solid ${palette.accentInk}` : `1px solid ${palette.stepBorder}`,
                  backgroundColor: isSel ? `${palette.ctaSolid}1A` : 'rgba(255, 255, 255, 0.72)',
                  color: isSel ? palette.accentInk : palette.textInk,
                  fontWeight: isSel ? 700 : 500,
                  fontSize: '0.83rem',
                  cursor: 'pointer',
                  transition: 'all 0.15s ease',
                  textAlign: 'left',
                }}
              >
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
                  <span>{top.icon}</span>
                  <span>{localizeTopic(top.label)}</span>
                </span>
                {isSel && <span aria-hidden="true" style={{ fontSize: '0.75rem', fontWeight: 800 }}>✓</span>}
              </button>
            );
          })}
        </div>

        {Array.isArray(catalogItems) && catalogItems.length > 0 && (
          <div style={{ marginBottom: '14px', paddingTop: '10px', borderTop: `1px dashed ${palette.stepBorder}` }}>
            <div style={{ fontSize: '0.74rem', fontWeight: 700, color: palette.mutedInk, marginBottom: '8px', textTransform: 'uppercase', letterSpacing: '0.4px' }}>
              {t.featuredHighlights || 'Specialties & Highlights'}
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '7px' }}>
              {catalogItems.filter((item) => item && item.name).map((item) => {
                const isItemSel = selectedTopics.includes(item.name) && !nothingSpecific;
                return (
                  <button
                    key={item.id || item.name}
                    type="button"
                    className="vt-chip-btn"
                    aria-pressed={isItemSel}
                    onClick={() => toggleTopic(item.name)}
                    style={{
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: '6px',
                      minHeight: '36px',
                      padding: '6px 11px',
                      borderRadius: '9999px',
                      border: isItemSel ? `1.5px solid ${palette.accentInk}` : `1px solid ${palette.stepBorder}`,
                      backgroundColor: isItemSel ? `${palette.ctaSolid}1A` : 'rgba(255, 255, 255, 0.72)',
                      color: isItemSel ? palette.accentInk : palette.textInk,
                      fontWeight: isItemSel ? 700 : 500,
                      fontSize: '0.82rem',
                      cursor: 'pointer',
                    }}
                  >
                    <span>{item.name}</span>
                    {(item.category_group || item.category_tag) && (
                      <span style={{ fontSize: '0.7rem', color: palette.mutedInk }}>• {item.category_group || item.category_tag}</span>
                    )}
                    {isItemSel && <span aria-hidden="true" style={{ fontSize: '0.74rem' }}>✓</span>}
                  </button>
                );
              })}
            </div>
          </div>
        )}

        <div style={{ marginBottom: !isAdminPreview ? '12px' : '0' }}>
          <label style={{ display: 'block', fontSize: '0.8rem', fontWeight: 700, color: palette.mutedInk, marginBottom: '6px' }}>
            {t.personalNote || 'Personal note'} ({t.optional || 'optional'})
          </label>
          <input
            type="text"
            value={personalNote}
            onChange={(e) => setPersonalNote(e.target.value)}
            placeholder={placeholder}
            style={{
              width: '100%',
              padding: '10px 13px',
              borderRadius: '12px',
              border: `1px solid ${palette.stepBorder}`,
              backgroundColor: 'rgba(255, 255, 255, 0.85)',
              color: palette.textInk,
              fontSize: '0.9rem',
              boxSizing: 'border-box',
              fontFamily: bodyFont,
            }}
          />
        </div>

        {!isAdminPreview && (
          <button
            type="button"
            data-testid="review-next-suggestions-btn"
            onClick={handleScrollToSuggestions}
            style={{
              width: '100%',
              padding: '10px 14px',
              borderRadius: btnRadius,
              border: `1px solid ${palette.accentInk}55`,
              backgroundColor: `${palette.accentInk}14`,
              color: palette.accentInk,
              fontSize: '0.85rem',
              fontWeight: 700,
              cursor: 'pointer',
              fontFamily: bodyFont,
            }}
          >
            {t.seeSuggestionsBtn || 'See Review Suggestions →'}
          </button>
        )}
      </section>
    </div>
  );

  const activeIdea = (ideas || []).find((i) => i.id === selectedIdeaId) || ideas?.[0] || null;
  const effectiveDraft = (draftReview && draftReview.trim()) ? draftReview : (activeIdea?.text || '');

  const handleCardSelect = (idea) => {
    setActiveProgressStep(3);
    onSelectIdea(idea);
  };

  const handleOpenEditForIdea = (idea, e) => {
    if (e) e.stopPropagation();
    setActiveProgressStep(3);
    setEditingIdeaId(idea.id || null);
    if (typeof onLoadDraftFromIdea === 'function') {
      onLoadDraftFromIdea(idea);
    } else {
      setDraftReview(idea.text);
    }
    setShowEditorMode(true);
    window.setTimeout(() => editorTextareaRef.current?.focus(), 60);
  };

  const handleSaveAndBackFromEditor = () => {
    if (editingIdeaId && typeof onUpdateIdeaText === 'function' && draftReview.trim()) {
      onUpdateIdeaText(editingIdeaId, draftReview.trim());
    }
    setShowEditorMode(false);
  };

  // ── STEP 3: SUGGESTIONS, EDIT & GOOGLE HANDOFF (MATCHING LIGHT GLASSMORPHISM) ──
  const renderSuggestionsAndCta = () => (
    <div
      ref={suggestionsSectionRef}
      id="vt-step-suggestions"
      data-testid="step-suggestions"
      className="vt-scroll-anchor vt-step-reveal vt-section-pad"
      style={{ marginBottom: '12px' }}
    >
      <section
        className="vt-step-panel"
        style={{
          backgroundColor: palette.stepGlassBg,
          border: `1px solid ${palette.stepBorder}`,
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px', gap: '8px', flexWrap: 'wrap' }}>
          <h3 style={{ fontFamily: headingFont, fontSize: '1.06rem', fontWeight: 700, color: palette.headingInk, margin: 0 }}>
            {showEditorMode ? (t.writeTitle || 'Edit Your Review') : (t.reviewIdeas || 'Review Suggestions')}
          </h3>
          <button
            type="button"
            data-testid="studio-toggle-editor-btn"
            onClick={() => {
              if (showEditorMode) {
                handleSaveAndBackFromEditor();
              } else {
                setEditingIdeaId(null);
                setShowEditorMode(true);
              }
            }}
            style={{
              background: 'rgba(255, 255, 255, 0.72)',
              border: `1px solid ${palette.stepBorder}`,
              borderRadius: '9999px',
              padding: '4px 11px',
              fontSize: '0.75rem',
              fontWeight: 600,
              color: palette.accentInk,
              cursor: 'pointer',
            }}
          >
            {showEditorMode ? (t.backToIdeas || '← Back to suggestions') : (t.writeOwn || '✍️ Write own')}
          </button>
        </div>
        <p style={{ margin: '0 0 12px', fontSize: '0.8rem', color: palette.mutedInk }}>
          {showEditorMode
            ? (t.writeSub || "Edit anything before posting — it's your words!")
            : (t.googleNotice || 'Select or edit a review below, then copy & open Google Review.')}
        </p>

        {showEditorMode ? (
          <div style={{ marginBottom: '14px' }}>
            <textarea
              ref={editorTextareaRef}
              rows={4}
              value={draftReview}
              onChange={(e) => setDraftReview(e.target.value)}
              placeholder={placeholder}
              style={{
                width: '100%',
                padding: '12px 13px',
                borderRadius: '12px',
                border: `1.5px solid ${palette.accentInk}66`,
                backgroundColor: 'rgba(255, 255, 255, 0.9)',
                color: palette.textInk,
                fontSize: '0.92rem',
                lineHeight: 1.5,
                boxSizing: 'border-box',
                fontFamily: bodyFont,
                resize: 'vertical',
              }}
            />
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '8px', gap: '8px', flexWrap: 'wrap' }}>
              {onMakeNatural && (
                <button
                  type="button"
                  onClick={onMakeNatural}
                  disabled={isRegenerating || !draftReview.trim()}
                  style={{
                    padding: '6px 12px',
                    borderRadius: '9999px',
                    border: `1px solid ${palette.stepBorder}`,
                    backgroundColor: 'rgba(255, 255, 255, 0.8)',
                    color: palette.textInk,
                    fontSize: '0.8rem',
                    fontWeight: 600,
                    cursor: isRegenerating ? 'wait' : 'pointer',
                  }}
                >
                  {isRegenerating ? (t.refiningNatural || '✨ Refining...') : (t.makeNatural || '✨ Make it more natural')}
                </button>
              )}
              <span style={{ fontSize: '0.74rem', color: palette.mutedInk }}>
                {(draftReview || '').length} {t.chars || 'chars'}
              </span>
            </div>
          </div>
        ) : (
          <>
            <p
              data-testid="tap-review-hint"
              style={{
                margin: '4px 0 10px',
                fontSize: '0.8rem',
                color: palette.mutedInk,
                lineHeight: 1.4,
              }}
            >
              {t.tapReviewHint || 'Tap a review to copy it and open Google Reviews.'}
            </p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
              {loadingIdeas && (!ideas || ideas.length === 0) ? (
                <div style={{ padding: '16px', textAlign: 'center', fontSize: '0.88rem', color: palette.mutedInk }}>
                  {t.refiningIdeas || 'Crafting review suggestions...'}
                </div>
              ) : (
                (ideas || []).map((idea, idx) => (
                  <div
                    key={idea.id || idx}
                    className="vt-idea-card"
                    style={{
                      padding: '12px 14px',
                      borderRadius: '14px',
                      border: `1px solid ${palette.stepBorder}`,
                      backgroundColor: 'rgba(255, 255, 255, 0.78)',
                      transition: 'all 0.15s ease',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px', gap: '8px' }}>
                      <span
                        style={{
                          fontSize: '0.7rem',
                          fontWeight: 800,
                          color: palette.accentInk,
                          textTransform: 'uppercase',
                          letterSpacing: '0.5px',
                        }}
                      >
                        {formatStyleLabel(idea.focus)}
                      </span>
                      <div style={{ display: 'inline-flex', alignItems: 'center', gap: '8px' }}>
                        <span style={{ fontSize: '0.72rem', fontWeight: 600, color: palette.mutedInk }}>
                          {t.cardCopyOpenHint || 'Copy & open'} ↗
                        </span>
                        <button
                          type="button"
                          data-testid={`studio-edit-idea-${idx}`}
                          onClick={(e) => handleOpenEditForIdea(idea, e)}
                          style={{
                            background: 'rgba(15, 23, 42, 0.06)',
                            border: `1px solid ${palette.stepBorder}`,
                            borderRadius: '8px',
                            padding: '3px 9px',
                            fontSize: '0.73rem',
                            fontWeight: 600,
                            color: palette.textInk,
                            cursor: 'pointer',
                          }}
                        >
                          {t.editBtn || 'Edit'}
                        </button>
                      </div>
                    </div>
                    <button
                      type="button"
                      data-testid={`studio-idea-card-${idx}`}
                      aria-label={`${formatStyleLabel(idea.focus)}: ${t.tapReviewHint || 'Tap to copy review and open Google Reviews'}`}
                      onClick={() => handleCardSelect(idea)}
                      style={{
                        display: 'block',
                        width: '100%',
                        textAlign: 'left',
                        background: 'transparent',
                        border: 'none',
                        padding: '2px 0',
                        margin: 0,
                        fontSize: '0.9rem',
                        color: palette.textInk,
                        lineHeight: 1.5,
                        cursor: 'pointer',
                      }}
                    >
                      {idea.text}
                    </button>
                  </div>
                ))
              )}
            </div>
          </>
        )}

        {showEditorMode && (
          <button
            type="button"
            className="vt-cta-btn"
            data-testid="studio-google-handoff-btn"
            onClick={() => onDirectGoogleHandoff(effectiveDraft)}
            style={{ ...getCtaButtonStyles(false), marginTop: '12px' }}
          >
            <span>{t.copyAndOpenGoogle || 'Copy & Open Google Review'}</span>
            <span aria-hidden="true">↗</span>
          </button>
        )}
      </section>
    </div>
  );

  const renderPrivatePrompt = () => (
    <div style={{ textAlign: 'center', padding: '4px 16px 6px', fontSize: '0.82rem', color: palette.mutedInk }}>
      <span>
        {rating >= 4
          ? (t.privatePromptGood || 'Want to share anything privately? ')
          : (t.privatePromptBad || 'Tell our team what could be better: ')}
      </span>
      <button
        type="button"
        data-testid="studio-private-feedback-btn"
        onClick={onOpenPrivateFeedback}
        style={{
          background: 'none',
          border: 'none',
          color: palette.accentInk,
          fontWeight: 700,
          textDecoration: 'underline',
          cursor: 'pointer',
          padding: 0,
          fontFamily: bodyFont,
          fontSize: '0.82rem',
        }}
      >
        {t.sendPrivateNote || 'Send private note'}
      </button>
    </div>
  );

  const renderBrandFooter = () => (
    <footer
      data-testid="vajra-tech-footer"
      style={{
        width: '100%',
        padding: '10px 16px 16px',
        textAlign: 'center',
        fontSize: '0.72rem',
        color: palette.mutedInk,
        letterSpacing: '0.025em',
        opacity: 0.85,
      }}
    >
      <span>Powered by Vajra Tech</span>
    </footer>
  );

  return (
    <div
      className={`vt-page-container vt-studio-template vt-dir-${designDirection} vt-layout-${layoutVariant} ${isForcedMobile ? 'vt-forced-mobile' : ''} ${isJourneyExpanded ? 'vt-expanded' : ''}`}
      data-template-id={templateData?.template?.id || 'studio'}
      data-category-slug={categorySlug}
      data-layout-variant={layoutVariant}
      data-button-style={buttonStyle}
      data-button-shape={buttonShape}
      style={{
        background: isForcedMobile ? palette.stageBg : palette.outerBackdrop,
        minHeight: isForcedMobile ? 'auto' : '100dvh',
        color: palette.textInk,
        fontFamily: bodyFont,
      }}
    >
      <div
        className="vt-studio-stage"
        style={{
          background: palette.stageBg,
          '--vt-stage-border': palette.stepBorder,
        }}
      >
        {renderInitialHeroAndGlass()}

        {isJourneyExpanded && (
          <>
            {renderProgressIndicator()}
            {renderTopicsAndNote()}
            {renderSuggestionsAndCta()}
            {renderPrivatePrompt()}
            {renderBrandFooter()}
          </>
        )}
      </div>
    </div>
  );
}

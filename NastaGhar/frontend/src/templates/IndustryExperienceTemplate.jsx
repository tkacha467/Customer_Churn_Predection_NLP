import React, { useMemo, useState } from 'react';
import { API_BASE } from '../lib/api';
import './industry-experience-template.css';

const resolveAssetUrl = (value) => {
  if (!value || typeof value !== 'string') return '';
  if (value.startsWith('https://') || value.startsWith('http://')) return value;
  return `${API_BASE}${value.startsWith('/') ? value : `/${value}`}`;
};

const FONT_FAMILIES = {
  editorial: 'Georgia, "Times New Roman", serif',
  modern: 'Inter, ui-sans-serif, system-ui, sans-serif',
  bold: 'Arial, Helvetica, sans-serif',
};

const clampPercent = (value, fallback) => {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? Math.max(3, Math.min(97, parsed)) : fallback;
};

/**
 * Shared data-driven renderer for the 45 business-specific presets.
 * The selected preset supplies its theme, copy and topics; tenant-published
 * branding is layered over it by the public Product A configuration endpoint.
 */
export default function IndustryExperienceTemplate({ templateData, journeyState }) {
  const {
    rating, setRating, hoverRating, setHoverRating, ratingLabel,
    availableTopics = [], selectedTopics = [], toggleTopic,
    nothingSpecific, setNothingSpecific, personalNote, setPersonalNote,
    touchpointLabel, touchpointValue, ideas = [], loadingIdeas,
    selectedIdeaId, onSelectIdea, draftReview, setDraftReview, onDirectGoogleHandoff,
    onOpenPrivateFeedback, t = {},
  } = journeyState;

  const [activeHotspot, setActiveHotspot] = useState(null);
  const theme = templateData?.theme || {};
  const experience = templateData?.experience || {};
  const branding = templateData?.branding || {};
  const businessName = templateData?.businessName || 'Your Business';
  const logo = resolveAssetUrl(branding.logoUrl || theme.logo_url || '');
  const cover = resolveAssetUrl(branding.coverImageUrl || theme.cover_image_url || '');
  const accent = theme.primaryAccent || '#315B7D';
  const secondary = theme.secondaryAccent || '#D1AD73';
  const background = theme.backgroundColor || '#FAF7F2';
  const textColor = theme.textColor || '#1E293B';
  const style = theme.templateStyle || 'classic';
  const hotspots = Array.isArray(experience.hotspots) ? experience.hotspots : [];
  const overlay = Math.max(0, Math.min(0.75, Number(experience.background_overlay ?? 0.34) || 0));
  const welcomeTitle = experience.welcome_title || businessName;
  const welcomeCaption = experience.welcome_caption || theme.badgeText || 'Your experience matters';

  const shellStyle = useMemo(() => ({
    '--vt-primary': accent,
    '--vt-secondary': secondary,
    '--vt-background': background,
    '--vt-text': textColor,
    '--vt-overlay': `rgba(5, 11, 18, ${overlay})`,
    '--vt-font': FONT_FAMILIES[theme.fontKey] || FONT_FAMILIES.modern,
  }), [accent, secondary, background, textColor, overlay, theme.fontKey]);

  const handleGoogle = () => {
    if (onDirectGoogleHandoff) onDirectGoogleHandoff(draftReview);
  };

  return (
    <main className={`vt-experience vt-experience--${style} vt-experience--motion-${experience.animation || 'smooth'}`} style={shellStyle}>
      <section className="vt-experience-hero" style={cover ? { backgroundImage: `linear-gradient(110deg, rgba(5,11,18,.78), var(--vt-overlay)), url("${cover}")` } : undefined}>
        <div className="vt-experience-topline">
          <span className="vt-experience-mark">
            {logo ? <img src={logo} alt={`${businessName} logo`} /> : <span aria-hidden="true">{templateData?.businessTypeIcon || templateData?.industry?.icon || '✦'}</span>}
          </span>
          <span className="vt-experience-business">{businessName}</span>
          <span className="vt-experience-badge">{theme.badgeText || 'Customer Experience'}</span>
        </div>
        <div className="vt-experience-hero-copy">
          <p className="vt-experience-eyebrow">{welcomeCaption}</p>
          <h1>{welcomeTitle}</h1>
          <p className="vt-experience-intro">{experience.tagline || 'We would love to hear about your visit.'}</p>
          {touchpointValue && <span className="vt-experience-touchpoint">{touchpointLabel}: {touchpointValue}</span>}
        </div>
        {experience.hotspots_enabled !== false && hotspots.length > 0 && (
          <div className="vt-experience-hotspots" aria-label="Interactive business highlights">
            {hotspots.map((spot, index) => (
              <button
                key={spot.id || index}
                type="button"
                className={`vt-experience-hotspot ${activeHotspot === index ? 'is-active' : ''}`}
                style={{ left: `${clampPercent(spot.x, 50)}%`, top: `${clampPercent(spot.y, 55)}%` }}
                onClick={() => setActiveHotspot(activeHotspot === index ? null : index)}
                aria-label={spot.label || `Business highlight ${index + 1}`}
              >
                <span className="vt-hotspot-pulse" />
                <span>{spot.label || `Highlight ${index + 1}`}</span>
              </button>
            ))}
          </div>
        )}
        {activeHotspot !== null && hotspots[activeHotspot] && (
          <div className="vt-experience-hotspot-caption" role="status">
            <strong>{hotspots[activeHotspot].label}</strong>
            <span>{hotspots[activeHotspot].caption || hotspots[activeHotspot].description || 'A highlight from our business.'}</span>
            <button type="button" onClick={() => setActiveHotspot(null)} aria-label="Close highlight">×</button>
          </div>
        )}
        <span className="vt-experience-scroll-hint">Your feedback starts below ↓</span>
      </section>

      <div className="vt-experience-content">
        <section className="vt-experience-rating vt-experience-panel">
          <div className="vt-experience-section-heading">
            <span className="vt-experience-step">01</span>
            <div>
              <p className="vt-experience-kicker">YOUR VISIT</p>
              <h2>{t.howWasVisit || 'How was your experience?'}</h2>
            </div>
          </div>
          <div className="vt-experience-stars" role="radiogroup" aria-label={t.howWasVisit || 'Rating'}>
            {[1, 2, 3, 4, 5].map((star) => (
              <button
                key={star}
                type="button"
                role="radio"
                aria-checked={rating === star}
                aria-label={`${star} star${star > 1 ? 's' : ''}`}
                onMouseEnter={() => setHoverRating(star)}
                onMouseLeave={() => setHoverRating(0)}
                onFocus={() => setHoverRating(star)}
                onBlur={() => setHoverRating(0)}
                onClick={() => setRating(star)}
              >
                {star <= (hoverRating || rating) ? '★' : '☆'}
              </button>
            ))}
          </div>
          <p className="vt-experience-rating-label">{ratingLabel?.emoji} {ratingLabel?.text || 'Tap a star to rate your visit'}</p>
        </section>

        <section className="vt-experience-panel">
          <div className="vt-experience-section-heading">
            <span className="vt-experience-step">02</span>
            <div>
              <p className="vt-experience-kicker">THE DETAILS</p>
              <h2>{templateData?.experienceLabels?.whatStoodOut || t.whatStoodOut || 'What stood out?'}</h2>
              <p className="vt-experience-subtitle">{templateData?.experienceLabels?.pickMatched || 'Choose the parts of your visit you want to mention.'}</p>
            </div>
          </div>
          <div className="vt-experience-topic-grid">
            {availableTopics.map((topic) => {
              const active = selectedTopics.includes(topic.label);
              return (
                <button
                  key={topic.label}
                  type="button"
                  className={`vt-experience-topic ${active ? 'is-selected' : ''}`}
                  aria-pressed={active}
                  onClick={() => toggleTopic(topic.label)}
                >
                  <span>{topic.icon || '✦'}</span>{topic.label}
                </button>
              );
            })}
          </div>
          <label className="vt-experience-note-label" htmlFor="vt-experience-note">{t.personalNote || 'Personal note'} <span>({t.optional || 'optional'})</span></label>
          <textarea
            id="vt-experience-note"
            rows="3"
            value={personalNote}
            onChange={(event) => setPersonalNote(event.target.value)}
            placeholder={templateData?.experienceLabels?.notePlaceholder || t.notePlaceholder || 'Add a detail about your visit...'}
          />
          <label className="vt-experience-none">
            <input type="checkbox" checked={Boolean(nothingSpecific)} onChange={(event) => setNothingSpecific(event.target.checked)} />
            <span>Nothing specific stood out</span>
          </label>
        </section>

        <section className="vt-experience-panel">
          <div className="vt-experience-section-heading">
            <span className="vt-experience-step">03</span>
            <div>
              <p className="vt-experience-kicker">YOUR WORDS</p>
              <h2>{t.reviewIdeas || 'Review ideas'}</h2>
              <p className="vt-experience-subtitle">Choose a suggestion that reflects what you experienced.</p>
            </div>
          </div>
          {loadingIdeas && <p className="vt-experience-loading">Preparing your review ideas…</p>}
          <div className="vt-experience-ideas">
            {ideas.map((idea) => (
              <button
                type="button"
                key={idea.id}
                className={`vt-experience-idea ${selectedIdeaId === idea.id ? 'is-selected' : ''}`}
                onClick={() => onSelectIdea(idea)}
              >
                <span className="vt-experience-idea-focus">{idea.focus}</span>
                <span>{idea.text}</span>
                <span className="vt-experience-idea-action">{selectedIdeaId === idea.id ? 'Selected ✓' : 'Use this review →'}</span>
              </button>
            ))}
          </div>
          <label className="vt-experience-note-label" htmlFor="vt-experience-review-draft">{t.reviewEditor || 'Your review'} <span>({t.editable || 'you can edit this before sharing'})</span></label>
          <textarea
            id="vt-experience-review-draft"
            rows="4"
            value={draftReview || ''}
            onChange={(event) => setDraftReview?.(event.target.value)}
            placeholder="Select a review idea above or write your own review..."
          />
          <button type="button" className="vt-experience-google" onClick={handleGoogle} disabled={!String(draftReview || '').trim()}>
            {t.copyAndOpenGoogle || 'Copy review & continue to Google'} <span aria-hidden="true">↗</span>
          </button>
          <p className="vt-experience-privacy">{rating >= 4 ? t.privatePromptGood : t.privatePromptBad} <button type="button" onClick={onOpenPrivateFeedback}>{t.sendPrivateNote || 'Send private feedback'}</button></p>
        </section>
        <p className="vt-experience-powered">Powered by ChurnLens • Google Review Assistant</p>
      </div>
    </main>
  );
}

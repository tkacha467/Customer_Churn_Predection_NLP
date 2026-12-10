import { useState, useEffect, useCallback, useMemo } from 'react';
import { apiFetch } from '../../lib/api';
import TemplateRenderer from '../../templates/TemplateRenderer';
import {
  UI_STRINGS,
  getLocalizedTopic,
  getFallbackIdeas,
  getStyleLabel,
} from '../CustomerReview';
import {
  AdminCard,
  AdminButton,
  AdminInput,
  AdminNotification,
} from './common';
import {
  SaveIcon,
  PlusIcon,
  CheckIcon,
  ResetIcon,
  ExternalLinkIcon,
  ProfileIcon,
  CloseIcon,
} from '../portal/PortalIcons';
import '../portal/UnifiedPortal.css';

const DEFAULT_TOPICS_BY_INDUSTRY = [
  'Food Quality', 'Taste & Flavour', 'Service', 'Cleanliness', 'Ambience', 'Value for Money'
];

const CURATED_PALETTES = [
  { name: 'Premium Dining', primary: '#EA580C', secondary: '#F59E0B', bg: '#0D0704', surface: '#18100B', text: '#FFF7ED', button: '#EA580C', border: '#3D2616' },
  { name: 'Traditional Ivory', primary: '#9A3412', secondary: '#D97706', bg: '#FBF3E4', surface: '#FFFBF2', text: '#2A180D', button: '#8C3D19', border: '#E5D0B1' },
  { name: 'Modern & Bold', primary: '#D4AF37', secondary: '#F59E0B', bg: '#07080B', surface: '#111319', text: '#F8FAFC', button: '#F4E2C1', border: '#2E2618' },
  { name: 'Culinary Emerald', primary: '#1B4332', secondary: '#C5A059', bg: '#FAF7F2', surface: '#FFFFFF', text: '#1A241E', button: '#1B4332', border: '#E5DEC9' },
  { name: 'Warm Roastery', primary: '#5C2D16', secondary: '#C68B59', bg: '#F7F1E8', surface: '#FFFDF9', text: '#2C1A12', button: '#5C2D16', border: '#E6D7C3' },
  { name: 'Clinical Teal', primary: '#0F766E', secondary: '#14B8A6', bg: '#F0FDFA', surface: '#FFFFFF', text: '#134E4A', button: '#0D9488', border: '#99F6E4' },
];

const FOCAL_PRESETS = [
  { label: 'Top', pos: '50% 15%' },
  { label: 'Center', pos: '50% 50%' },
  { label: 'Bottom', pos: '50% 85%' },
  { label: 'Left', pos: '15% 50%' },
  { label: 'Right', pos: '85% 50%' },
];

function parsePositionPercent(posStr) {
  const parts = String(posStr || '50% 50%').trim().split(/\s+/);
  const parseToken = (tok, axis) => {
    if (!tok) return 50;
    if (tok.endsWith('%')) {
      const n = parseInt(tok, 10);
      return Number.isFinite(n) ? Math.min(100, Math.max(0, n)) : 50;
    }
    if (axis === 'x') {
      if (tok === 'left') return 15;
      if (tok === 'right') return 85;
      return 50;
    }
    if (tok === 'top') return 15;
    if (tok === 'bottom') return 85;
    return 50;
  };
  return {
    x: parseToken(parts[0], 'x'),
    y: parseToken(parts[1] || parts[0], 'y'),
  };
}

/**
 * Optimizes oversized studio images in-browser before upload so high-resolution
 * camera or AI-generated photos never trigger HTTP 413 across reverse proxies
 * while remaining sharp on full-screen mobile displays.
 */
async function optimizeImageForStudioUpload(file, assetType) {
  const isCover = assetType === 'cover';
  const sizeTrigger = isCover ? 3 * 1024 * 1024 : 2 * 1024 * 1024;
  const maxEdge = isCover ? 2160 : 1024;
  if (!file || typeof window === 'undefined' || typeof createImageBitmap !== 'function') {
    return file;
  }
  try {
    const bitmap = await createImageBitmap(file);
    const { width, height } = bitmap;
    const needsResize = width > maxEdge || height > maxEdge;
    if (file.size <= sizeTrigger && !needsResize) {
      bitmap.close?.();
      return file;
    }

    const scale = Math.min(1, maxEdge / Math.max(width, height));
    const targetW = Math.max(1, Math.round(width * scale));
    const targetH = Math.max(1, Math.round(height * scale));
    const canvas = document.createElement('canvas');
    canvas.width = targetW;
    canvas.height = targetH;
    const ctx = canvas.getContext('2d');
    if (!ctx) {
      bitmap.close?.();
      return file;
    }
    ctx.drawImage(bitmap, 0, 0, targetW, targetH);
    bitmap.close?.();

    const outMime = isCover
      ? 'image/jpeg'
      : (file.type === 'image/png' ? 'image/png' : 'image/webp');
    const quality = isCover ? 0.9 : 0.92;
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, outMime, quality));
    if (!blob || blob.size >= file.size) {
      return file;
    }
    const baseName = (file.name || assetType).replace(/\.[^.]+$/, '');
    const ext = outMime === 'image/jpeg' ? '.jpg' : outMime === 'image/png' ? '.png' : '.webp';
    return new File([blob], `${baseName}${ext}`, { type: outMime, lastModified: Date.now() });
  } catch {
    return file;
  }
}

/**
 * VAJRA AI Main Admin Panel — Internal Dynamic Multi-Industry Template Studio.
 * Accessible ONLY to authorized Vajra AI super administrators inside VajraAdmin.
 * Operates strictly in the context of the selected client business profile.
 */
export default function AdminTemplateStudio({
  tenants = [],
  selectedBusinessId = '',
  onChangeBusinessId,
  onStudioPublished,
  onOpenCustomerPreview,
}) {
  const activeClientList = useMemo(() => {
    const eligible = tenants.filter(
      (t) => !t.entitlements || t.entitlements.includes('review_manager')
    );
    return eligible.length > 0 ? eligible : tenants;
  }, [tenants]);

  const businessId =
    selectedBusinessId ||
    activeClientList[0]?.id ||
    tenants[0]?.id ||
    'default_business';

  const currentClient = useMemo(
    () => tenants.find((t) => t.id === businessId) || null,
    [tenants, businessId]
  );

  // Studio Catalog State (15+ Categories, 45+ Templates)
  const [categories, setCategories] = useState([]);
  const [templates, setTemplates] = useState([]);
  const [designOptions, setDesignOptions] = useState({
    fonts: [],
    button_styles: [],
    button_shapes: [],
    header_styles: [],
    layout_variants: [],
  });

  // Studio Draft & Publish Metadata
  const [selectedCategory, setSelectedCategory] = useState('restaurant');
  const [selectedTemplateId, setSelectedTemplateId] = useState('restaurant_classic_bistro');
  const [publishedTemplateId, setPublishedTemplateId] = useState(null);
  const [publishedVersion, setPublishedVersion] = useState(0);
  const [isPublished, setIsPublished] = useState(false);
  const [hasUnpublishedChanges, setHasUnpublishedChanges] = useState(false);
  const [liveReviewUrl, setLiveReviewUrl] = useState(`/b/${encodeURIComponent(businessId)}/review`);

  // Business Branding & Asset State
  const [businessName, setBusinessName] = useState('');
  const [tagline, setTagline] = useState('');
  const [logoUrl, setLogoUrl] = useState('');
  const [coverImageUrl, setCoverImageUrl] = useState('');
  const [failedLogoUrl, setFailedLogoUrl] = useState('');
  const [failedCoverUrl, setFailedCoverUrl] = useState('');
  const [coverPosition, setCoverPosition] = useState('50% 50%');
  const [coverZoom, setCoverZoom] = useState(1.0);
  const [coverHeight, setCoverHeight] = useState('standard');
  const [showLogo, setShowLogo] = useState(true);
  const [showCoverImage, setShowCoverImage] = useState(false);

  // Theme Color & Typography Tokens
  const [primaryColor, setPrimaryColor] = useState('#1B4332');
  const [secondaryColor, setSecondaryColor] = useState('#C5A059');
  const [backgroundColor, setBackgroundColor] = useState('#FAF7F2');
  const [cardSurfaceColor, setCardSurfaceColor] = useState('#FFFFFF');
  const [textColor, setTextColor] = useState('#1A241E');
  const [buttonColor, setButtonColor] = useState('#1B4332');
  const [borderColor, setBorderColor] = useState('#E5DEC9');
  const [headingFontKey, setHeadingFontKey] = useState('playfair_display');
  const [bodyFontKey, setBodyFontKey] = useState('lato');

  // Layout & Control Styling
  const [layoutVariant, setLayoutVariant] = useState('editorial_split');
  const [headerStyle, setHeaderStyle] = useState('centered_crest');
  const [ratingStyle, setRatingStyle] = useState('classic_stars');
  const [topicStyle, setTopicStyle] = useState('outlined_chips');
  const [buttonStyle, setButtonStyle] = useState('elevated');
  const [buttonShape, setButtonShape] = useState('pill');
  const [cardDensity, setCardDensity] = useState('spacious');
  const [designDirection, setDesignDirection] = useState('classic');
  const [badgeText, setBadgeText] = useState('Signature Experience');

  // Google Review Destination, Language & Topics
  const [googleReviewUrl, setGoogleReviewUrl] = useState('');
  const [defaultLanguage, setDefaultLanguage] = useState('auto');
  const [previewLanguage, setPreviewLanguage] = useState('english');
  const [urlValidation, setUrlValidation] = useState({ tested: false, valid: false, message: '' });
  const [topics, setTopics] = useState(
    DEFAULT_TOPICS_BY_INDUSTRY.map((label) => ({ label, icon: '✨' }))
  );
  const [newTopicInput, setNewTopicInput] = useState('');

  // Live Interactive Preview State
  const [previewViewport, setPreviewViewport] = useState('mobile');
  const [previewRating, setPreviewRating] = useState(5);
  const [previewHoverRating, setPreviewHoverRating] = useState(0);
  const [previewSelectedTopics, setPreviewSelectedTopics] = useState([]);
  const [previewNote, setPreviewNote] = useState('');

  // Async Action States
  const [isLoading, setIsLoading] = useState(true);
  const [isSavingDraft, setIsSavingDraft] = useState(false);
  const [isPublishing, setIsPublishing] = useState(false);
  const [isResetting, setIsResetting] = useState(false);
  const [isUploadingLogo, setIsUploadingLogo] = useState(false);
  const [isUploadingCover, setIsUploadingCover] = useState(false);
  const [statusNotice, setStatusNotice] = useState({ type: '', text: '' });

  const showNotice = useCallback((type, text) => {
    setStatusNotice({ type, text });
    if (type === 'success') {
      setTimeout(() => {
        setStatusNotice((prev) => (prev.text === text ? { type: '', text: '' } : prev));
      }, 4500);
    }
  }, []);

  const validateUrl = useCallback((urlToTest) => {
    const raw = (urlToTest || '').trim();
    if (!raw) {
      return { tested: true, valid: false, message: 'Google Review URL is required' };
    }
    try {
      const parsed = new URL(raw);
      if (!['http:', 'https:'].includes(parsed.protocol)) {
        return { tested: true, valid: false, message: 'URL must use HTTPS protocol' };
      }
      const host = parsed.hostname.toLowerCase();
      const isGoogleHost = host.includes('google.com') || host.includes('g.page') || host.includes('goo.gl');
      if (!isGoogleHost) {
        return { tested: true, valid: false, message: 'Warning: Domain is not an official Google URL' };
      }
      return { tested: true, valid: true, message: 'Verified Google Review Link' };
    } catch {
      return { tested: true, valid: false, message: 'Invalid URL format' };
    }
  }, []);

  const applyStudioStateToForm = useCallback((studio) => {
    if (!studio) return;
    setSelectedCategory(studio.category_slug || 'restaurant');
    setSelectedTemplateId(studio.draft_template_id || 'restaurant_classic_bistro');
    setPublishedTemplateId(studio.published_template_id || null);
    setPublishedVersion(Number(studio.published_version || 0));
    setIsPublished(Boolean(studio.is_published));
    setHasUnpublishedChanges(Boolean(studio.has_unpublished_changes));
    if (studio.live_review_url) setLiveReviewUrl(studio.live_review_url);

    const cfg = studio.draft_config || {};
    const theme = cfg.theme || {};
    const layout = cfg.layout || {};
    const branding = cfg.branding || {};

    setBusinessName(cfg.business_name || studio.business_name || '');
    setTagline(branding.tagline || '');
    setLogoUrl(branding.logo_url || studio.shared_logo_url || '');
    setCoverImageUrl(branding.cover_image_url || '');
    setFailedLogoUrl('');
    setFailedCoverUrl('');
    setCoverPosition(branding.cover_position || '50% 50%');
    setCoverZoom(Number(branding.cover_zoom ?? 1.0) || 1.0);
    setCoverHeight(branding.cover_height || 'standard');
    setShowLogo(branding.show_logo !== false);
    setShowCoverImage(branding.show_cover_image !== false);
    setBadgeText(branding.badge_text || 'Customer Experience');

    const pCol = theme.primary_color || theme.primary_accent || '#1B4332';
    setPrimaryColor(pCol);
    setSecondaryColor(theme.secondary_color || theme.secondary_accent || '#C5A059');
    setBackgroundColor(theme.background_color || '#FAF7F2');
    setCardSurfaceColor(theme.card_surface_color || '#FFFFFF');
    setTextColor(theme.text_color || '#1A241E');
    setButtonColor(theme.button_color || pCol);
    setBorderColor(theme.border_color || '#E5DEC9');
    setHeadingFontKey(theme.heading_font_key || 'playfair_display');
    setBodyFontKey(theme.body_font_key || 'lato');

    setLayoutVariant(layout.layout_variant || 'editorial_split');
    setHeaderStyle(layout.header_style || 'centered_crest');
    setRatingStyle(layout.rating_style || 'classic_stars');
    setTopicStyle(layout.topic_style || 'outlined_chips');
    setButtonStyle(layout.button_style || 'elevated');
    setButtonShape(layout.button_shape || 'pill');
    setCardDensity(layout.card_density || 'spacious');
    setDesignDirection(cfg.design_direction || 'classic');

    if (cfg.google_review_url) {
      setGoogleReviewUrl(cfg.google_review_url);
      setUrlValidation(validateUrl(cfg.google_review_url));
    } else {
      setGoogleReviewUrl('');
      setUrlValidation({ tested: false, valid: false, message: '' });
    }
    const cfgLang = cfg.default_language || 'auto';
    setDefaultLanguage(cfgLang);
    if (cfgLang !== 'auto') {
      setPreviewLanguage(cfgLang);
    }

    if (Array.isArray(cfg.topics) && cfg.topics.length > 0) {
      const normalizedTopics = cfg.topics.map((item) =>
        typeof item === 'object' && item.label ? item : { label: String(item), icon: '✨' }
      );
      setTopics(normalizedTopics);
      setPreviewSelectedTopics(normalizedTopics.slice(0, 2).map((t) => t.label));
    }
  }, [validateUrl]);

  const loadStudioAndCatalog = useCallback(async () => {
    if (!businessId) return;
    setIsLoading(true);
    setStatusNotice({ type: '', text: '' });
    try {
      const [catRes, studioRes] = await Promise.all([
        apiFetch('/api/platform/studio/catalog'),
        apiFetch(`/api/platform/businesses/${encodeURIComponent(businessId)}/studio`),
      ]);
      if (catRes.ok) {
        const catData = await catRes.json();
        setCategories(Array.isArray(catData.categories) ? catData.categories : []);
        setTemplates(Array.isArray(catData.templates) ? catData.templates : []);
        if (catData.design_options) setDesignOptions(catData.design_options);
      } else {
        const err = await catRes.json().catch(() => ({}));
        throw new Error(err.detail || 'Platform administrator access required for Template Studio.');
      }

      if (studioRes.ok) {
        const studioData = await studioRes.json();
        applyStudioStateToForm(studioData);
      } else {
        const err = await studioRes.json().catch(() => ({}));
        throw new Error(err.detail || 'Could not load client Template Studio configuration.');
      }
    } catch (err) {
      showNotice('error', err.message || 'Failed to load Admin Template Studio.');
    } finally {
      setIsLoading(false);
    }
  }, [businessId, applyStudioStateToForm, showNotice]);

  useEffect(() => {
    loadStudioAndCatalog();
  }, [loadStudioAndCatalog]);

  const categoryTemplates = useMemo(
    () => templates.filter((t) => t.category_slug === selectedCategory),
    [templates, selectedCategory]
  );

  const currentCategoryObj = useMemo(
    () => categories.find((c) => c.slug === selectedCategory) || null,
    [categories, selectedCategory]
  );

  const publishedTemplateObj = useMemo(
    () => templates.find((t) => t.id === publishedTemplateId) || null,
    [templates, publishedTemplateId]
  );

  const applyTemplateDefaults = useCallback((tpl, preserveBranding = true) => {
    if (!tpl) return;
    const cfg = tpl.config || {};
    const theme = cfg.theme || {};
    const layout = cfg.layout || {};
    const branding = cfg.branding || {};

    setSelectedTemplateId(tpl.id);
    setSelectedCategory(tpl.category_slug);
    setDesignDirection(tpl.design_direction || 'classic');
    setBadgeText(branding.badge_text || tpl.category_name || 'Experience');

    const pCol = theme.primary_color || '#1B4332';
    setPrimaryColor(pCol);
    setSecondaryColor(theme.secondary_color || '#C5A059');
    setBackgroundColor(theme.background_color || '#FAF7F2');
    setCardSurfaceColor(theme.card_surface_color || '#FFFFFF');
    setTextColor(theme.text_color || '#1A241E');
    setButtonColor(theme.button_color || pCol);
    setBorderColor(theme.border_color || '#E5DEC9');
    setHeadingFontKey(theme.heading_font_key || 'playfair_display');
    setBodyFontKey(theme.body_font_key || 'lato');

    setLayoutVariant(layout.layout_variant || 'editorial_split');
    setHeaderStyle(layout.header_style || 'centered_crest');
    setRatingStyle(layout.rating_style || 'classic_stars');
    setTopicStyle(layout.topic_style || 'outlined_chips');
    setButtonStyle(layout.button_style || 'elevated');
    setButtonShape(layout.button_shape || 'pill');
    setCardDensity(layout.card_density || 'spacious');
    setShowCoverImage(Boolean(coverImageUrl || branding.show_cover_image));

    if (!preserveBranding || !tagline) {
      setTagline(branding.tagline || '');
    }
    if (Array.isArray(cfg.topics) && cfg.topics.length > 0 && !preserveBranding) {
      setTopics(cfg.topics);
      setPreviewSelectedTopics(cfg.topics.slice(0, 2).map((t) => t.label));
    }
    setHasUnpublishedChanges(true);
  }, [tagline, coverImageUrl]);

  const handleCategoryChange = (newCatSlug) => {
    setSelectedCategory(newCatSlug);
    const matching = templates.filter((t) => t.category_slug === newCatSlug);
    if (matching.length > 0) {
      applyTemplateDefaults(matching[0], false);
      const cat = categories.find((c) => c.slug === newCatSlug);
      if (cat) {
        setTagline(cat.default_tagline || '');
        if (Array.isArray(cat.default_topics) && cat.default_topics.length > 0) {
          setTopics(cat.default_topics);
          setPreviewSelectedTopics(cat.default_topics.slice(0, 2).map((t) => t.label));
        }
      }
    }
  };

  const buildStudioPayload = () => ({
    category_slug: selectedCategory,
    template_id: selectedTemplateId,
    config: {
      business_name: businessName.trim() || currentClient?.business_name || 'Business Name',
      google_review_url: googleReviewUrl.trim(),
      default_language: defaultLanguage,
      branding: {
        tagline: tagline.trim(),
        logo_url: logoUrl,
        cover_image_url: coverImageUrl,
        cover_position: coverPosition,
        cover_zoom: coverZoom,
        cover_height: coverHeight,
        show_logo: showLogo,
        show_cover_image: showCoverImage,
        badge_text: badgeText,
      },
      theme: {
        primary_color: primaryColor,
        secondary_color: secondaryColor,
        background_color: backgroundColor,
        card_surface_color: cardSurfaceColor,
        text_color: textColor,
        button_color: buttonColor,
        border_color: borderColor,
        heading_font_key: headingFontKey,
        body_font_key: bodyFontKey,
      },
      layout: {
        layout_variant: layoutVariant,
        header_style: headerStyle,
        rating_style: ratingStyle,
        topic_style: topicStyle,
        button_style: buttonStyle,
        button_shape: buttonShape,
        card_density: cardDensity,
      },
      topics,
    },
  });

  const handleSaveDraft = async () => {
    if (isSavingDraft) return;
    setIsSavingDraft(true);
    setStatusNotice({ type: '', text: '' });
    try {
      const res = await apiFetch(`/api/platform/businesses/${encodeURIComponent(businessId)}/studio/draft`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(buildStudioPayload()),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || 'Could not save client draft.');
      applyStudioStateToForm(data.studio);
      showNotice('success', `Draft saved for ${businessName || businessId}. Live customer page remains unchanged until you click Publish.`);
    } catch (err) {
      showNotice('error', err.message || 'Failed to save draft.');
    } finally {
      setIsSavingDraft(false);
    }
  };

  const handlePublishDesign = async () => {
    if (isPublishing) return;
    setIsPublishing(true);
    setStatusNotice({ type: '', text: '' });
    try {
      const res = await apiFetch(`/api/platform/businesses/${encodeURIComponent(businessId)}/studio/publish`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(buildStudioPayload()),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || 'Could not publish client template.');
      applyStudioStateToForm(data.studio);
      onStudioPublished?.(businessId, data.studio);
      showNotice('success', `Published v${data.studio?.published_version || 1} live for ${businessName || businessId}!`);
    } catch (err) {
      showNotice('error', err.message || 'Failed to publish design.');
    } finally {
      setIsPublishing(false);
    }
  };

  const handleRestoreDefaults = async () => {
    if (isResetting) return;
    setIsResetting(true);
    setStatusNotice({ type: '', text: '' });
    try {
      const res = await apiFetch(`/api/platform/businesses/${encodeURIComponent(businessId)}/studio/reset-default`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          category_slug: selectedCategory,
          template_id: selectedTemplateId,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || 'Failed to restore template defaults.');
      applyStudioStateToForm(data.studio);
      showNotice('success', 'Default template styling and highlights restored to draft.');
    } catch (err) {
      showNotice('error', err.message || 'Failed to restore defaults.');
    } finally {
      setIsResetting(false);
    }
  };

  const handleUploadAsset = async (file, assetType) => {
    if (!file) return;
    const isLogo = assetType === 'logo';
    const setBusy = isLogo ? setIsUploadingLogo : setIsUploadingCover;
    const endpoint = isLogo
      ? `/api/platform/businesses/${encodeURIComponent(businessId)}/studio/logo`
      : `/api/platform/businesses/${encodeURIComponent(businessId)}/studio/cover-image`;

    setBusy(true);
    setStatusNotice({ type: '', text: '' });
    try {
      const preparedFile = await optimizeImageForStudioUpload(file, assetType);
      const formData = new FormData();
      formData.append('file', preparedFile);
      const res = await apiFetch(endpoint, { method: 'POST', body: formData });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        if (res.status === 413) {
          throw new Error(
            data.detail ||
              `Image file exceeds the ${isLogo ? '5 MiB' : '20 MiB'} upload limit. Please use a smaller file.`
          );
        }
        throw new Error(data.detail || `Failed to upload ${assetType}.`);
      }
      if (isLogo) {
        setLogoUrl(data.url);
        setFailedLogoUrl('');
        setShowLogo(true);
      } else {
        setCoverImageUrl(data.url);
        setFailedCoverUrl('');
        setShowCoverImage(true);
        setCoverPosition('50% 50%');
        setCoverZoom(1.0);
      }
      setHasUnpublishedChanges(true);
      showNotice('success', `${isLogo ? 'Business logo' : 'Cover photograph'} uploaded (${data.dimensions?.width}×${data.dimensions?.height}px) into draft.`);
    } catch (err) {
      showNotice('error', err.message || `Error uploading ${assetType}.`);
    } finally {
      setBusy(false);
    }
  };

  const handleRemoveAsset = async (assetType) => {
    const isLogo = assetType === 'logo';
    const setBusy = isLogo ? setIsUploadingLogo : setIsUploadingCover;
    const endpoint = isLogo
      ? `/api/platform/businesses/${encodeURIComponent(businessId)}/studio/logo`
      : `/api/platform/businesses/${encodeURIComponent(businessId)}/studio/cover-image`;

    setBusy(true);
    try {
      const res = await apiFetch(endpoint, { method: 'DELETE' });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `Failed to remove ${assetType}.`);
      if (isLogo) {
        setLogoUrl('');
      } else {
        setCoverImageUrl('');
      }
      setHasUnpublishedChanges(true);
      showNotice('success', `${isLogo ? 'Logo removed — fallback emblem active' : 'Cover photograph removed — template fallback artwork active'}.`);
    } catch (err) {
      showNotice('error', err.message || `Failed to remove ${assetType}.`);
    } finally {
      setBusy(false);
    }
  };

  const handleAddTopic = () => {
    const trimmed = newTopicInput.trim();
    if (!trimmed) return;
    if (!topics.some((t) => t.label.toLowerCase() === trimmed.toLowerCase())) {
      setTopics([...topics, { label: trimmed, icon: '✨' }]);
      setHasUnpublishedChanges(true);
    }
    setNewTopicInput('');
  };

  const handleRemoveTopic = (labelToRemove) => {
    setTopics(topics.filter((t) => t.label !== labelToRemove));
    setHasUnpublishedChanges(true);
  };

  const handleLoadCategoryDefaultTopics = () => {
    const defaults = currentCategoryObj?.default_topics || [];
    if (defaults.length > 0) {
      setTopics(defaults);
      setPreviewSelectedTopics(defaults.slice(0, 2).map((t) => t.label));
      setHasUnpublishedChanges(true);
      showNotice('success', `Loaded ${currentCategoryObj?.name || 'category'} default highlights.`);
    }
  };

  const focalCoords = useMemo(() => parsePositionPercent(coverPosition), [coverPosition]);

  const previewTemplateData = useMemo(() => ({
    businessId,
    businessName: businessName || currentClient?.business_name || 'Client Business',
    category: currentCategoryObj?.name || 'Restaurant',
    googleReviewUrl,
    industry: {
      slug: currentCategoryObj?.canonical_industry_id || 'restaurant',
      studioCategorySlug: selectedCategory,
      name: currentCategoryObj?.name || 'Restaurant',
      icon: currentCategoryObj?.icon || '🍽️',
    },
    template: {
      id: selectedTemplateId,
      slug: selectedTemplateId,
      design_direction: designDirection,
      is_studio_template: true,
    },
    branding: {
      tagline,
      logo_url: failedLogoUrl === logoUrl ? '' : logoUrl,
      cover_image_url: failedCoverUrl === coverImageUrl ? '' : coverImageUrl,
      cover_position: coverPosition,
      cover_zoom: coverZoom,
      cover_height: coverHeight,
      show_logo: showLogo,
      show_cover_image: showCoverImage,
      badge_text: badgeText,
    },
    theme: {
      primary_color: primaryColor,
      secondary_color: secondaryColor,
      background_color: backgroundColor,
      card_surface_color: cardSurfaceColor,
      text_color: textColor,
      button_color: buttonColor,
      border_color: borderColor,
      heading_font_key: headingFontKey,
      body_font_key: bodyFontKey,
    },
    layout: {
      layout_variant: layoutVariant,
      header_style: headerStyle,
      rating_style: ratingStyle,
      topic_style: topicStyle,
      button_style: buttonStyle,
      button_shape: buttonShape,
      card_density: cardDensity,
    },
    industryVisual: {
      icon: currentCategoryObj?.icon || '🍽️',
      touchpoint_noun: currentCategoryObj?.touchpoint_noun || 'Location',
    },
    experienceLabels: {
      notePlaceholder: currentCategoryObj?.note_placeholder || 'Share a few details about your visit...',
    },
  }), [
    businessId, businessName, currentClient, currentCategoryObj, googleReviewUrl, selectedCategory,
    selectedTemplateId, designDirection, tagline, logoUrl, failedLogoUrl, coverImageUrl, failedCoverUrl,
    coverPosition, coverZoom, coverHeight, showLogo, showCoverImage, badgeText, primaryColor,
    secondaryColor, backgroundColor, cardSurfaceColor, textColor, buttonColor, borderColor,
    headingFontKey, bodyFontKey, layoutVariant, headerStyle, ratingStyle, topicStyle,
    buttonStyle, buttonShape, cardDensity,
  ]);

  const previewJourneyState = useMemo(() => {
    const activePrevLang = previewLanguage || (defaultLanguage !== 'auto' ? defaultLanguage : 'english');
    const prevT = UI_STRINGS[activePrevLang] || UI_STRINGS.english;
    const ratingTexts = prevT.ratings || {
      5: { text: 'Loved it!', emoji: '🤩' },
      4: { text: 'Really good', emoji: '😊' },
      3: { text: 'It was okay', emoji: '🙂' },
      2: { text: 'Disappointed', emoji: '😕' },
      1: { text: 'Not good', emoji: '😞' },
    };
    const localizedFallbackIdeas = getFallbackIdeas(
      previewRating,
      previewNote,
      activePrevLang,
      businessName || 'this place',
      previewSelectedTopics,
      currentCategoryObj?.canonical_industry_id || 'restaurant'
    );
    return {
      rating: previewRating,
      setRating: setPreviewRating,
      hoverRating: previewHoverRating,
      setHoverRating: setPreviewHoverRating,
      ratingLabel: ratingTexts[previewHoverRating || previewRating],
      availableTopics: topics,
      selectedTopics: previewSelectedTopics,
      toggleTopic: (lbl) => {
        setPreviewSelectedTopics((prev) =>
          prev.includes(lbl) ? prev.filter((x) => x !== lbl) : [...prev, lbl]
        );
      },
      personalNote: previewNote,
      setPersonalNote: setPreviewNote,
      ideas: localizedFallbackIdeas,
      selectedIdeaId: localizedFallbackIdeas[0]?.id || 'opt1',
      onSelectIdea: () => showNotice('success', 'Admin Preview: Customer selected AI suggestion & opened Google Review.'),
      draftReview: localizedFallbackIdeas[0]?.text || `Great visit to ${businessName || 'this place'}!`,
      setDraftReview: () => {},
      onDirectGoogleHandoff: () => showNotice('success', 'Admin Preview: Customer clicked Copy & Open Google Review.'),
      onOpenPrivateFeedback: () => showNotice('success', 'Admin Preview: Customer opened Private Feedback modal.'),
      localizeTopic: (lbl) => getLocalizedTopic(lbl, activePrevLang),
      formatStyleLabel: (f) => getStyleLabel(f, activePrevLang),
      language: activePrevLang,
      onChangeLanguage: (nextLang) => setPreviewLanguage(nextLang),
      t: prevT,
      isAdminPreview: true,
    };
  }, [previewRating, previewHoverRating, topics, previewSelectedTopics, previewNote, previewLanguage, defaultLanguage, currentCategoryObj, businessName, showNotice]);

  if (isLoading) {
    return (
      <div className="admin-studio-loading" data-testid="admin-template-studio-loading" style={{ padding: '48px', textAlign: 'center', color: '#475569' }}>
        <p style={{ fontSize: '14px', fontWeight: 600 }}>Loading Vajra AI Internal Template Studio…</p>
      </div>
    );
  }

  return (
    <div data-testid="admin-template-studio-root" className="admin-studio-root">
      {/* TOP BAR: Internal Admin Client Selector & Live Publication State */}
      <div className="admin-studio-topbar">
        <div className="admin-studio-topbar-heading">
          <div style={{ fontSize: '12px', fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.8px', color: '#174D3A', marginBottom: '4px' }}>
            Internal Vajra AI Administration • Client Review UI Studio
          </div>
          <h2 style={{ margin: 0, fontSize: '22px', fontWeight: 800, color: '#1E293B', lineHeight: 1.25 }}>
            Configure Branded Review Experience
          </h2>
          <p style={{ margin: '4px 0 0', fontSize: '14px', color: '#64748B', lineHeight: 1.45 }}>
            Changes saved here are scoped strictly to the selected client below. Clients cannot access or alter these controls.
          </p>
        </div>

        <div className="admin-studio-topbar-controls">
          {/* Client Selector */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
            <label htmlFor="admin-studio-client-select" style={{ fontSize: '12.5px', fontWeight: 700, color: '#475569' }}>
              Active Client Profile
            </label>
            <select
              id="admin-studio-client-select"
              data-testid="admin-studio-client-select"
              className="admin-studio-client-select"
              value={businessId}
              onChange={(e) => onChangeBusinessId?.(e.target.value)}
            >
              {activeClientList.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.business_name} ({t.id})
                </option>
              ))}
            </select>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: '6px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
              <span
                data-testid="studio-publication-badge"
                style={{
                  fontSize: '13px',
                  fontWeight: 700,
                  padding: '6px 12px',
                  borderRadius: '9999px',
                  backgroundColor: isPublished && !hasUnpublishedChanges ? '#DCFCE7' : '#FEF3C7',
                  color: isPublished && !hasUnpublishedChanges ? '#166534' : '#92400E',
                  border: `1px solid ${isPublished && !hasUnpublishedChanges ? '#86EFAC' : '#FCD34D'}`,
                }}
              >
                {isPublished
                  ? (hasUnpublishedChanges
                      ? `Draft Modified (Live: ${publishedTemplateObj?.name || publishedTemplateId} v${publishedVersion})`
                      : `Published Live: ${publishedTemplateObj?.name || publishedTemplateId} (v${publishedVersion})`)
                  : 'Unpublished Draft'}
              </span>
              <AdminButton
                type="button"
                variant="outline"
                size="sm"
                onClick={() => onOpenCustomerPreview ? onOpenCustomerPreview(businessId) : window.open(liveReviewUrl, '_blank', 'noopener,noreferrer')}
                icon={<ExternalLinkIcon size={13} />}
                data-testid="open-live-review-btn"
              >
                Open Public Review URL
              </AdminButton>
              <AdminButton
                type="button"
                variant="secondary"
                size="sm"
                onClick={handleSaveDraft}
                disabled={isSavingDraft || isPublishing}
                icon={<SaveIcon size={13} />}
                data-testid="studio-top-save-draft-btn"
              >
                {isSavingDraft ? 'Saving…' : 'Save Draft'}
              </AdminButton>
              <AdminButton
                type="button"
                variant="primary"
                size="sm"
                onClick={handlePublishDesign}
                disabled={isPublishing || isSavingDraft}
                icon={<CheckIcon size={13} />}
                data-testid="studio-top-publish-btn"
              >
                {isPublishing ? 'Publishing…' : 'Publish Design'}
              </AdminButton>
            </div>
          </div>
        </div>
      </div>

      {statusNotice.text && (
        <AdminNotification type={statusNotice.type} message={statusNotice.text} />
      )}

      {/* MAIN SPLIT STUDIO WORKSPACE */}
      <div
        className={`admin-studio-split ${previewViewport === 'desktop' ? 'admin-studio-split--desktop' : ''}`}
      >
        {/* LEFT COLUMN: Configuration Controls */}
        <div className="admin-studio-main-col">

          {/* STEP 1: Business Category */}
          <AdminCard
            title="1. Client Business Category"
            subtitle={`Select the industry category for ${currentClient?.business_name || businessId} (${categories.length} Categories).`}
          >
            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
              <div className="vajra-form-group">
                <label className="vajra-form-label" htmlFor="studio-category-select">Business Category ({categories.length} Industries)</label>
                <select
                  id="studio-category-select"
                  data-testid="studio-category-select"
                  className="vajra-select"
                  value={selectedCategory}
                  onChange={(e) => handleCategoryChange(e.target.value)}
                >
                  {categories.map((cat) => (
                    <option key={cat.slug} value={cat.slug}>
                      {cat.icon} {cat.name}
                    </option>
                  ))}
                </select>
                <span className="vajra-form-hint">
                  Touchpoint: <strong>{currentCategoryObj?.touchpoint_noun || 'Location'}</strong>
                </span>
              </div>

              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
                {categories.map((cat) => {
                  const active = cat.slug === selectedCategory;
                  return (
                    <button
                      key={cat.slug}
                      type="button"
                      data-testid={`studio-cat-pill-${cat.slug}`}
                      onClick={() => handleCategoryChange(cat.slug)}
                      style={{
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '6px',
                        padding: '6px 12px',
                        borderRadius: '9999px',
                        fontSize: '13.5px',
                        fontWeight: active ? 700 : 500,
                        border: active ? '1.5px solid #174D3A' : '1px solid #D9E2DB',
                        backgroundColor: active ? '#E8F5EE' : '#FFFFFF',
                        color: active ? '#174D3A' : '#26352D',
                        cursor: 'pointer',
                      }}
                    >
                      <span>{cat.icon}</span>
                      <span>{cat.name}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          </AdminCard>

          {/* STEP 2: Assign Template */}
          <AdminCard
            title="2. Assign Design Template"
            subtitle={`Choose from ${categoryTemplates.length} distinct design directions for ${currentCategoryObj?.name || 'this business'}.`}
          >
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 210px), 1fr))', gap: '12px' }}>
              {categoryTemplates.map((tpl) => {
                const isSel = tpl.id === selectedTemplateId;
                const tTheme = tpl.config?.theme || {};
                const tLayout = tpl.config?.layout || {};
                return (
                  <button
                    key={tpl.id}
                    type="button"
                    data-testid={`studio-tpl-card-${tpl.id}`}
                    onClick={() => applyTemplateDefaults(tpl, true)}
                    style={{
                      textAlign: 'left',
                      padding: '14px',
                      borderRadius: '12px',
                      border: isSel ? '2px solid #174D3A' : '1px solid #D9E2DB',
                      backgroundColor: isSel ? '#F2F9F5' : '#FFFFFF',
                      cursor: 'pointer',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '8px',
                      boxShadow: isSel ? '0 4px 12px rgba(23,77,58,0.12)' : '0 1px 3px rgba(0,0,0,0.03)',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', width: '100%' }}>
                      <span
                        style={{
                          fontSize: '11.5px',
                          fontWeight: 700,
                          textTransform: 'uppercase',
                          letterSpacing: '0.5px',
                          padding: '3px 9px',
                          borderRadius: '9999px',
                          backgroundColor: '#EEF2EF',
                          color: '#174D3A',
                        }}
                      >
                        {tpl.design_direction_label}
                      </span>
                      {isSel && (
                        <span style={{ color: '#174D3A', fontWeight: 700, fontSize: '13px', display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                          <CheckIcon size={14} /> Assigned
                        </span>
                      )}
                    </div>
                    {/* Mini Theme Visual Preview Bar */}
                    <div
                      aria-hidden="true"
                      style={{
                        height: '44px',
                        width: '100%',
                        borderRadius: '8px',
                        backgroundColor: tTheme.background_color || '#FAF7F2',
                        border: `1px solid ${tTheme.border_color || 'rgba(15,23,42,0.12)'}`,
                        padding: '7px 9px',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: '8px',
                        boxSizing: 'border-box',
                      }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                        <span style={{ width: '18px', height: '18px', borderRadius: '6px', backgroundColor: tTheme.primary_color || '#1B4332', display: 'inline-block' }} />
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '3px' }}>
                          <span style={{ width: '48px', height: '5px', borderRadius: '3px', backgroundColor: tTheme.text_color || '#1A241E', opacity: 0.85, display: 'block' }} />
                          <span style={{ width: '32px', height: '4px', borderRadius: '3px', backgroundColor: tTheme.secondary_color || '#C5A059', opacity: 0.9, display: 'block' }} />
                        </div>
                      </div>
                      <span
                        style={{
                          padding: '3px 8px',
                          borderRadius: tLayout.button_shape === 'sharp' ? '4px' : '9999px',
                          backgroundColor: tTheme.button_color || tTheme.primary_color || '#1B4332',
                          color: '#FFFFFF',
                          fontSize: '9px',
                          fontWeight: 700,
                        }}
                      >
                        ★★★★★
                      </span>
                    </div>
                    <div style={{ fontSize: '16px', fontWeight: 700, color: '#26352D' }}>{tpl.name}</div>
                    <div style={{ fontSize: '13.5px', color: '#718078', lineHeight: 1.45 }}>{tpl.description}</div>
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginTop: '4px' }}>
                      <div style={{ display: 'flex', gap: '5px' }}>
                        {[tTheme.background_color, tTheme.primary_color, tTheme.secondary_color].map((col, idx) => (
                          <span
                            key={idx}
                            style={{
                              width: '14px',
                              height: '14px',
                              borderRadius: '50%',
                              backgroundColor: col || '#ccc',
                              border: '1px solid rgba(0,0,0,0.15)',
                            }}
                          />
                        ))}
                      </div>
                      <span style={{ fontSize: '12.5px', color: '#718078', fontWeight: 600, textTransform: 'capitalize' }}>
                        {(tLayout.layout_variant || '').replace('_', ' ')}
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          </AdminCard>

          {/* STEP 3: Client Branding, Logo & Cover Photograph + Crop/Focal Point */}
          <AdminCard
            title="3. Client Branding, Logo & Cover Photograph"
            subtitle="Manage business name, tagline, high-res logo, and real cover banner photograph with focal positioning."
          >
            <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 220px), 1fr))', gap: '14px' }}>
                <AdminInput
                  label="Client Business Name"
                  id="studio-business-name"
                  value={businessName}
                  onChange={(e) => { setBusinessName(e.target.value); setHasUnpublishedChanges(true); }}
                  placeholder="e.g. Roast Corner Cafe"
                  required
                />
                <AdminInput
                  label="Tagline (Optional)"
                  id="studio-tagline"
                  value={tagline}
                  onChange={(e) => { setTagline(e.target.value); setHasUnpublishedChanges(true); }}
                  placeholder="e.g. Specialty Pour Over & Warm Pastries"
                />
              </div>

              {/* Business Logo Upload / Replace / Remove */}
              <div style={{ padding: '14px', borderRadius: '10px', border: '1px solid #D9E2DB', backgroundColor: '#FAF9F6' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '14px', minWidth: 0, flex: '1 1 260px' }}>
                    <div
                      style={{
                        width: '64px',
                        height: '64px',
                        flexShrink: 0,
                        borderRadius: '12px',
                        backgroundColor: '#FFFFFF',
                        border: '1px solid #D9E2DB',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        overflow: 'hidden',
                        padding: '4px',
                      }}
                    >
                      {logoUrl && failedLogoUrl !== logoUrl ? (
                        <img
                          src={logoUrl}
                          alt="Client logo preview"
                          data-testid="studio-uploaded-logo-preview"
                          onError={() => setFailedLogoUrl(logoUrl)}
                          style={{ maxWidth: '100%', maxHeight: '100%', width: 'auto', height: 'auto', objectFit: 'contain' }}
                        />
                      ) : (
                        <ProfileIcon size={24} />
                      )}
                    </div>
                    <div>
                      <div style={{ fontSize: '15px', fontWeight: 700, color: '#26352D' }}>Business Logo</div>
                      <div style={{ fontSize: '13px', color: '#718078', lineHeight: 1.45 }}>
                        PNG, JPG, JPEG, or WebP (up to 5 MiB; large files auto-optimized). Aspect ratio preserved cleanly without distortion.
                      </div>
                      {logoUrl && failedLogoUrl === logoUrl && (
                        <div style={{ fontSize: '12px', color: '#B45309', marginTop: '4px', fontWeight: 600 }}>
                          Stored logo asset could not be loaded — displaying fallback emblem until replaced or removed.
                        </div>
                      )}
                    </div>
                  </div>
                  <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
                    <label
                      className="vajra-btn-secondary"
                      style={{ cursor: isUploadingLogo ? 'wait' : 'pointer', padding: '7px 14px', fontSize: '13.5px', display: 'inline-flex', alignItems: 'center' }}
                    >
                      {isUploadingLogo ? 'Uploading…' : (logoUrl ? 'Replace Logo' : 'Upload Logo')}
                      <input
                        type="file"
                        accept="image/png,image/jpeg,image/webp"
                        data-testid="studio-logo-input"
                        style={{ display: 'none' }}
                        disabled={isUploadingLogo}
                        onChange={(e) => {
                          const f = e.target.files?.[0];
                          if (f) handleUploadAsset(f, 'logo');
                          e.target.value = '';
                        }}
                      />
                    </label>
                    {logoUrl && (
                      <AdminButton
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => handleRemoveAsset('logo')}
                        disabled={isUploadingLogo}
                        data-testid="studio-remove-logo-btn"
                      >
                        Remove Logo
                      </AdminButton>
                    )}
                  </div>
                </div>
              </div>

              {/* Cover Photograph Upload + Crop / Focal Position Controls */}
              <div style={{ padding: '14px', borderRadius: '10px', border: '1px solid #D9E2DB', backgroundColor: '#FAF9F6', display: 'flex', flexDirection: 'column', gap: '12px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '14px', minWidth: 0, flex: '1 1 260px' }}>
                    <div
                      style={{
                        width: '104px',
                        height: '60px',
                        flexShrink: 0,
                        borderRadius: '8px',
                        backgroundColor: '#FFFFFF',
                        border: '1px solid #D9E2DB',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        overflow: 'hidden',
                        fontSize: '11px',
                        color: '#718078',
                      }}
                    >
                      {coverImageUrl && failedCoverUrl !== coverImageUrl ? (
                        <img
                          src={coverImageUrl}
                          alt="Cover photograph preview"
                          data-testid="studio-uploaded-cover-preview"
                          onError={() => setFailedCoverUrl(coverImageUrl)}
                          style={{
                            width: '100%',
                            height: '100%',
                            objectFit: 'cover',
                            objectPosition: coverPosition,
                            transform: coverZoom > 1 ? `scale(${coverZoom})` : undefined,
                            transformOrigin: coverPosition,
                          }}
                        />
                      ) : (
                        <span>Template Art</span>
                      )}
                    </div>
                    <div>
                      <div style={{ fontSize: '15px', fontWeight: 700, color: '#26352D' }}>
                        Business Cover / Banner Photograph
                      </div>
                      <div style={{ fontSize: '13px', color: '#718078', lineHeight: 1.45 }}>
                        Upload an interior/food/equipment photo (PNG, JPG, WebP up to 20 MiB; large images auto-optimized). Falls back to template artwork when unset.
                      </div>
                    </div>
                  </div>
                  <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
                    <label
                      className="vajra-btn-secondary"
                      style={{ cursor: isUploadingCover ? 'wait' : 'pointer', padding: '7px 14px', fontSize: '13.5px', display: 'inline-flex', alignItems: 'center' }}
                    >
                      {isUploadingCover ? 'Uploading…' : (coverImageUrl ? 'Replace Cover Photo' : 'Upload Cover Photo')}
                      <input
                        type="file"
                        accept="image/png,image/jpeg,image/webp"
                        data-testid="studio-cover-input"
                        style={{ display: 'none' }}
                        disabled={isUploadingCover}
                        onChange={(e) => {
                          const f = e.target.files?.[0];
                          if (f) handleUploadAsset(f, 'cover');
                          e.target.value = '';
                        }}
                      />
                    </label>
                    {coverImageUrl && (
                      <AdminButton
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => handleRemoveAsset('cover')}
                        disabled={isUploadingCover}
                        data-testid="studio-remove-cover-btn"
                      >
                        Remove Photo
                      </AdminButton>
                    )}
                  </div>
                </div>

                {/* Cropping, Focal Alignment & Banner Height Controls */}
                {coverImageUrl && (
                  <div
                    data-testid="studio-cover-crop-controls"
                    style={{
                      borderTop: '1px solid #E2E8F0',
                      paddingTop: '12px',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '10px',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px' }}>
                      <span style={{ fontSize: '13px', fontWeight: 700, color: '#334155' }}>
                        Cover Photo Framing & Crop Position ({coverPosition}, {coverZoom.toFixed(2)}×)
                      </span>
                      <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                        {FOCAL_PRESETS.map((fp) => {
                          const active = coverPosition === fp.pos;
                          return (
                            <button
                              key={fp.label}
                              type="button"
                              onClick={() => { setCoverPosition(fp.pos); setHasUnpublishedChanges(true); }}
                              style={{
                                padding: '4px 10px',
                                borderRadius: '6px',
                                fontSize: '12.5px',
                                fontWeight: active ? 700 : 500,
                                border: active ? '1.5px solid #174D3A' : '1px solid #CBD5E1',
                                backgroundColor: active ? '#E8F5EE' : '#FFFFFF',
                                color: active ? '#174D3A' : '#334155',
                                cursor: 'pointer',
                              }}
                            >
                              {fp.label}
                            </button>
                          );
                        })}
                      </div>
                    </div>

                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 145px), 1fr))', gap: '12px', alignItems: 'center' }}>
                      <label style={{ fontSize: '13px', color: '#475569', display: 'flex', flexDirection: 'column', gap: '4px' }}>
                        <span>Horizontal Focus ({focalCoords.x}%)</span>
                        <input
                          type="range"
                          min="0"
                          max="100"
                          value={focalCoords.x}
                          onChange={(e) => {
                            setCoverPosition(`${e.target.value}% ${focalCoords.y}%`);
                            setHasUnpublishedChanges(true);
                          }}
                        />
                      </label>
                      <label style={{ fontSize: '13px', color: '#475569', display: 'flex', flexDirection: 'column', gap: '4px' }}>
                        <span>Vertical Focus ({focalCoords.y}%)</span>
                        <input
                          type="range"
                          min="0"
                          max="100"
                          value={focalCoords.y}
                          onChange={(e) => {
                            setCoverPosition(`${focalCoords.x}% ${e.target.value}%`);
                            setHasUnpublishedChanges(true);
                          }}
                        />
                      </label>
                      <label style={{ fontSize: '13px', color: '#475569', display: 'flex', flexDirection: 'column', gap: '4px' }}>
                        <span>Crop Zoom ({coverZoom.toFixed(2)}×)</span>
                        <input
                          type="range"
                          min="1"
                          max="2"
                          step="0.05"
                          value={coverZoom}
                          onChange={(e) => {
                            setCoverZoom(parseFloat(e.target.value));
                            setHasUnpublishedChanges(true);
                          }}
                        />
                      </label>
                      <label style={{ fontSize: '13px', color: '#475569', display: 'flex', flexDirection: 'column', gap: '4px' }}>
                        <span>Banner Height</span>
                        <select
                          value={coverHeight}
                          onChange={(e) => { setCoverHeight(e.target.value); setHasUnpublishedChanges(true); }}
                          className="vajra-select"
                          style={{ padding: '4px 8px', fontSize: '13px' }}
                        >
                          <option value="compact">Compact</option>
                          <option value="standard">Standard</option>
                          <option value="tall">Tall Showcase</option>
                        </select>
                      </label>
                    </div>
                  </div>
                )}
              </div>
            </div>
          </AdminCard>

          {/* STEP 4: Appearance Customization */}
          <AdminCard
            title="4. Customize Appearance"
            subtitle="Configure brand palette, heading & body fonts, header style, layout variant, and buttons."
            actions={
              <AdminButton
                type="button"
                variant="outline"
                size="sm"
                onClick={handleRestoreDefaults}
                disabled={isResetting}
                icon={<ResetIcon size={13} />}
                data-testid="studio-restore-defaults-btn"
              >
                {isResetting ? 'Restoring…' : 'Restore Default Settings'}
              </AdminButton>
            }
          >
            <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
              <div>
                <div className="vajra-form-label" style={{ marginBottom: '8px' }}>Brand & Surface Colors</div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 160px), 1fr))', gap: '12px' }}>
                  {[
                    { label: 'Primary Color', val: primaryColor, set: (v) => { setPrimaryColor(v); setHasUnpublishedChanges(true); }, testid: 'color-primary' },
                    { label: 'Secondary Color', val: secondaryColor, set: (v) => { setSecondaryColor(v); setHasUnpublishedChanges(true); }, testid: 'color-secondary' },
                    { label: 'Background', val: backgroundColor, set: (v) => { setBackgroundColor(v); setHasUnpublishedChanges(true); }, testid: 'color-bg' },
                    { label: 'Text Color', val: textColor, set: (v) => { setTextColor(v); setHasUnpublishedChanges(true); }, testid: 'color-text' },
                    { label: 'Button Color', val: buttonColor, set: (v) => { setButtonColor(v); setHasUnpublishedChanges(true); }, testid: 'color-button' },
                  ].map((c) => (
                    <div key={c.label} style={{ display: 'flex', alignItems: 'center', gap: '8px', padding: '8px 10px', borderRadius: '8px', border: '1px solid #D9E2DB', backgroundColor: '#FFFFFF' }}>
                      <input
                        type="color"
                        value={c.val}
                        onChange={(e) => c.set(e.target.value)}
                        data-testid={c.testid}
                        style={{ width: '32px', height: '32px', padding: 0, border: 'none', borderRadius: '6px', cursor: 'pointer', background: 'none' }}
                      />
                      <div>
                        <div style={{ fontSize: '13px', fontWeight: 700, color: '#26352D' }}>{c.label}</div>
                        <div style={{ fontSize: '12px', color: '#718078', fontFamily: 'monospace' }}>{c.val}</div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                {CURATED_PALETTES.map((p) => (
                  <button
                    key={p.name}
                    type="button"
                    onClick={() => {
                      setPrimaryColor(p.primary);
                      setSecondaryColor(p.secondary);
                      setBackgroundColor(p.bg);
                      setTextColor(p.text);
                      setButtonColor(p.button);
                      setCardSurfaceColor(p.surface || (p.bg === '#0E1117' ? '#181E29' : p.bg === '#0B132B' ? '#132144' : '#FFFFFF'));
                      if (p.border) setBorderColor(p.border);
                      setHasUnpublishedChanges(true);
                    }}
                    style={{
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: '6px',
                      padding: '6px 12px',
                      borderRadius: '8px',
                      border: '1px solid #D9E2DB',
                      backgroundColor: '#FFFFFF',
                      fontSize: '13.5px',
                      fontWeight: 500,
                      color: '#26352D',
                      cursor: 'pointer',
                    }}
                  >
                    <span style={{ width: '10px', height: '10px', borderRadius: '50%', backgroundColor: p.primary }} />
                    <span>{p.name}</span>
                  </button>
                ))}
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 260px), 1fr))', gap: '14px' }}>
                <div className="vajra-form-group">
                  <label className="vajra-form-label" htmlFor="studio-heading-font">Heading Font</label>
                  <select
                    id="studio-heading-font"
                    className="vajra-select"
                    value={headingFontKey}
                    onChange={(e) => { setHeadingFontKey(e.target.value); setHasUnpublishedChanges(true); }}
                  >
                    {(designOptions.fonts || []).map((f) => (
                      <option key={f.key} value={f.key}>{f.label}</option>
                    ))}
                  </select>
                </div>

                <div className="vajra-form-group">
                  <label className="vajra-form-label" htmlFor="studio-body-font">Body Font</label>
                  <select
                    id="studio-body-font"
                    className="vajra-select"
                    value={bodyFontKey}
                    onChange={(e) => { setBodyFontKey(e.target.value); setHasUnpublishedChanges(true); }}
                  >
                    {(designOptions.fonts || []).map((f) => (
                      <option key={f.key} value={f.key}>{f.label}</option>
                    ))}
                  </select>
                </div>

                <div className="vajra-form-group">
                  <label className="vajra-form-label" htmlFor="studio-header-style">Header Style</label>
                  <select
                    id="studio-header-style"
                    className="vajra-select"
                    value={headerStyle}
                    onChange={(e) => {
                      const v = e.target.value;
                      setHeaderStyle(v);
                      if (v === 'hero_banner' || v === 'split_showcase' || coverImageUrl) setShowCoverImage(true);
                      setHasUnpublishedChanges(true);
                    }}
                  >
                    {(designOptions.header_styles || []).map((h) => (
                      <option key={h.key} value={h.key}>{h.label}</option>
                    ))}
                  </select>
                </div>

                <div className="vajra-form-group">
                  <label className="vajra-form-label" htmlFor="studio-layout-variant">Layout Structure</label>
                  <select
                    id="studio-layout-variant"
                    className="vajra-select"
                    value={layoutVariant}
                    onChange={(e) => { setLayoutVariant(e.target.value); setHasUnpublishedChanges(true); }}
                  >
                    {(designOptions.layout_variants || []).map((l) => (
                      <option key={l.key} value={l.key}>{l.label}</option>
                    ))}
                  </select>
                </div>

                <div className="vajra-form-group">
                  <label className="vajra-form-label" htmlFor="studio-button-style">Button Style</label>
                  <select
                    id="studio-button-style"
                    className="vajra-select"
                    value={buttonStyle}
                    onChange={(e) => { setButtonStyle(e.target.value); setHasUnpublishedChanges(true); }}
                  >
                    {(designOptions.button_styles || []).map((b) => (
                      <option key={b.key} value={b.key}>{b.label}</option>
                    ))}
                  </select>
                </div>

                <div className="vajra-form-group">
                  <label className="vajra-form-label" htmlFor="studio-button-shape">Button Shape</label>
                  <select
                    id="studio-button-shape"
                    className="vajra-select"
                    value={buttonShape}
                    onChange={(e) => { setButtonShape(e.target.value); setHasUnpublishedChanges(true); }}
                  >
                    {(designOptions.button_shapes || []).map((s) => (
                      <option key={s.key} value={s.key}>{s.label}</option>
                    ))}
                  </select>
                </div>
              </div>
            </div>
          </AdminCard>

          {/* STEP 5: Google Review Destination, Language & Review Topics */}
          <AdminCard
            title="5. Google Review Destination, Language & Topics"
            subtitle="Configure client's official Google Review URL, default customer language, and highlight chips."
          >
            <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
              <div className="vajra-form-group">
                <label className="vajra-form-label" htmlFor="studio-default-language">
                  Default Customer Review Language
                </label>
                <select
                  id="studio-default-language"
                  data-testid="studio-default-language-select"
                  className="vajra-select"
                  value={defaultLanguage}
                  onChange={(e) => {
                    const v = e.target.value;
                    setDefaultLanguage(v);
                    if (v !== 'auto') setPreviewLanguage(v);
                    setHasUnpublishedChanges(true);
                  }}
                >
                  <option value="auto">Auto (Browser / Device Language)</option>
                  <option value="english">English</option>
                  <option value="hindi">Hindi (Romanized)</option>
                  <option value="gujarati">Gujarati (Romanized)</option>
                </select>
                <span className="vajra-form-hint">
                  Customers can also switch manually between English, Hindi, and Gujarati on the review page.
                </span>
              </div>
              <AdminInput
                label="Official Google Review URL / Place ID"
                id="setup-review-url"
                type="url"
                value={googleReviewUrl}
                onChange={(e) => {
                  setGoogleReviewUrl(e.target.value);
                  setUrlValidation({ tested: false, valid: false, message: '' });
                  setHasUnpublishedChanges(true);
                }}
                placeholder="https://search.google.com/local/writereview?placeid=ChIJ..."
              />

              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '8px' }}>
                <span style={{ fontSize: '13.5px', fontWeight: 600, color: urlValidation.tested ? (urlValidation.valid ? '#1D7A4D' : '#B42318') : '#718078' }}>
                  {urlValidation.tested ? urlValidation.message : 'Validate Google Review redirect link before publishing.'}
                </span>
                <div style={{ display: 'flex', gap: '8px' }}>
                  <AdminButton type="button" variant="outline" size="sm" onClick={() => setUrlValidation(validateUrl(googleReviewUrl))} disabled={!googleReviewUrl}>
                    Validate URL
                  </AdminButton>
                  <AdminButton type="button" variant="secondary" size="sm" onClick={() => googleReviewUrl && window.open(googleReviewUrl, '_blank', 'noopener,noreferrer')} disabled={!googleReviewUrl} icon={<ExternalLinkIcon size={13} />}>
                    Test Link
                  </AdminButton>
                </div>
              </div>

              <div style={{ borderTop: '1px solid #E3E8E3', paddingTop: '14px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px', flexWrap: 'wrap', gap: '8px' }}>
                  <span style={{ fontSize: '15px', fontWeight: 700, color: '#26352D' }}>Review Highlights & Aspects ({topics.length})</span>
                  <AdminButton type="button" variant="outline" size="sm" onClick={handleLoadCategoryDefaultTopics} icon={<ResetIcon size={13} />}>
                    Load Industry Defaults
                  </AdminButton>
                </div>

                <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', marginBottom: '12px' }}>
                  {topics.map((top, idx) => (
                    <span key={`${top.label}-${idx}`} className="vajra-aspect-tag selected">
                      <span>{top.icon} {top.label}</span>
                      <button
                        type="button"
                        className="vajra-aspect-remove-btn"
                        onClick={() => handleRemoveTopic(top.label)}
                        aria-label={`Remove topic ${top.label}`}
                      >
                        <CloseIcon size={12} />
                      </button>
                    </span>
                  ))}
                </div>

                <div className="admin-studio-topic-row">
                  <div style={{ flex: 1 }}>
                    <AdminInput
                      placeholder="Add custom highlight topic..."
                      value={newTopicInput}
                      onChange={(e) => setNewTopicInput(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter') {
                          e.preventDefault();
                          handleAddTopic();
                        }
                      }}
                    />
                  </div>
                  <AdminButton type="button" variant="secondary" onClick={handleAddTopic} disabled={!newTopicInput.trim()} icon={<PlusIcon size={14} />}>
                    Add Topic
                  </AdminButton>
                </div>
              </div>
            </div>
          </AdminCard>

          {/* SAVE DRAFT & PUBLISH BAR */}
          <div className="admin-studio-actions-bar">
            <span style={{ fontSize: '14px', color: '#475569' }}>
              Managing client: <strong>{businessName || businessId}</strong>
            </span>
            <div className="admin-studio-actions-bar-btns" style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
              <AdminButton
                type="button"
                variant="secondary"
                onClick={handleSaveDraft}
                disabled={isSavingDraft || isPublishing}
                icon={<SaveIcon size={15} />}
                data-testid="studio-save-draft-btn"
              >
                {isSavingDraft ? 'Saving Draft…' : 'Save Draft'}
              </AdminButton>
              <AdminButton
                type="button"
                variant="primary"
                onClick={handlePublishDesign}
                disabled={isPublishing || isSavingDraft}
                icon={<CheckIcon size={15} />}
                data-testid="studio-publish-btn"
              >
                {isPublishing ? 'Publishing…' : 'Publish Design'}
              </AdminButton>
            </div>
          </div>
        </div>

        {/* RIGHT COLUMN: Sticky Interactive Customer Preview */}
        <div className="admin-studio-preview-col">
          <AdminCard
            title="Live Customer Review Preview"
            subtitle="Interactive preview rendered directly by the production Review UI engine."
            actions={
              <div style={{ display: 'inline-flex', gap: '4px', backgroundColor: '#EEF2EF', padding: '3px', borderRadius: '8px' }}>
                <button
                  type="button"
                  data-testid="studio-preview-mobile-btn"
                  onClick={() => setPreviewViewport('mobile')}
                  style={{
                    border: 'none',
                    padding: '6px 12px',
                    borderRadius: '6px',
                    fontSize: '13px',
                    fontWeight: 700,
                    cursor: 'pointer',
                    backgroundColor: previewViewport === 'mobile' ? '#174D3A' : 'transparent',
                    color: previewViewport === 'mobile' ? '#FFFFFF' : '#26352D',
                  }}
                >
                  Mobile
                </button>
                <button
                  type="button"
                  data-testid="studio-preview-desktop-btn"
                  onClick={() => setPreviewViewport('desktop')}
                  style={{
                    border: 'none',
                    padding: '6px 12px',
                    borderRadius: '6px',
                    fontSize: '13px',
                    fontWeight: 700,
                    cursor: 'pointer',
                    backgroundColor: previewViewport === 'desktop' ? '#174D3A' : 'transparent',
                    color: previewViewport === 'desktop' ? '#FFFFFF' : '#26352D',
                  }}
                >
                  Desktop
                </button>
              </div>
            }
          >
            <div className="admin-studio-preview-stage">
              <div
                data-testid="studio-live-preview-frame"
                data-viewport={previewViewport}
                className="admin-studio-preview-frame"
                style={{
                  width: previewViewport === 'mobile' ? 'min(100%, 375px)' : '100%',
                  maxWidth: previewViewport === 'mobile' ? '375px' : '100%',
                  borderRadius: previewViewport === 'mobile' ? '24px' : '12px',
                  border: previewViewport === 'mobile' ? '8px solid #1E293B' : '1px solid #CBD5E1',
                  overflow: 'hidden',
                  boxShadow: '0 14px 32px rgba(15, 23, 42, 0.16)',
                  backgroundColor: backgroundColor,
                }}
              >
                <TemplateRenderer
                  templateData={previewTemplateData}
                  journeyState={previewJourneyState}
                  previewViewport={previewViewport}
                />
              </div>
            </div>
          </AdminCard>
        </div>
      </div>
    </div>
  );
}

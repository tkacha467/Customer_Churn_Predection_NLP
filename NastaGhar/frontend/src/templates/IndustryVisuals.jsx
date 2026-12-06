import React from 'react';

/**
 * Industry-authentic vector emblems and hero visual backdrops for all 15+ categories.
 * Uses business primary & secondary brand colors dynamically.
 */
export function IndustryEmblemSvg({ categorySlug = 'restaurant', primaryColor = '#1B4332', secondaryColor = '#C5A059', size = 28 }) {
  const c1 = primaryColor || '#1B4332';
  const c2 = secondaryColor || '#C5A059';
  const slug = String(categorySlug || 'restaurant').toLowerCase();

  const props = { width: size, height: size, viewBox: '0 0 32 32', fill: 'none', 'aria-hidden': 'true' };

  if (slug.includes('cafe') || slug.includes('coffee')) {
    return (
      <svg {...props}>
        <path d="M6 14h14v7a6 6 0 0 1-6 6h-2a6 6 0 0 1-6-6v-7z" stroke={c1} strokeWidth="2.2" />
        <path d="M20 16h2.5a3 3 0 0 1 0 6H20" stroke={c2} strokeWidth="2.2" />
        <path d="M10 9c0-2 1.5-2.5 1.5-4.5M15 9c0-2 1.5-2.5 1.5-4.5" stroke={c2} strokeWidth="2" strokeLinecap="round" />
      </svg>
    );
  }
  if (slug.includes('barber')) {
    return (
      <svg {...props}>
        <circle cx="10" cy="23" r="3" stroke={c1} strokeWidth="2" />
        <circle cx="22" cy="23" r="3" stroke={c1} strokeWidth="2" />
        <path d="M12.2 20.8L22 6M19.8 20.8L10 6" stroke={c2} strokeWidth="2.2" strokeLinecap="round" />
      </svg>
    );
  }
  if (slug.includes('gym') || slug.includes('fitness')) {
    return (
      <svg {...props}>
        <path d="M7 12v8M25 12v8M4 14v4M28 14v4M7 16h18" stroke={c1} strokeWidth="2.4" strokeLinecap="round" />
        <circle cx="16" cy="16" r="2.2" fill={c2} />
      </svg>
    );
  }
  if (slug.includes('mall') || slug.includes('shopping')) {
    return (
      <svg {...props}>
        <path d="M5 27V11l11-6 11 6v16H5z" stroke={c1} strokeWidth="2.2" strokeLinejoin="round" />
        <path d="M12 27v-7h8v7" stroke={c2} strokeWidth="2.2" />
        <path d="M10 14h2M15 14h2M20 14h2" stroke={c2} strokeWidth="2" strokeLinecap="round" />
      </svg>
    );
  }
  if (slug.includes('clothing')) {
    return (
      <svg {...props}>
        <path d="M16 7a2.5 2.5 0 0 1 2.5 2.5c0 1.4-2.5 2-2.5 3.5l10 6.5a1.5 1.5 0 0 1-.8 2.7H6.8a1.5 1.5 0 0 1-.8-2.7L16 13" stroke={c1} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
        <path d="M11 22h10" stroke={c2} strokeWidth="2" strokeLinecap="round" />
      </svg>
    );
  }
  if (slug.includes('shoe')) {
    return (
      <svg {...props}>
        <path d="M5 22h22v3H5v-3z" fill={c2} opacity="0.3" />
        <path d="M6 22v-7l5-3 4 4c3 1.5 7 1.5 10 3 1.2.6 2 1.6 2 3H6z" stroke={c1} strokeWidth="2.2" strokeLinejoin="round" />
        <path d="M13 15l2-2" stroke={c2} strokeWidth="2" strokeLinecap="round" />
      </svg>
    );
  }
  if (slug.includes('dental')) {
    return (
      <svg {...props}>
        <path d="M10 7c-3 0-4.5 2.5-4.5 5.5 0 3.5 1.8 6.5 2.5 11.5.3 2 2.2 2 2.8 0l1.8-6a1.5 1.5 0 0 1 2.8 0l1.8 6c.6 2 2.5 2 2.8 0 .7-5 2.5-8 2.5-11.5C22.5 9.5 21 7 18 7c-1.8 0-3 .8-4 .8s-2.2-.8-4-.8z" stroke={c1} strokeWidth="2.1" strokeLinejoin="round" />
        <path d="M24 5l1 2 2 1-2 1-1 2-1-2-2-1 2-1 1-2z" fill={c2} />
      </svg>
    );
  }
  if (slug.includes('salon') || slug.includes('spa')) {
    return (
      <svg {...props}>
        <path d="M16 6c3.5 4.5 3.5 9.5 0 14-3.5-4.5-3.5-9.5 0-14z" stroke={c1} strokeWidth="2" />
        <path d="M16 20c4.5-1.5 8-5.5 8.5-10-4.5 1-8 4.5-8.5 10zM16 20c-4.5-1.5-8-5.5-8.5-10 4.5 1 8 4.5 8.5 10z" stroke={c2} strokeWidth="2" />
        <path d="M8 25h16" stroke={c1} strokeWidth="2" strokeLinecap="round" />
      </svg>
    );
  }
  if (slug.includes('hotel')) {
    return (
      <svg {...props}>
        <path d="M5 26V8a2 2 0 0 1 2-2h18a2 2 0 0 1 2 2v18" stroke={c1} strokeWidth="2.2" />
        <path d="M3 26h26M12 26v-5h8v5" stroke={c2} strokeWidth="2.2" strokeLinecap="round" />
        <path d="M10 11h2M15 11h2M20 11h2M10 15h2M15 15h2M20 15h2" stroke={c1} strokeWidth="2" strokeLinecap="round" />
      </svg>
    );
  }
  if (slug.includes('hospital') || slug.includes('clinic')) {
    return (
      <svg {...props}>
        <rect x="6" y="6" width="20" height="20" rx="4" stroke={c1} strokeWidth="2.2" />
        <path d="M16 11v10M11 16h10" stroke={c2} strokeWidth="2.5" strokeLinecap="round" />
      </svg>
    );
  }
  if (slug.includes('auto') || slug.includes('car')) {
    return (
      <svg {...props}>
        <path d="M5 19l2.5-6.5A2 2 0 0 1 9.4 11h13.2a2 2 0 0 1 1.9 1.5L27 19v5h-3v-2H8v2H5v-5z" stroke={c1} strokeWidth="2.1" strokeLinejoin="round" />
        <circle cx="9.5" cy="18.5" r="1.5" fill={c2} />
        <circle cx="22.5" cy="18.5" r="1.5" fill={c2} />
      </svg>
    );
  }
  if (slug.includes('coaching') || slug.includes('education')) {
    return (
      <svg {...props}>
        <path d="M4 13l12-6 12 6-12 6-12-6z" stroke={c1} strokeWidth="2.2" strokeLinejoin="round" />
        <path d="M9 16v6c0 2 3.1 3.5 7 3.5s7-1.5 7-3.5v-6" stroke={c2} strokeWidth="2.1" />
      </svg>
    );
  }
  if (slug.includes('electronic') || slug.includes('tech')) {
    return (
      <svg {...props}>
        <rect x="8" y="4" width="16" height="24" rx="3" stroke={c1} strokeWidth="2.2" />
        <circle cx="16" cy="23" r="1.3" fill={c2} />
        <path d="M13 8h6" stroke={c2} strokeWidth="2" strokeLinecap="round" />
      </svg>
    );
  }
  if (slug.includes('grocery') || slug.includes('market')) {
    return (
      <svg {...props}>
        <path d="M4 7h3l2.6 12h13.4l2.5-8H9" stroke={c1} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
        <circle cx="11.5" cy="24" r="2" fill={c2} />
        <circle cx="21.5" cy="24" r="2" fill={c2} />
      </svg>
    );
  }
  // Default: Restaurant culinary cloche
  return (
    <svg {...props}>
      <path d="M5 21h22M7 21a9 9 0 0 1 18 0" stroke={c1} strokeWidth="2.2" strokeLinecap="round" />
      <circle cx="16" cy="10" r="2" fill={c2} />
      <path d="M4 24h24" stroke={c2} strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

export function TraditionalOrnamentDivider({ primaryColor = '#9A3412', secondaryColor = '#C26D2D' }) {
  return (
    <div aria-hidden="true" style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '10px', margin: '8px auto 4px', width: '100%', maxWidth: '210px' }}>
      <span style={{ flex: 1, height: '1px', background: `linear-gradient(90deg, transparent, ${secondaryColor}88)` }} />
      <svg width="20" height="14" viewBox="0 0 20 14" fill="none">
        <path d="M10 1L13.5 7L10 13L6.5 7L10 1Z" stroke={primaryColor} strokeWidth="1.4" fill={`${secondaryColor}33`} />
        <circle cx="3" cy="7" r="1.3" fill={secondaryColor} />
        <circle cx="17" cy="7" r="1.3" fill={secondaryColor} />
      </svg>
      <span style={{ flex: 1, height: '1px', background: `linear-gradient(270deg, transparent, ${secondaryColor}88)` }} />
    </div>
  );
}

export function IndustryCoverBackdrop({
  categorySlug = 'restaurant',
  primaryColor = '#EA580C',
  secondaryColor = '#F59E0B',
  darkMode = false,
  designDirection = 'classic',
}) {
  const c1 = primaryColor || '#EA580C';
  const c2 = secondaryColor || '#F59E0B';
  const dir = String(designDirection || 'classic').toLowerCase();
  const isFood = String(categorySlug || 'restaurant').toLowerCase().includes('restaurant');

  if (isFood && dir === 'minimal') {
    // Traditional warm culinary platter showcase artwork (100% original SVG)
    return (
      <div
        aria-hidden="true"
        style={{
          position: 'relative',
          width: '100%',
          height: '100%',
          overflow: 'hidden',
          background: `radial-gradient(circle at 50% 45%, #FFF4DB 0%, #F2D7AE 62%, #D49A60 100%)`,
        }}
      >
        <svg width="100%" height="100%" viewBox="0 0 800 440" preserveAspectRatio="xMidYMid slice" style={{ display: 'block' }}>
          <defs>
            <radialGradient id="vtPlateGlow" cx="50%" cy="52%" r="48%">
              <stop offset="0%" stopColor="#FFFDF9" />
              <stop offset="70%" stopColor="#F5E1C0" />
              <stop offset="100%" stopColor="#C98746" stopOpacity="0.65" />
            </radialGradient>
            <radialGradient id="vtCurry" cx="45%" cy="42%" r="55%">
              <stop offset="0%" stopColor="#F59E0B" />
              <stop offset="65%" stopColor="#C2410C" />
              <stop offset="100%" stopColor="#7C2D12" />
            </radialGradient>
          </defs>
          <ellipse cx="400" cy="240" rx="255" ry="135" fill="#9A3412" opacity="0.14" />
          <ellipse cx="400" cy="224" rx="236" ry="126" fill="url(#vtPlateGlow)" stroke="#C26D2D" strokeWidth="3" />
          <ellipse cx="400" cy="224" rx="194" ry="98" fill="none" stroke="#9A3412" strokeWidth="1.2" strokeDasharray="6 6" opacity="0.45" />
          {/* Warm artisan flatbread & spice bowls composition */}
          <ellipse cx="330" cy="220" rx="74" ry="52" fill="#E8B86B" stroke="#B45309" strokeWidth="2" />
          <circle cx="315" cy="212" r="10" fill="#9A3412" opacity="0.42" />
          <circle cx="348" cy="228" r="14" fill="#9A3412" opacity="0.32" />
          <circle cx="332" cy="198" r="8" fill="#78350F" opacity="0.35" />
          <circle cx="465" cy="205" r="56" fill="#FFFBF2" stroke="#B45309" strokeWidth="2.5" />
          <circle cx="465" cy="205" r="44" fill="url(#vtCurry)" />
          <path d="M448 198 Q465 186 482 198" stroke="#FDE68A" strokeWidth="3" strokeLinecap="round" fill="none" opacity="0.8" />
          <circle cx="435" cy="262" r="32" fill="#FFFBF2" stroke="#B45309" strokeWidth="2" />
          <circle cx="435" cy="262" r="24" fill="#15803D" opacity="0.85" />
          {/* Gentle aromatic steam */}
          <path d="M385 112 C372 88 398 72 385 48" stroke="#9A3412" strokeWidth="2.4" strokeLinecap="round" fill="none" opacity="0.28" />
          <path d="M432 104 C418 82 444 64 432 42" stroke="#C26D2D" strokeWidth="2.4" strokeLinecap="round" fill="none" opacity="0.28" />
        </svg>
      </div>
    );
  }

  if (isFood && dir === 'modern') {
    // Modern & Bold warm architectural chandelier & dining table lighting (100% original SVG)
    return (
      <div
        aria-hidden="true"
        style={{
          position: 'relative',
          width: '100%',
          height: '100%',
          overflow: 'hidden',
          background: `radial-gradient(ellipse at 50% 20%, rgba(212, 175, 55, 0.24) 0%, transparent 56%), linear-gradient(180deg, #16110B 0%, #090A0E 100%)`,
        }}
      >
        <svg width="100%" height="100%" viewBox="0 0 800 440" preserveAspectRatio="xMidYMid slice" style={{ display: 'block' }}>
          <defs>
            <radialGradient id="vtPendant" cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#FDE68A" />
              <stop offset="45%" stopColor="#F59E0B" stopOpacity="0.65" />
              <stop offset="100%" stopColor="#F59E0B" stopOpacity="0" />
            </radialGradient>
          </defs>
          {/* Pendant lights */}
          {[210, 400, 590].map((cx, i) => (
            <g key={cx}>
              <line x1={cx} y1="0" x2={cx} y2={i === 1 ? 82 : 108} stroke="#D4AF37" strokeWidth="2" opacity="0.55" />
              <circle cx={cx} cy={i === 1 ? 94 : 118} r="58" fill="url(#vtPendant)" opacity="0.7" />
              <path d={`M${cx - 22} ${i === 1 ? 86 : 110} L${cx + 22} ${i === 1 ? 86 : 110} L${cx + 12} ${i === 1 ? 74 : 98} L${cx - 12} ${i === 1 ? 74 : 98} Z`} fill="#272017" stroke="#D4AF37" strokeWidth="1.5" />
            </g>
          ))}
          {/* Subtle architectural dining table reflection */}
          <path d="M120 420 L250 280 L550 280 L680 420 Z" fill="#18120C" opacity="0.88" />
          <ellipse cx="400" cy="316" rx="145" ry="26" fill="none" stroke="#D4AF37" strokeWidth="1" opacity="0.32" />
          <circle cx="310" cy="312" r="24" fill="#1F1811" stroke="#F59E0B" strokeWidth="1.2" opacity="0.75" />
          <circle cx="490" cy="312" r="24" fill="#1F1811" stroke="#F59E0B" strokeWidth="1.2" opacity="0.75" />
        </svg>
      </div>
    );
  }

  // Premium Dining / Default Atmospheric Hospitality Scene (100% original SVG)
  return (
    <div
      aria-hidden="true"
      style={{
        position: 'relative',
        width: '100%',
        height: '100%',
        overflow: 'hidden',
        background: darkMode
          ? `radial-gradient(circle at 28% 28%, ${c1}58 0%, transparent 56%), radial-gradient(circle at 76% 42%, ${c2}44 0%, transparent 52%), linear-gradient(180deg, #1E1109 0%, #0D0704 100%)`
          : `radial-gradient(circle at 20% 22%, ${c2}52 0%, transparent 54%), radial-gradient(circle at 82% 74%, ${c1}42 0%, transparent 58%), linear-gradient(150deg, #5C2D16 0%, #9A3412 50%, #C26D2D 100%)`,
      }}
    >
      <svg
        width="100%"
        height="100%"
        viewBox="0 0 800 440"
        preserveAspectRatio="xMidYMid slice"
        style={{ position: 'absolute', inset: 0, opacity: darkMode ? 0.45 : 0.28 }}
      >
        <defs>
          <radialGradient id="vtGlowWarm" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor={c2} stopOpacity="0.9" />
            <stop offset="100%" stopColor={c2} stopOpacity="0" />
          </radialGradient>
        </defs>
        <circle cx="190" cy="120" r="145" fill="url(#vtGlowWarm)" opacity="0.45" />
        <circle cx="610" cy="145" r="165" fill="url(#vtGlowWarm)" opacity="0.35" />
        <circle cx="400" cy="215" r="95" fill={c1} opacity="0.22" />
        <ellipse cx="400" cy="298" rx="220" ry="62" fill="none" stroke={c2} strokeWidth="1.5" opacity="0.35" />
        <path d="M0 320 Q220 240 440 300 T800 265 L800 440 L0 440 Z" fill={darkMode ? '#0D0704' : '#FAF3E6'} opacity="0.65" />
      </svg>
    </div>
  );
}

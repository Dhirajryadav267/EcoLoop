/** Hand-drawn SVG illustrations (no external images; respects the CSP). */

export function FoodIllustration({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 240 160" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="fi-bg" x1="0" x2="1" y1="0" y2="1"><stop offset="0" stopColor="#ecf3e4" /><stop offset="1" stopColor="#d9f99d" /></linearGradient>
        <linearGradient id="fi-bowl" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor="#ffffff" /><stop offset="1" stopColor="#e4e0d5" /></linearGradient>
      </defs>
      <rect width="240" height="160" fill="url(#fi-bg)" />
      <circle cx="200" cy="30" r="40" fill="#bef264" opacity=".45" />
      <ellipse cx="120" cy="128" rx="78" ry="10" fill="#14532d" opacity=".12" />
      {/* rice / food */}
      <ellipse cx="120" cy="86" rx="62" ry="22" fill="#f4c96b" />
      <circle cx="98" cy="80" r="5" fill="#d97706" /><circle cx="132" cy="76" r="4" fill="#65a30d" />
      <circle cx="146" cy="88" r="5" fill="#dc2626" opacity=".75" /><circle cx="112" cy="92" r="4" fill="#65a30d" />
      <circle cx="124" cy="84" r="3" fill="#92400e" /><circle cx="86" cy="90" r="3" fill="#92400e" />
      {/* bowl */}
      <path d="M52 90 Q120 150 188 90 Z" fill="url(#fi-bowl)" stroke="#14532d" strokeWidth="3" strokeLinejoin="round" />
      <path d="M70 104 Q120 132 170 104" fill="none" stroke="#bef264" strokeWidth="4" strokeLinecap="round" />
      {/* steam */}
      <path d="M100 56 q-8 -10 0 -20 q8 -10 0 -20" fill="none" stroke="#14532d" strokeWidth="3" strokeLinecap="round" opacity=".35" />
      <path d="M128 52 q-8 -10 0 -20 q8 -10 0 -20" fill="none" stroke="#14532d" strokeWidth="3" strokeLinecap="round" opacity=".35" />
      {/* bread */}
      <g transform="translate(176 96) rotate(-12)">
        <rect x="-16" y="-10" width="36" height="24" rx="10" fill="#d97706" />
        <path d="M-8 -6 l4 14 M2 -8 l4 14 M12 -6 l3 12" stroke="#fde68a" strokeWidth="2.5" strokeLinecap="round" />
      </g>
    </svg>
  );
}

export function EwasteIllustration({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 240 160" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="ei-bg" x1="0" x2="1" y1="0" y2="1"><stop offset="0" stopColor="#fff7ed" /><stop offset="1" stopColor="#fed7aa" /></linearGradient>
      </defs>
      <rect width="240" height="160" fill="url(#ei-bg)" />
      <circle cx="36" cy="28" r="38" fill="#fdba74" opacity=".4" />
      <ellipse cx="120" cy="134" rx="86" ry="9" fill="#7c2d12" opacity=".12" />
      {/* laptop */}
      <rect x="62" y="44" width="98" height="64" rx="6" fill="#1f2421" />
      <rect x="68" y="50" width="86" height="52" rx="3" fill="#14532d" />
      <path d="M100 66 a10 10 0 1 0 14 -2" fill="none" stroke="#bef264" strokeWidth="4" strokeLinecap="round" />
      <path d="M116 60 l-1 7 -6 -1" fill="none" stroke="#bef264" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M50 110 h122 l-8 12 h-106 z" fill="#4b5563" />
      {/* phone */}
      <g transform="translate(178 58) rotate(10)">
        <rect x="-14" y="-26" width="30" height="56" rx="6" fill="#1f2421" />
        <rect x="-10" y="-20" width="22" height="40" rx="2" fill="#f47230" opacity=".85" />
      </g>
      {/* battery */}
      <g transform="translate(40 96)">
        <rect x="0" y="0" width="16" height="28" rx="3" fill="#65a30d" />
        <rect x="5" y="-4" width="6" height="5" rx="1" fill="#65a30d" />
        <path d="M9 6 l-4 8 h5 l-3 8" fill="none" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      </g>
      {/* cable */}
      <path d="M172 120 q20 -2 26 -18 q4 -12 16 -10" fill="none" stroke="#1f2421" strokeWidth="3" strokeLinecap="round" />
    </svg>
  );
}

export function MapIllustration({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 320 200" className={className} aria-hidden="true">
      <rect width="320" height="200" fill="#eef2ea" />
      <path d="M0 140 Q80 120 140 150 T320 130 V200 H0 Z" fill="#cfe3c4" />
      <path d="M0 40 L320 70" stroke="#ffffff" strokeWidth="10" />
      <path d="M90 0 L130 200" stroke="#ffffff" strokeWidth="10" />
      <path d="M210 0 L240 200" stroke="#ffffff" strokeWidth="7" />
      <path d="M0 110 L320 95" stroke="#ffffff" strokeWidth="6" />
      <rect x="150" y="10" width="40" height="30" rx="4" fill="#dfe6d8" />
      <rect x="20" y="60" width="50" height="34" rx="4" fill="#dfe6d8" />
      <rect x="250" y="110" width="50" height="30" rx="4" fill="#dfe6d8" />
      <circle cx="170" cy="100" r="34" fill="#1f6b3a" opacity=".12" stroke="#1f6b3a" strokeWidth="2" />
      {[[60, 120, "#1f6b3a"], [190, 60, "#257de0"], [262, 150, "#f47230"], [118, 82, "#8b5cf6"]].map(([x, y, c]) => (
        <g key={`${x}`} transform={`translate(${x} ${y})`}>
          <path d="M0 0 C-12 -14 -12 -30 0 -30 C12 -30 12 -14 0 0 Z" fill={c as string} stroke="#fff" strokeWidth="2.5" />
          <circle cx="0" cy="-19" r="4.5" fill="#fff" />
        </g>
      ))}
      <circle cx="170" cy="100" r="6" fill="#14532d" stroke="#fff" strokeWidth="3" />
    </svg>
  );
}

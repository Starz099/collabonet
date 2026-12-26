// The Collabonet wordmark: six-spoke glyph plus the name, per the design reference.
export const BrandGlyph = ({ size = 24, className }) => (
  <svg viewBox="0 0 24 24" width={size} height={size} className={className} aria-hidden="true" fill="currentColor">
    {[0, 60, 120].map((deg) => (
      <rect key={deg} x="10.9" y="1.6" width="2.2" height="20.8" rx="1.1" transform={`rotate(${deg} 12 12)`} />
    ))}
    <circle cx="12" cy="12" r="4.1" />
  </svg>
);

export const Brandmark = ({ className }) => (
  <span className={className}>
    <BrandGlyph size={26} className="shrink-0 text-ink" />
    <span className="text-[19px] font-semibold tracking-tight text-ink">Collabonet</span>
  </span>
);

export default Brandmark;

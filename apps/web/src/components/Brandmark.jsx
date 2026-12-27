import logoUrl from "../assets/collabonet-logo.png";
import markUrl from "../assets/collabonet-mark.png";

// The supplied Collabonet logo, cropped from its white canvas and made transparent.
export const BrandGlyph = ({ size = 24, className }) => (
  <img src={markUrl} width={size} height={size} className={className} alt="" aria-hidden="true" />
);

export const Brandmark = ({ className }) => (
  <span className={className}>
    <img src={logoUrl} className="h-8 w-auto" alt="Collabonet" />
  </span>
);

export default Brandmark;

// A blurred fade along the bottom edge of a pinned (sticky) bar. Place it as a child of the bar. It appears once the
// page has scrolled, so content softens as it slides up under the bar, and stays hidden at the top of the page.
// side="top" puts the fade on the top edge of the scroll area instead. Mount it in a sticky h-0 wrapper that is not
// itself inside a blurred element, because a blur nested in another blur has nothing behind it to soften.
import { useEffect, useRef, useState } from "react";

function scrollParent(node) {
  for (let n = node?.parentElement; n; n = n.parentElement) {
    const o = getComputedStyle(n).overflowY;
    if (o === "auto" || o === "scroll") return n;
  }
  return null;
}

export default function PinnedBlur({ height = 22, side = "bottom" }) {
  const ref = useRef(null);
  const [on, setOn] = useState(false);
  useEffect(() => {
    const sc = scrollParent(ref.current);
    if (!sc) return undefined;
    const check = () => setOn(sc.scrollTop > 4);
    check();
    sc.addEventListener("scroll", check, { passive: true });
    return () => sc.removeEventListener("scroll", check);
  }, []);
  const mask = "linear-gradient(to bottom, black 0%, transparent 100%)";
  return (
    <div ref={ref} aria-hidden="true" data-pinned-blur
      className={`pointer-events-none absolute inset-x-0 transition-opacity duration-state-change ease-state-change ${side === "top" ? "top-0" : "top-full"}`}
      style={{ height, opacity: on ? 1 : 0, backdropFilter: "blur(6px)", WebkitBackdropFilter: "blur(6px)", maskImage: mask, WebkitMaskImage: mask }} />
  );
}

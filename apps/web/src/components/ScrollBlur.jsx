// A soft blur at the top and bottom edge of every vertical scroll area, shown only while there is more content in
// that direction. Scrollbars are hidden app-wide, so this is the cue that a list continues.
//
// One global layer, no change to any page: it finds scrollers by their Tailwind overflow class, draws two fixed,
// click-through strips per scroller and keeps them in step on scroll, resize and DOM changes. A scroller can opt out
// with data-scroll-blur="off". Strips hide while something else (a modal, a menu) covers the scroller.
import { useEffect } from "react";

const SELECTOR = '[class*="overflow-y-auto"], [class*="overflow-auto"], [class*="overflow-y-scroll"]';
const EDGE = 36; // strip height in px
const STRIP = [
  "position:fixed", "pointer-events:none", "left:0", "top:0", "opacity:0", "transition:opacity 160ms ease-out",
  "-webkit-backdrop-filter:blur(5px)", "backdrop-filter:blur(5px)",
].join(";");

function strip(side) {
  const el = document.createElement("div");
  el.setAttribute("aria-hidden", "true");
  el.style.cssText = STRIP;
  const dir = side === "top" ? "to bottom" : "to top";
  const mask = `linear-gradient(${dir}, black 0%, transparent 100%)`;
  el.style.webkitMaskImage = mask;
  el.style.maskImage = mask;
  document.body.appendChild(el);
  return el;
}

// Nearest ancestor (or self) that rounds the scroller's corners, so strips do not poke out of a rounded panel.
function radiusFor(el, rect) {
  for (let n = el, i = 0; n && i < 4; n = n.parentElement, i += 1) {
    const cs = getComputedStyle(n);
    if (cs.overflow !== "visible" || cs.overflowY !== "visible") {
      const r = n.getBoundingClientRect();
      if (Math.abs(r.bottom - rect.bottom) < 3 && parseFloat(cs.borderBottomLeftRadius) > 0) return cs.borderBottomLeftRadius;
    }
  }
  return "0px";
}

// z-index just above the scroller's own layer, so strips on a modal's list sit above the modal and not above a later one.
function zFor(el) {
  for (let n = el; n && n !== document.body; n = n.parentElement) {
    const cs = getComputedStyle(n);
    if (cs.position !== "static" && cs.zIndex !== "auto") return Number(cs.zIndex) + 1;
  }
  return 1;
}

export default function ScrollBlur() {
  useEffect(() => {
    if (typeof window === "undefined" || typeof document === "undefined") return undefined;
    const tracked = new Map(); // scroller -> { top, bottom }
    let frame = 0;
    let scanTimer = 0;

    const hide = (t) => { t.top.style.opacity = "0"; t.bottom.style.opacity = "0"; };

    const place = (el, t) => {
      const rect = el.getBoundingClientRect();
      const vw = window.innerWidth;
      const vh = window.innerHeight;
      const room = el.scrollHeight - el.clientHeight;
      if (el.dataset.scrollBlur === "off" || room < 4 || rect.width < 80 || rect.height < 60 || rect.bottom < 0 || rect.top > vh || rect.right < 0 || rect.left > vw) return hide(t);
      // Skip when something else covers the middle of the scroller.
      const hit = document.elementFromPoint(Math.min(Math.max(rect.left + rect.width / 2, 0), vw - 1), Math.min(Math.max(rect.top + rect.height / 2, 0), vh - 1));
      if (!hit || !(el === hit || el.contains(hit))) return hide(t);
      const z = zFor(el);
      const radius = radiusFor(el, rect);
      const left = Math.max(rect.left, 0);
      const width = Math.min(rect.right, vw) - left;
      const h = Math.min(EDGE, rect.height / 3);
      const top = Math.max(rect.top, 0);
      const bottom = Math.min(rect.bottom, vh);
      Object.assign(t.top.style, { left: `${left}px`, top: `${top}px`, width: `${width}px`, height: `${h}px`, zIndex: z, borderRadius: "0" });
      Object.assign(t.bottom.style, { left: `${left}px`, top: `${bottom - h}px`, width: `${width}px`, height: `${h}px`, zIndex: z, borderRadius: `0 0 ${radius} ${radius}` });
      t.top.style.opacity = el.scrollTop > 2 ? "1" : "0";
      t.bottom.style.opacity = room - el.scrollTop > 2 ? "1" : "0";
    };

    const update = () => { frame = 0; tracked.forEach((t, el) => { if (!el.isConnected) return; place(el, t); }); };
    const schedule = () => { if (!frame) frame = requestAnimationFrame(update); };

    const scan = () => {
      scanTimer = 0;
      const found = new Set(document.querySelectorAll(SELECTOR));
      tracked.forEach((t, el) => {
        if (found.has(el) && el.isConnected) return;
        t.top.remove(); t.bottom.remove(); tracked.delete(el);
      });
      found.forEach((el) => { if (!tracked.has(el)) tracked.set(el, { top: strip("top"), bottom: strip("bottom") }); });
      schedule();
    };
    const scheduleScan = () => { if (!scanTimer) scanTimer = window.setTimeout(scan, 150); };

    scan();
    const mo = new MutationObserver(scheduleScan);
    mo.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["class"] });
    document.addEventListener("scroll", schedule, { capture: true, passive: true });
    window.addEventListener("resize", schedule);
    const tick = window.setInterval(schedule, 600); // layout shifts and transitions that fire no event
    return () => {
      mo.disconnect();
      document.removeEventListener("scroll", schedule, { capture: true });
      window.removeEventListener("resize", schedule);
      window.clearInterval(tick);
      if (frame) cancelAnimationFrame(frame);
      if (scanTimer) clearTimeout(scanTimer);
      tracked.forEach((t) => { t.top.remove(); t.bottom.remove(); });
      tracked.clear();
    };
  }, []);
  return null;
}

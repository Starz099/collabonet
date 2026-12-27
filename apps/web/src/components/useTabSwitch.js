import { useLayoutEffect, useRef } from "react";

// Fades in whatever follows the tab row when `value` changes. Attach the returned ref to the row.
export function useTabSwitch(value) {
  const ref = useRef(null);
  const previous = useRef(value);
  useLayoutEffect(() => {
    if (previous.current === value) return undefined;
    previous.current = value;
    let row = ref.current;
    while (row && !row.nextElementSibling && row.parentElement?.tagName !== "MAIN") row = row.parentElement;
    if (!row?.parentElement) return undefined;
    const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const fade = (el) => {
      el.dataset.tabFaded = ""; // one fade for the whole block: index.css turns off the row cascade inside
      el.animate?.([{ opacity: 0, translate: still ? "0 0" : "0 10px" }, { opacity: 1, translate: "0 0" }],
        { duration: 500, easing: "cubic-bezier(.4,0,.2,1)", fill: "backwards" });
    };
    for (let el = row.nextElementSibling; el; el = el.nextElementSibling) fade(el);
    // Content that arrives after loading (skeleton, then data) fades too.
    const late = new MutationObserver((changes) => changes.forEach((c) => c.addedNodes.forEach((n) => { if (n.nodeType === 1) fade(n); })));
    late.observe(row.parentElement, { childList: true });
    const stop = setTimeout(() => late.disconnect(), 3000);
    return () => { clearTimeout(stop); late.disconnect(); };
  }, [value]);
  return ref;
}

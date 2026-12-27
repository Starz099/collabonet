// Replaces the browser's native `title` tooltip everywhere with a black, rounded pill.
// On hover/focus the title is moved to data-tip (this suppresses the native tooltip) and restored on leave.
// The pill is placed beside the element, not under the cursor.
const GAP = 8;
let tip = null;
let current = null;

function ensureTip() {
  if (tip) return tip;
  tip = document.createElement("div");
  tip.setAttribute("role", "tooltip");
  tip.className = "type-label-sm pointer-events-none fixed left-0 top-0 z-[1000] hidden w-max max-w-[min(20rem,calc(100vw-16px))] rounded-full bg-primary px-3 py-1 text-center text-on-primary shadow-card-hover";
  document.body.appendChild(tip);
  return tip;
}

function place(el) {
  const t = ensureTip();
  const r = el.getBoundingClientRect();
  const w = t.offsetWidth, h = t.offsetHeight;
  let x = r.left + r.width / 2 - w / 2;
  x = Math.max(8, Math.min(x, window.innerWidth - w - 8));
  let y = r.bottom + GAP;
  if (y + h > window.innerHeight - 8) y = Math.max(8, r.top - h - GAP);
  t.style.transform = `translate(${Math.round(x)}px, ${Math.round(y)}px)`;
}

function show(el) {
  const text = el.getAttribute("title");
  if (!text || !text.trim()) return;
  hide();
  el.setAttribute("data-tip", text);
  if (!el.hasAttribute("aria-label") && !el.textContent.trim()) el.setAttribute("aria-label", text);
  el.removeAttribute("title");
  current = el;
  const t = ensureTip();
  t.textContent = text;
  t.classList.remove("hidden");
  place(el);
}

function hide() {
  if (current) {
    const text = current.getAttribute("data-tip");
    if (text != null && current.isConnected && !current.hasAttribute("title")) current.setAttribute("title", text);
    current.removeAttribute("data-tip");
    current = null;
  }
  tip?.classList.add("hidden");
}

export function installTooltips() {
  const target = (e) => (e.target instanceof Element ? e.target.closest("[title]") : null);
  document.addEventListener("pointerover", (e) => {
    if (e.pointerType === "touch") return;
    const el = target(e);
    if (el && el !== current) show(el);
  });
  document.addEventListener("pointerout", (e) => {
    if (current && !current.contains(e.relatedTarget)) hide();
  });
  document.addEventListener("focusin", (e) => { const el = target(e); if (el) show(el); });
  document.addEventListener("focusout", hide);
  document.addEventListener("pointerdown", hide);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") hide(); });
  window.addEventListener("scroll", hide, true);
}

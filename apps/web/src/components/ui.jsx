import { Children, Fragment, isValidElement, useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { motion, AnimatePresence, MotionConfig } from "motion/react";
import { useTabSwitch } from "./useTabSwitch.js";
import { Fingerprint, Lock, X, Check, ChevronDown } from "lucide-react";
import { cn } from "../lib/cn.js";
import { BlurFade } from "./magicui/blur-fade.jsx";
import { ShellTitle, ShellHeading } from "./ShellTitle.jsx";

export function Button({ variant = "primary", size = "md", className, disabled, title, ...p }) {
  const v = {
    primary: "shine bg-primary text-on-primary border-primary hover:bg-primary-container",
    accent: "shine bg-primary text-on-primary border-primary hover:bg-primary-container",
    // Lime attention fill. Dark text keeps it readable; never invert this to white text.
    highlight: "bg-accent-lime text-on-accent-lime border-accent-lime hover:bg-highlight-strong",
    secondary: "bg-surface-container-lowest text-on-surface border-card-border hover:bg-surface-container-low",
    ghost: "bg-transparent text-on-surface-variant border-transparent hover:bg-surface-container-low hover:text-on-surface",
    danger: "bg-surface-container-lowest text-bad border-card-border hover:bg-unread-container",
  }[variant];
  const z = { sm: "h-8 px-3 type-label-md", md: "h-9 px-4 type-label-lg", lg: "h-11 px-6 type-title-md" }[size];
  return (
    <button
      title={title}
      disabled={disabled}
      className={cn("press inline-flex shrink-0 items-center justify-center gap-2 rounded-full border whitespace-nowrap transition-colors duration-state-change ease-state-change focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/25 disabled:cursor-not-allowed disabled:opacity-45", v, z, className)}
      {...p}
    />
  );
}

const TONES = {
  ok: "bg-secondary-container text-on-secondary-container border-secondary-container",
  warn: "bg-amber-50 text-warn border-amber-200",
  bad: "bg-unread-container text-on-unread-container border-unread-container",
  info: "bg-info-container text-on-info-container border-info-container",
  muted: "bg-surface-container text-on-surface-variant border-card-border",
  accent: "bg-periwinkle-container text-on-periwinkle-container border-periwinkle-container",
  highlight: "bg-accent-lime text-on-accent-lime border-accent-lime",
  hero: "bg-surface-container-lowest text-on-surface border-transparent",
};
export function Chip({ tone = "muted", className, children }) {
  return <span className={cn("type-label-sm inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 whitespace-nowrap", TONES[tone], className)}>{children}</span>;
}

export const Card = ({ className, children, ...p }) => (
  <div className={cn("rounded-xl border border-card-border bg-card", className)} {...p}>{children}</div>
);
export const CardHead = ({ title, action, sub }) => (
  <div className="flex items-start justify-between gap-3 border-b border-card-border px-gutter-xl py-gutter-lg">
    <div>
      <h3 className="type-title-lg text-on-surface">{title}</h3>
      {sub && <p className="type-body-sm mt-0.5 text-on-surface-variant">{sub}</p>}
    </div>
    {action}
  </div>
);

// Page heading. The title (and back link) go into the shell's top row, next to
// the branch chip and bell; the sub-line and actions stay in the page.
export function PageHeader({ title, sub, actions, back }) {
  return (
    <>
      <ShellTitle>
        {back}
        <ShellHeading>{title}</ShellHeading>
      </ShellTitle>
      {(sub || actions) && (
        <BlurFade>
          <div className="mb-gutter-xl flex flex-wrap items-center justify-between gap-gutter-md">
            {sub ? <p className="type-body-md min-w-0 max-w-2xl text-on-surface-variant">{sub}</p> : <span />}
            {actions && <div className="flex flex-wrap items-center gap-gutter-sm">{actions}</div>}
          </div>
        </BlurFade>
      )}
    </>
  );
}

// Segmented pill tabs from the reference: a rounded track, the active tab as a
// dark pill, counts as small badges, and a hairline under the row.
export function Tabs({ tabs, value, onChange, className, children, size = "md" }) {
  const pillId = useId();
  const rowRef = useTabSwitch(value);
  return (
    <div ref={rowRef} className={cn("mb-gutter-lg flex flex-wrap items-center justify-between gap-gutter-md border-b border-card-border pb-gutter-md", className)}>
      <div role="tablist" className="inline-flex max-w-full items-center gap-1 overflow-x-auto rounded-full border border-card-border bg-surface-container-low p-1">
        {tabs.map((t) => {
          const on = value === t.key;
          return (
            <button
              key={t.key}
              type="button"
              role="tab"
              aria-selected={on}
              disabled={t.disabled}
              onClick={() => onChange(t.key)}
              className={cn(size === "sm" ? "type-label-md gap-1.5 px-gutter-md py-1" : "type-label-lg gap-gutter-sm px-gutter-lg py-1.5", "relative isolate inline-flex shrink-0 items-center rounded-full whitespace-nowrap transition-colors duration-300 ease-in-out disabled:opacity-40", on ? "text-on-primary" : "text-on-surface-variant hover:text-on-surface")}
            >
              {on && <MotionConfig reducedMotion="never"><motion.span aria-hidden layoutId={pillId} transition={{ duration: 0.4, ease: [0.4, 0, 0.2, 1] }} className="absolute inset-0 -z-10 rounded-full bg-primary" /></MotionConfig>}
              {t.locked && <Lock size={12} />}
              {t.label}
              {t.count != null && <span className={cn("type-label-sm rounded-full px-2 py-0.5 tabular-nums", on ? "bg-surface-container-lowest/20" : "bg-surface-container text-on-surface-variant")}>{t.count}</span>}
            </button>
          );
        })}
      </div>
      {children}
    </div>
  );
}
export function Modal({ open, onClose, title, children, footer, wide }) {
  useEffect(() => {
    if (!open) return;
    const h = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
  return createPortal(
    <AnimatePresence>
      {open && (
        <motion.div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.18 }} onMouseDown={onClose}>
          <motion.div
            role="dialog" aria-modal="true"
            initial={{ y: 16, scale: 0.96, opacity: 0 }} animate={{ y: 0, scale: 1, opacity: 1 }} exit={{ y: 8, scale: 0.98, opacity: 0 }} transition={{ type: "spring", stiffness: 420, damping: 32 }}
            className={cn("flex max-h-[90vh] w-full flex-col overflow-hidden rounded-2xl border border-card-border bg-surface-container-lowest shadow-2xl ring-1 ring-black/5", wide ? "max-w-2xl" : "max-w-md")}
            onMouseDown={(e) => e.stopPropagation()}
          >
            <div className="flex shrink-0 items-center justify-between gap-gutter-md border-b border-card-border px-gutter-xl py-gutter-lg">
              <h2 className="type-title-lg min-w-0 truncate text-on-surface">{title}</h2>
              <button type="button" aria-label="Close" onClick={onClose} className="press grid size-9 shrink-0 place-items-center rounded-full border border-card-border bg-surface-container-lowest text-on-surface-variant transition-colors hover:bg-surface-container-low hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary/25"><X size={16} /></button>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto px-gutter-xl py-gutter-lg">{children}</div>
            {footer && <div className="flex shrink-0 flex-wrap items-center justify-end gap-gutter-sm border-t border-card-border bg-surface-container-low px-gutter-xl py-gutter-md [&>button]:h-10 [&>button]:min-w-24 [&>button]:px-5">{footer}</div>}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>,
    document.body,
  );
}

// Biometric confirmation for important steps (design doc principle 13). Simulated in the demo.
export function Biometric({ open, onClose, onConfirm, title = "Confirm with biometrics", detail }) {
  const [phase, setPhase] = useState("idle");
  useEffect(() => { if (open) setPhase("idle"); }, [open]);
  async function scan() {
    setPhase("scanning");
    try {
      // Use the platform authenticator when the browser exposes one; the demo then falls through either way.
      if (window.PublicKeyCredential?.isUserVerifyingPlatformAuthenticatorAvailable) await window.PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable();
    } catch { /* ignore */ }
    setTimeout(() => { setPhase("done"); setTimeout(() => { onConfirm(); onClose(); }, 450); }, 900);
  }
  return (
    <Modal open={open} onClose={onClose} title={title}>
      <div className="flex flex-col items-center gap-3 py-4 text-center">
        <motion.div animate={phase === "scanning" ? { scale: [1, 1.08, 1] } : {}} transition={{ repeat: Infinity, duration: 1 }} className={cn("grid size-16 place-items-center rounded-full border", phase === "done" ? "border-ok bg-green-50 text-ok" : "border-line bg-soft text-ink")}>
          {phase === "done" ? <Check size={26} /> : <Fingerprint size={28} />}
        </motion.div>
        <p className="max-w-xs text-sm text-muted">{detail}</p>
        <Button onClick={scan} disabled={phase !== "idle"} variant="accent">{phase === "idle" ? "Scan to confirm" : phase === "scanning" ? "Verifying..." : "Verified"}</Button>
        <p className="text-xs text-faint">Demo: the scan is simulated. Production uses the device's biometric or passkey prompt.</p>
      </div>
    </Modal>
  );
}

export function Confirm({ open, onClose, onConfirm, title, text, cta = "Confirm", danger }) {
  return (
    <Modal open={open} onClose={onClose} title={title} footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button variant={danger ? "danger" : "primary"} onClick={() => { onConfirm(); onClose(); }}>{cta}</Button></>}>
      <p className="text-sm text-muted">{text}</p>
    </Modal>
  );
}

export const Field = ({ label, hint, children, className }) => (
  <label className={cn("block", className)}>
    <span className="type-label-md mb-1.5 block text-on-surface">{label}</span>
    {children}
    {hint && <span className="type-body-sm mt-1.5 block text-on-surface-variant">{hint}</span>}
  </label>
);
const inputCls = "w-full border border-card-border bg-surface-container-lowest px-4 py-2 text-sm text-on-surface outline-none transition-colors duration-state-change ease-state-change placeholder:text-on-surface-variant/70 focus:border-primary focus:ring-2 focus:ring-primary/10 disabled:bg-surface-container";
export const Input = ({ className, ...p }) => <input className={cn(inputCls, "h-10 rounded-full", className)} {...p} />;
export const Textarea = ({ className, ...p }) => <textarea className={cn(inputCls, "min-h-20 rounded-lg", className)} {...p} />;
// Custom dropdown with the native <select> API: <option> children, value, onChange(e) where
// e.target.value is set. The list is a rounded floating card (same look as the inbox menu).
const nodeText = (n) => Children.toArray(n).map((c) => (isValidElement(c) ? nodeText(c.props.children) : String(c))).join("");
const collectOptions = (children, out = []) => {
  Children.forEach(children, (c) => {
    if (!isValidElement(c)) return;
    if (c.type === Fragment) collectOptions(c.props.children, out);
    else if (c.type === "optgroup") { out.push({ header: true, value: "\u0000" + c.props.label, label: String(c.props.label ?? ""), disabled: true }); collectOptions(c.props.children, out); }
    else if (c.type === "option") out.push({ value: String(c.props.value ?? nodeText(c.props.children)), label: nodeText(c.props.children), disabled: !!c.props.disabled });
  });
  return out;
};
export function Select({ className, children, value, onChange, disabled, name, id, placeholder, ...p }) {
  const opts = collectOptions(children);
  const real = opts.filter((o) => !o.header);
  const cur = real.find((o) => o.value === String(value ?? "")) || (value === undefined || value === "" ? real[0] : undefined);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [pos, setPos] = useState(null);
  const btn = useRef(null);
  const list = useRef(null);
  const close = () => { setOpen(false); setPos(null); };
  const choose = (o) => { if (o.disabled) return; close(); btn.current?.focus(); if (o.value !== String(value ?? "")) onChange?.({ target: { value: o.value, name, id }, currentTarget: { value: o.value, name, id } }); };
  const openMenu = () => { if (disabled) return; setActive(Math.max(0, opts.findIndex((o) => !o.header && o.value === cur?.value))); setOpen(true); };
  useLayoutEffect(() => {
    if (!open || !btn.current) return;
    const r = btn.current.getBoundingClientRect();
    const h = Math.min(list.current?.scrollHeight ?? 280, 288) + 8;
    const up = window.innerHeight - r.bottom < h && r.top > window.innerHeight - r.bottom;
    setPos({ left: Math.min(r.left, Math.max(8, window.innerWidth - Math.max(r.width, 180) - 8)), minWidth: r.width, ...(up ? { bottom: window.innerHeight - r.top + 6 } : { top: r.bottom + 6 }) });
  }, [open]);
  useEffect(() => {
    if (!open) return;
    const away = (e) => { if (!btn.current?.contains(e.target) && !list.current?.contains(e.target)) close(); };
    const out = (e) => { if (!list.current?.contains(e.target)) close(); };
    document.addEventListener("mousedown", away);
    window.addEventListener("resize", close);
    window.addEventListener("scroll", out, true);
    return () => { document.removeEventListener("mousedown", away); window.removeEventListener("resize", close); window.removeEventListener("scroll", out, true); };
  }, [open]);
  useEffect(() => { if (open && pos) list.current?.querySelector('[data-active="true"]')?.scrollIntoView({ block: "nearest" }); }, [active, open, pos]);
  const step = (d) => { let i = active; for (let n = 0; n < opts.length; n++) { i = (i + d + opts.length) % opts.length; if (!opts[i].disabled) break; } setActive(i); };
  const onKey = (e) => {
    if (disabled) return;
    if (!open) { if (["ArrowDown", "ArrowUp", "Enter", " "].includes(e.key)) { e.preventDefault(); openMenu(); } return; }
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); }
    else if (e.key === "ArrowDown") { e.preventDefault(); step(1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); step(-1); }
    else if (e.key === "Home") { e.preventDefault(); setActive(opts.findIndex((o) => !o.header)); }
    else if (e.key === "End") { e.preventDefault(); setActive(opts.length - 1 - [...opts].reverse().findIndex((o) => !o.header)); }
    else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); if (opts[active]) choose(opts[active]); }
    else if (e.key === "Tab") close();
  };
  return (
    <>
      <button type="button" ref={btn} id={id} role="combobox" aria-haspopup="listbox" aria-expanded={open} disabled={disabled} onClick={() => (open ? close() : openMenu())} onKeyDown={onKey}
        className={cn(inputCls, "relative flex h-10 items-center rounded-full pr-8 text-left", className)} {...p}>
        <span className={cn("min-w-0 flex-1 truncate", !cur && "text-on-surface-variant/70")}>{cur ? cur.label : placeholder || ""}</span>
        <ChevronDown size={14} aria-hidden="true" className={cn("pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-on-surface-variant transition-transform", open && "rotate-180")} />
      </button>
      {name && <input type="hidden" name={name} value={cur?.value ?? ""} />}
      {open && createPortal(
        <div ref={list} role="listbox" style={pos ? { position: "fixed", ...pos } : { position: "fixed", visibility: "hidden", top: 0, left: 0 }}
          className="pop-in-left pop-in z-[1000] max-h-72 w-max max-w-[min(24rem,calc(100vw-1rem))] overflow-y-auto overscroll-contain rounded-2xl border border-line bg-white p-2 shadow-[0_12px_32px_-8px_rgb(0_0_0/.25)]">
          {opts.map((o, i) => o.header ? (
            <p key={o.value} className="px-3 pb-1 pt-2 text-[11px] font-semibold uppercase tracking-wide text-on-surface-variant first:pt-0">{o.label}</p>
          ) : (
            <button type="button" role="option" key={o.value + i} aria-selected={o.value === cur?.value} data-active={i === active} disabled={o.disabled}
              onMouseEnter={() => setActive(i)} onClick={() => choose(o)}
              className={cn("flex w-full items-center justify-between gap-6 rounded-lg px-3 py-2 text-left text-[15px] text-on-surface transition-colors disabled:cursor-not-allowed disabled:opacity-40", i === active && "bg-soft", o.value === cur?.value && "font-semibold")}>
              <span className="min-w-0 flex-1">{o.label}</span>
              {o.value === cur?.value && <Check size={14} aria-hidden="true" className="shrink-0" />}
            </button>
          ))}
        </div>, document.body)}
    </>
  );
}

export function Toggle({ checked, onChange, disabled }) {
  return (
    <button role="switch" aria-checked={checked} disabled={disabled} onClick={() => onChange(!checked)} className={cn("relative h-6 w-10 shrink-0 rounded-full border transition-colors duration-state-change ease-state-change disabled:opacity-50", checked ? "border-primary bg-primary" : "border-card-border bg-surface-container")}>
      <span className={cn("absolute top-0.5 size-[18px] rounded-full bg-surface-container-lowest shadow-card transition-all duration-state-change", checked ? "left-[18px]" : "left-0.5")} />
    </button>
  );
}

export const Avatar = ({ name, size = 32, className }) => {
  const initials = name.split(" ").map((x) => x[0]).slice(0, 2).join("");
  return <span style={{ width: size, height: size, fontSize: size * 0.38 }} className={cn("grid shrink-0 place-items-center rounded-full border border-card-border bg-surface-container-lowest font-body font-medium text-on-surface", className)}>{initials}</span>;
};

export const Empty = ({ title, text, action }) => (
  <div className="rise-in rounded-xl border border-dashed border-card-border bg-surface-container-lowest/60 px-6 py-10 text-center">
    <p className="type-title-md text-on-surface">{title}</p>
    {text && <p className="type-body-md mx-auto mt-1 max-w-sm text-on-surface-variant">{text}</p>}
    {action && <div className="mt-4">{action}</div>}
  </div>
);

export const Stat = ({ label, children, sub }) => (
  <Card className="lift p-5">
    <p className="type-label-md text-on-surface-variant">{label}</p>
    <p className="type-headline-lg mt-1 text-on-surface">{children}</p>
    {sub && <p className="type-body-sm mt-1 text-on-surface-variant">{sub}</p>}
  </Card>
);

// Metric tile from the dashboard reference: icon chip top-left, then value /
// label / sub-label.
export const Tile = ({ icon: Icon, value, label, sub, className, ...p }) => (
  <Card className={cn("lift p-4 transition-colors hover:border-[#C9F236] hover:bg-[#C9F236]", className)} {...p}>
    <span className="grid size-8 place-items-center rounded-full border border-card-border bg-surface-container-low text-on-surface">
      {Icon ? <Icon size={15} strokeWidth={1.8} /> : null}
    </span>
    <p className="type-headline-lg mt-gutter-lg text-on-surface">{value}</p>
    <p className="type-title-md mt-1 text-on-surface">{label}</p>
    {sub && <p className="type-body-sm mt-0.5 text-on-surface-variant">{sub}</p>}
  </Card>
);

// Uppercase caption that separates groups in the sidebar and sections in a page.
export const SectionLabel = ({ children, className }) => (
  <p className={cn("type-label-sm px-1 uppercase text-on-surface-variant", className)}>{children}</p>
);

export const Row = ({ label, children }) => (
  <div className="flex items-start justify-between gap-4 border-b border-card-border py-3 last:border-b-0">
    <span className="type-body-md text-on-surface-variant">{label}</span>
    <span className="type-title-md text-right text-on-surface">{children}</span>
  </div>
);

export function Toast({ toast }) {
  return createPortal(
    <AnimatePresence>
      {toast && (
        <motion.div key={toast.id} initial={{ y: -24, scale: 0.9, opacity: 0 }} animate={{ y: 0, scale: 1, opacity: 1 }} exit={{ y: -12, scale: 0.95, opacity: 0 }} transition={{ type: "spring", stiffness: 420, damping: 28 }} className={cn("fixed top-16 left-1/2 z-[60] max-w-md -translate-x-1/2 rounded-xl border bg-surface-container-lowest px-4 py-3 text-sm shadow-card-hover", toast.tone === "bad" ? "border-red-200" : toast.tone === "warn" ? "border-amber-200" : "border-card-border")}>
          <span className={cn("mr-2 inline-block size-2 rounded-full align-middle", toast.tone === "bad" ? "bg-bad" : toast.tone === "warn" ? "bg-warn" : "bg-ok")} />
          {toast.text}
        </motion.div>
      )}
    </AnimatePresence>,
    document.body,
  );
}

export const LockedBadge = ({ children = "Locked" }) => <Chip tone="muted"><Lock size={11} />{children}</Chip>;

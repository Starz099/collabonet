import { useEffect, useId, useState } from "react";
import { createPortal } from "react-dom";
import { motion, AnimatePresence, MotionConfig } from "motion/react";
import { useTabSwitch } from "./useTabSwitch.js";
import { Fingerprint, Lock, X, Check } from "lucide-react";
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
        <motion.div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onMouseDown={onClose}>
          <motion.div
            role="dialog" aria-modal="true"
            initial={{ y: 16, scale: 0.96, opacity: 0 }} animate={{ y: 0, scale: 1, opacity: 1 }} exit={{ y: 8, scale: 0.98, opacity: 0 }} transition={{ type: "spring", stiffness: 420, damping: 32 }}
            className={cn("max-h-[90vh] w-full overflow-auto rounded-xl border border-card-border bg-surface-container-lowest shadow-card-hover", wide ? "max-w-2xl" : "max-w-md")}
            onMouseDown={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-card-border px-gutter-xl py-gutter-lg">
              <h2 className="type-title-lg text-on-surface">{title}</h2>
              <button type="button" aria-label="Close" onClick={onClose} className="grid size-8 place-items-center rounded-full text-on-surface-variant hover:bg-surface-container-low"><X size={16} /></button>
            </div>
            <div className="px-gutter-xl py-gutter-lg">{children}</div>
            {footer && <div className="flex justify-end gap-2 border-t border-card-border bg-surface-container-low px-gutter-xl py-gutter-md">{footer}</div>}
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
export const Select = ({ className, children, ...p }) => <select className={cn(inputCls, "h-10 rounded-full pr-8", className)} {...p}>{children}</select>;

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

// Metric tile from the dashboard reference: icon chip top-left, optional badge
// top-right, then value / label / sub-label. `badge` takes a node or a number;
// `live` paints the badge with the lime highlight to mean "needs attention".
export const Tile = ({ icon: Icon, badge, live, value, label, sub, className, ...p }) => (
  <Card className={cn("lift p-4", className)} {...p}>
    <div className="flex items-start justify-between">
      <span className="grid size-8 place-items-center rounded-full border border-card-border bg-surface-container-low text-on-surface">
        {Icon ? <Icon size={15} strokeWidth={1.8} /> : null}
      </span>
      {badge != null && (
        <span className={cn(
          "type-label-sm grid size-6 min-w-6 place-items-center rounded-full px-1",
          live ? "bg-accent-lime text-on-accent-lime" : "bg-surface-container text-on-surface-variant",
        )}>{badge}</span>
      )}
    </div>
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

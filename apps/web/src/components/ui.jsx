import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { motion, AnimatePresence } from "motion/react";
import { Fingerprint, Lock, X, Check } from "lucide-react";
import { cn } from "../lib/cn.js";
import { BlurFade } from "./magicui/blur-fade.jsx";
import { useShellUtilities } from "./ShellSlots.jsx";

export function Button({ variant = "primary", size = "md", className, disabled, title, ...p }) {
  const v = {
    primary: "bg-ink text-white hover:bg-black/85 border-ink",
    accent: "bg-accent text-white hover:bg-accent/90 border-accent",
    // Lime attention fill. Ink text keeps it readable; never invert this to white text.
    highlight: "bg-highlight text-highlight-ink border-highlight hover:bg-highlight-strong",
    secondary: "bg-white text-ink border-line hover:bg-soft",
    ghost: "bg-transparent text-muted border-transparent hover:bg-soft hover:text-ink",
    danger: "bg-white text-bad border-line hover:bg-red-50",
  }[variant];
  const z = { sm: "h-8 px-3 text-[13px]", md: "h-9 px-4 text-sm", lg: "h-11 px-6 text-sm" }[size];
  return (
    <button
      title={title}
      disabled={disabled}
      className={cn("press inline-flex shrink-0 items-center justify-center gap-2 rounded-lg border font-medium whitespace-nowrap disabled:cursor-not-allowed disabled:opacity-45", v, z, className)}
      {...p}
    />
  );
}

const TONES = {
  ok: "bg-green-50 text-ok border-green-200",
  warn: "bg-amber-50 text-warn border-amber-200",
  bad: "bg-red-50 text-bad border-red-200",
  info: "bg-blue-50 text-info border-blue-200",
  muted: "bg-soft text-muted border-line",
  accent: "bg-accent-soft text-accent border-accent/20",
  highlight: "bg-highlight text-highlight-ink border-highlight-strong",
  hero: "bg-white/70 text-hero-ink border-white",
};
export function Chip({ tone = "muted", className, children }) {
  return <span className={cn("inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium whitespace-nowrap", TONES[tone], className)}>{children}</span>;
}

export const Card = ({ className, children, ...p }) => (
  <div className={cn("rounded-2xl border border-line bg-card", className)} {...p}>{children}</div>
);
export const CardHead = ({ title, action, sub }) => (
  <div className="flex items-start justify-between gap-3 border-b border-line px-5 py-3.5">
    <div>
      <h3 className="text-sm font-semibold">{title}</h3>
      {sub && <p className="mt-0.5 text-xs text-muted">{sub}</p>}
    </div>
    {action}
  </div>
);

export function PageHeader({ title, sub, actions, back }) {
  // Workspace controls published by the shell render alongside the page's own
  // actions, so every module gets the same header row as the dashboard.
  const utilities = useShellUtilities();
  return (
    <BlurFade>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          {back}
          <h1 className="text-[26px] font-semibold tracking-tight">{title}</h1>
          {sub && <p className="mt-1 max-w-2xl text-sm text-muted">{sub}</p>}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {utilities}
          {actions}
        </div>
      </div>
    </BlurFade>
  );
}

export function Tabs({ tabs, value, onChange, className }) {
  return (
    <div className={cn("mb-5 flex gap-1 overflow-x-auto border-b border-line", className)}>
      {tabs.map((t) => (
        <button
          key={t.key}
          disabled={t.disabled}
          onClick={() => onChange(t.key)}
          className={cn("-mb-px flex items-center gap-1.5 border-b-2 px-3 py-2 text-sm whitespace-nowrap transition-colors disabled:opacity-40", value === t.key ? "border-ink font-medium text-ink" : "border-transparent text-muted hover:text-ink")}
        >
          {t.label}
          {t.count != null && <span className="rounded-full bg-soft px-1.5 text-xs text-muted">{t.count}</span>}
          {t.locked && <Lock size={12} />}
        </button>
      ))}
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
            initial={{ y: 8, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: 8, opacity: 0 }} transition={{ duration: 0.18 }}
            className={cn("max-h-[90vh] w-full overflow-auto rounded-2xl border border-line bg-white shadow-xl", wide ? "max-w-2xl" : "max-w-md")}
            onMouseDown={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-line px-5 py-3.5">
              <h2 className="text-[15px] font-semibold">{title}</h2>
              <button onClick={onClose} className="rounded-md p-1 text-muted hover:bg-soft"><X size={16} /></button>
            </div>
            <div className="px-5 py-4">{children}</div>
            {footer && <div className="flex justify-end gap-2 border-t border-line bg-bg px-5 py-3">{footer}</div>}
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
    <span className="mb-1 block text-xs font-medium text-muted">{label}</span>
    {children}
    {hint && <span className="mt-1 block text-xs text-faint">{hint}</span>}
  </label>
);
const inputCls = "w-full rounded-lg border border-line bg-white px-3 py-2 text-sm outline-none transition focus:border-accent focus:ring-2 focus:ring-accent/15 disabled:bg-soft";
export const Input = ({ className, ...p }) => <input className={cn(inputCls, "h-9", className)} {...p} />;
export const Textarea = ({ className, ...p }) => <textarea className={cn(inputCls, "min-h-20", className)} {...p} />;
export const Select = ({ className, children, ...p }) => <select className={cn(inputCls, "h-9", className)} {...p}>{children}</select>;

export function Toggle({ checked, onChange, disabled }) {
  return (
    <button role="switch" aria-checked={checked} disabled={disabled} onClick={() => onChange(!checked)} className={cn("relative h-5 w-9 shrink-0 rounded-full transition-colors disabled:opacity-50", checked ? "bg-accent" : "bg-line")}>
      <span className={cn("absolute top-0.5 size-4 rounded-full bg-white shadow transition-all", checked ? "left-[18px]" : "left-0.5")} />
    </button>
  );
}

export const Avatar = ({ name, size = 32, className }) => {
  const initials = name.split(" ").map((x) => x[0]).slice(0, 2).join("");
  return <span style={{ width: size, height: size, fontSize: size * 0.38 }} className={cn("grid shrink-0 place-items-center rounded-full bg-soft font-medium text-ink ring-1 ring-line", className)}>{initials}</span>;
};

export const Empty = ({ title, text, action }) => (
  <div className="rounded-xl border border-dashed border-line px-6 py-10 text-center">
    <p className="text-sm font-medium">{title}</p>
    {text && <p className="mx-auto mt-1 max-w-sm text-sm text-muted">{text}</p>}
    {action && <div className="mt-4">{action}</div>}
  </div>
);

export const Stat = ({ label, children, sub }) => (
  <Card className="lift p-5">
    <p className="text-xs text-muted">{label}</p>
    <p className="mt-1 text-2xl font-semibold tracking-tight">{children}</p>
    {sub && <p className="mt-1 text-xs text-muted">{sub}</p>}
  </Card>
);

// Metric tile from the dashboard reference: icon chip top-left, optional badge
// top-right, then value / label / sub-label. `badge` takes a node or a number;
// `live` paints the badge with the lime highlight to mean "needs attention".
export const Tile = ({ icon: Icon, badge, live, value, label, sub, className, ...p }) => (
  <Card className={cn("lift p-4", className)} {...p}>
    <div className="flex items-start justify-between">
      <span className="grid size-8 place-items-center rounded-lg bg-soft text-ink">
        {Icon ? <Icon size={15} strokeWidth={1.8} /> : null}
      </span>
      {badge != null && (
        <span className={cn(
          "grid min-w-5 place-items-center rounded-md px-1 text-[11px] font-medium",
          live ? "bg-highlight text-highlight-ink" : "bg-soft text-faint",
        )}>{badge}</span>
      )}
    </div>
    <p className="mt-3 text-[26px] font-semibold leading-none tracking-tight">{value}</p>
    <p className="mt-2 text-[13px] font-medium">{label}</p>
    {sub && <p className="mt-0.5 text-xs text-muted">{sub}</p>}
  </Card>
);

// Uppercase caption that separates groups in the sidebar and sections in a page.
export const SectionLabel = ({ children, className }) => (
  <p className={cn("px-1 text-[11px] font-medium uppercase tracking-wide text-faint", className)}>{children}</p>
);

export const Row = ({ label, children }) => (
  <div className="flex items-start justify-between gap-4 py-2 text-sm">
    <span className="text-muted">{label}</span>
    <span className="text-right font-medium">{children}</span>
  </div>
);

export function Toast({ toast }) {
  return createPortal(
    <AnimatePresence>
      {toast && (
        <motion.div key={toast.id} initial={{ y: -12, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: -12, opacity: 0 }} className={cn("fixed top-16 left-1/2 z-[60] max-w-md -translate-x-1/2 rounded-xl border bg-white px-4 py-3 text-sm shadow-lg", toast.tone === "bad" ? "border-red-200" : toast.tone === "warn" ? "border-amber-200" : "border-line")}>
          <span className={cn("mr-2 inline-block size-2 rounded-full align-middle", toast.tone === "bad" ? "bg-bad" : toast.tone === "warn" ? "bg-warn" : "bg-ok")} />
          {toast.text}
        </motion.div>
      )}
    </AnimatePresence>,
    document.body,
  );
}

export const LockedBadge = ({ children = "Locked" }) => <Chip tone="muted"><Lock size={11} />{children}</Chip>;

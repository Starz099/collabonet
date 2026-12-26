// Standard page frame: greeting header, shell utilities, and an optional right rail.
//
// The rail is opt-in and collapses below the main column when the content area
// is too narrow for both. It is measured with a container query rather than a
// viewport breakpoint, because the available width depends on the sidebar, not
// on the window.
import { createContext, useContext } from "react";
import { BlurFade } from "./magicui/blur-fade.jsx";
import { cn } from "../lib/cn.js";

// Lets the shell place workspace-level controls (branch view, notifications)
// on the page header row, where the design reference puts them.
export const ShellUtilitiesCtx = createContext(null);
export const useShellUtilities = () => useContext(ShellUtilitiesCtx);

export default function PageLayout({ title, sub, actions, rail, railLabel = "Highlights", children, className }) {
  const utilities = useShellUtilities();
  return (
    <div className={cn("@container", className)}>
      {(title || actions || utilities) && (
        <BlurFade>
          <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0">
              {title && <h1 className="text-[26px] font-semibold tracking-tight">{title}</h1>}
              {sub && <p className="mt-1 max-w-2xl text-sm text-muted">{sub}</p>}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {utilities}
              {actions}
            </div>
          </div>
        </BlurFade>
      )}
      {rail ? (
        <div className="grid items-start gap-5 @min-[1040px]:grid-cols-[minmax(0,1fr)_340px]">
          <div className="min-w-0 space-y-5">{children}</div>
          <aside aria-label={railLabel} className="min-w-0 space-y-4">{rail}</aside>
        </div>
      ) : (
        <div className="space-y-5">{children}</div>
      )}
    </div>
  );
}

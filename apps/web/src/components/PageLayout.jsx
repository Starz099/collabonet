// Standard page frame: heading in the shell's top row and an optional right rail.
//
// The rail is opt-in and collapses below the main column when the content area
// is too narrow for both. It is measured with a container query rather than a
// viewport breakpoint, because the available width depends on the sidebar, not
// on the window.
//
// The dashboard building blocks (Panel, ActionList, AvatarStack) live here too,
// so the brand, creator and agency dashboards share one look.
import { Link } from "react-router-dom";
import { BlurFade } from "./magicui/blur-fade.jsx";
import { Avatar, Card, PageHeader } from "./ui.jsx";
import { cn } from "../lib/cn.js";

// `stretch` makes both columns the same height; give the last card in a column
// `grow` to fill it. `footer` sits under both columns.
export default function PageLayout({ title, sub, actions, rail, railLabel = "Highlights", children, className, stretch, footer }) {
  const column = stretch ? "flex flex-col gap-gutter-lg" : "space-y-gutter-lg";
  return (
    <div className={cn("@container", className)}>
      {(title || actions) && <PageHeader title={title} sub={sub} actions={actions} />}
      {rail ? (
        <div className={cn("grid gap-gutter-lg @min-[860px]:grid-cols-12", stretch ? "items-stretch" : "items-start")}>
          <div className={cn("min-w-0 @min-[860px]:col-span-8", column)}>{children}</div>
          <aside aria-label={railLabel} className={cn("min-w-0 @min-[860px]:col-span-4", column)}>{rail}</aside>
        </div>
      ) : (
        <div className="space-y-gutter-lg">{children}</div>
      )}
      {footer && <div className="type-body-sm mt-gutter-lg text-on-surface-variant">{footer}</div>}
    </div>
  );
}

// A card whose heading sits inside the padding, with no rule under it.
export const Panel = ({ title, action, children, className, ...p }) => (
  <Card className={cn("flex flex-col gap-gutter-md p-gutter-lg", className)} {...p}>
    <header className="flex items-center justify-between gap-gutter-sm">
      <h2 className="type-title-lg text-on-surface">{title}</h2>
      {action}
    </header>
    {children}
  </Card>
);

export const CountPill = ({ children }) => (
  <span className="type-label-sm shrink-0 rounded-full border border-card-border bg-surface-container-low px-2.5 py-0.5 tabular-nums text-on-surface-variant">{children}</span>
);

export const PanelLink = ({ to, children }) => (
  <Link to={to} className="draw type-label-md shrink-0 text-on-surface-variant hover:text-on-surface">{children}</Link>
);

export const AvatarStack = ({ names = [], max = 4, size = 28, ring = "border-card-border" }) =>
  names.length === 0 ? null : (
    <div className="flex shrink-0 -space-x-2">
      {names.slice(0, max).map((n, i) => (
        <Avatar key={`${n}-${i}`} name={n} size={size} className={cn("border-2", ring)} />
      ))}
    </div>
  );

const DOT = { info: "bg-on-info-container", warn: "bg-warn", bad: "bg-bad", muted: "bg-outline" };

// Rows of things to act on. The first row carries the lime fill; each row is one link.
export function ActionList({ tasks, ctaFor, peopleFor, dots }) {
  return (
    <div className="flex flex-col gap-gutter-sm">
      {tasks.map((task, i) => {
        const lead = i === 0;
        return (
          <Link
            key={`${task.label}-${i}`}
            to={task.to}
            className={cn(
              "flex flex-wrap items-center justify-between gap-gutter-md rounded-lg border p-gutter-md transition-colors duration-state-change",
              lead ? "border-accent-lime bg-accent-lime text-on-accent-lime hover:bg-highlight-strong" : "border-card-border bg-surface-container-lowest text-on-surface hover:bg-surface-container-low",
            )}
          >
            <span className="flex min-w-0 flex-1 items-center gap-gutter-md">
              {dots && <span aria-hidden="true" className={cn("size-2 shrink-0 rounded-full", DOT[task.tone])} />}
              <span className="min-w-0">
                <span className="type-title-md block truncate">{task.label}</span>
                {task.sub && <span className={cn("type-body-sm block truncate", lead ? "opacity-80" : "text-on-surface-variant")}>{task.sub}</span>}
              </span>
            </span>
            <span className="flex shrink-0 items-center gap-gutter-sm">
              <span className="press type-label-md rounded-full border border-card-border bg-surface-container-lowest px-gutter-md py-1.5 text-on-surface">{ctaFor(task.label)}</span>
              <AvatarStack names={peopleFor?.(task)} max={3} ring={lead ? "border-accent-lime" : undefined} />
            </span>
          </Link>
        );
      })}
    </div>
  );
}

// Staggered entry wrapper that can also fill the rest of a stretched column.
export const Reveal = ({ delay, grow, children }) => (
  <BlurFade delay={delay} className={grow ? "flex grow flex-col [&>*]:grow" : undefined}>{children}</BlurFade>
);

// Magic UI: DotPattern (https://magicui.design/docs/components/dot-pattern)
import { useId } from "react";
import { cn } from "../../lib/cn.js";

export function DotPattern({ width = 20, height = 20, x = 0, y = 0, cx = 1, cy = 1, cr = 1, className, ...props }) {
  const id = useId();
  return (
    <svg aria-hidden="true" className={cn("pointer-events-none absolute inset-0 h-full w-full fill-white/[0.07]", className)} {...props}>
      <defs>
        <pattern id={id} width={width} height={height} patternUnits="userSpaceOnUse" patternContentUnits="userSpaceOnUse" x={x} y={y}>
          <circle cx={cx} cy={cy} r={cr} />
        </pattern>
      </defs>
      <rect width="100%" height="100%" strokeWidth={0} fill={`url(#${id})`} />
    </svg>
  );
}

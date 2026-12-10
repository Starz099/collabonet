// Magic UI: Ripple (https://magicui.design/docs/components/ripple)
import { memo } from "react";
import { cn } from "../../lib/cn.js";

export const Ripple = memo(function Ripple({ mainCircleSize = 210, mainCircleOpacity = 0.24, numCircles = 8, step = 70, className, ...props }) {
  return (
    <div className={cn("pointer-events-none absolute inset-0 select-none", className)} {...props}>
      {Array.from({ length: numCircles }, (_, i) => (
        <div
          key={i}
          className="absolute animate-ripple rounded-full border border-[#00a884]/60 bg-[#00a884]/20"
          style={{
            width: mainCircleSize + i * step,
            height: mainCircleSize + i * step,
            opacity: Math.max(0.04, mainCircleOpacity - i * 0.05),
            animationDelay: `${i * 0.06}s`,
            top: "50%",
            left: "50%",
            transform: "translate(-50%, -50%) scale(1)",
          }}
        />
      ))}
    </div>
  );
});

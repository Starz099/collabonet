// Magic UI: PulsatingButton (https://magicui.design/docs/components/pulsating-button)
import { cn } from "../../lib/cn.js";

export function PulsatingButton({ className, children, pulseColor = "#00a884", duration = "1.5s", ...props }) {
  return (
    <button
      className={cn("relative flex cursor-pointer items-center justify-center rounded-full bg-[#00a884] text-center text-white", className)}
      style={{ "--pulse-color": pulseColor, "--duration": duration }}
      {...props}
    >
      <div className="relative z-10 flex items-center justify-center">{children}</div>
      <div className="absolute top-1/2 left-1/2 size-full -translate-x-1/2 -translate-y-1/2 animate-pulsate rounded-full bg-inherit" />
    </button>
  );
}

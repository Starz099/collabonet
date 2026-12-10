// Magic UI: NumberTicker (https://magicui.design/docs/components/number-ticker)
import { useEffect, useRef } from "react";
import { useInView, useMotionValue, useSpring } from "motion/react";
import { cn } from "../../lib/cn.js";

export function NumberTicker({ value, startValue = 0, direction = "up", delay = 0, className, prefix = "", suffix = "" }) {
  const ref = useRef(null);
  const motionValue = useMotionValue(direction === "down" ? value : startValue);
  const spring = useSpring(motionValue, { damping: 60, stiffness: 100 });
  const isInView = useInView(ref, { once: true, margin: "0px" });
  const fmt = (n) => prefix + Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(Math.round(n)) + suffix;

  useEffect(() => {
    if (!isInView) return;
    const t = setTimeout(() => motionValue.set(direction === "down" ? startValue : value), delay * 1000);
    return () => clearTimeout(t);
  }, [motionValue, isInView, delay, value, direction, startValue]);

  useEffect(
    () =>
      spring.on("change", (latest) => {
        if (ref.current) ref.current.textContent = fmt(latest);
      }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [spring],
  );

  return (
    <span ref={ref} className={cn("inline-block tabular-nums", className)}>
      {fmt(direction === "down" ? value : startValue)}
    </span>
  );
}

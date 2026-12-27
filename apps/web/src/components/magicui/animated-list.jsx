// Magic UI: AnimatedList item (https://magicui.design/docs/components/animated-list)
// Messages that arrive after the thread opens spring in. Existing history renders without motion.
// Your own sent messages pop up from the composer corner (bottom right) with a slightly bouncier spring.
import { motion } from "motion/react";

export function AnimatedListItem({ children, animate = true, mine = false }) {
  if (!animate) return <div>{children}</div>;
  return (
    <motion.div
      initial={mine ? { scale: 0.6, opacity: 0, y: 24 } : { scale: 0.9, opacity: 0, y: 8 }}
      animate={{ scale: 1, opacity: 1, y: 0 }}
      style={{ originX: mine ? 1 : 0, originY: 1 }}
      transition={mine ? { type: "spring", stiffness: 420, damping: 22, mass: 0.8 } : { type: "spring", stiffness: 350, damping: 36 }}
    >
      {children}
    </motion.div>
  );
}

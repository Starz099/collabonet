// Magic UI: AnimatedList item (https://magicui.design/docs/components/animated-list)
// Messages that arrive after the thread opens spring in. Existing history renders without motion.
import { motion } from "motion/react";

export function AnimatedListItem({ children, animate = true }) {
  if (!animate) return <div>{children}</div>;
  return (
    <motion.div
      layout
      initial={{ scale: 0.85, opacity: 0, originY: 1 }}
      animate={{ scale: 1, opacity: 1, originY: 1 }}
      transition={{ type: "spring", stiffness: 350, damping: 40 }}
    >
      {children}
    </motion.div>
  );
}

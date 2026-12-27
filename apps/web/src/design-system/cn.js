import { clsx } from "clsx";
import { extendTailwindMerge } from "tailwind-merge";

// shadcn-style `cn()` that knows the design-system token names.
// Without this, tailwind-merge reads `text-label-md` as a text colour and
// drops it when `text-on-primary` follows, and it cannot dedupe `p-4` against
// `p-gutter-md` or `rounded-md` against `rounded-card`.
const twMerge = extendTailwindMerge({
  extend: {
    theme: {
      text: [
        "display-lg",
        "display-lg-mobile",
        "headline-lg",
        "headline-md",
        "title-lg",
        "title-md",
        "body-md",
        "body-sm",
        "label-lg",
        "label-md",
        "label-sm",
        "mono-sm",
      ],
      spacing: [
        "gutter-xs",
        "gutter-sm",
        "gutter-md",
        "gutter-lg",
        "gutter-xl",
        "gutter-2xl",
        "shell-inset",
        "panel-pad",
      ],
      radius: ["card"],
      shadow: ["card", "card-hover"],
      ease: ["state-change", "surface-enter"],
      font: ["display", "headline", "title", "body", "label"],
    },
    classGroups: {
      duration: [{ duration: ["state-change", "surface-enter"] }],
      "type-style": [
        {
          type: [
            "display-lg",
            "display-lg-mobile",
            "headline-lg",
            "headline-md",
            "title-lg",
            "title-md",
            "body-md",
            "body-sm",
            "label-lg",
            "label-md",
            "label-sm",
            "mono-sm",
          ],
        },
      ],
    },
  },
});

export const cn = (...inputs) => twMerge(clsx(inputs));
export default cn;

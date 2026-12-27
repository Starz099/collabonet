// Lets a page put its own heading into the shell's top row (left of the branch
// chip and bell), as the Stitch designs do. Without a ShellTitle the shell shows
// the active nav label. Outside the shell the children render in place.
import { createContext, useContext } from "react";
import { createPortal } from "react-dom";

export const ShellTitleContext = createContext(undefined);

export function ShellTitle({ children }) {
  const slot = useContext(ShellTitleContext);
  if (slot === undefined) return children; // not inside Shell
  if (!slot) return null; // slot not mounted yet; next render portals
  return createPortal(<div className="flex min-w-0 flex-wrap items-center gap-gutter-md">{children}</div>, slot);
}

// The standard page heading used in the top row.
export const ShellHeading = ({ children }) => (
  <h1 className="type-headline-lg min-w-0 text-balance text-on-surface">{children}</h1>
);

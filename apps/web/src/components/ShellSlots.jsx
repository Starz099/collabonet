// Slots the workspace shell fills in and pages render.
//
// The shell owns controls that belong to the workspace rather than to any one
// page (branch view, notifications). The design reference puts them on the page
// header row, so the shell publishes them here and whichever header a page uses
// - PageLayout or PageHeader - renders them.
import { createContext, useContext } from "react";

export const ShellUtilitiesCtx = createContext(null);
export const useShellUtilities = () => useContext(ShellUtilitiesCtx);

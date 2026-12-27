import { useCallback } from "react";
import { fromFilterObject } from "../../lib/discover.js";
import { mergeChips, objectFrom } from "../../lib/aiSearch.js";
import { useInterpret } from "./useInterpret.js";

// Submit handler for a creator search bar (Discover, Network, Find Creators). The API reads the typed text; the page's
// search text and filter chips are then set the same way the user would set them. Returns an async function.
export function useCreatorSubmit(url, { text, setText, setFilters }) {
  const interpret = useInterpret(url);
  return useCallback(async () => {
    const answer = await interpret(text);
    if (!answer) return;
    const next = fromFilterObject(objectFrom(answer));
    if (next.filters.length) setFilters((cur) => mergeChips(cur, next.filters));
    setText(answer.q);
  }, [interpret, text, setText, setFilters]);
}

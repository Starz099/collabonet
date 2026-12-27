import { useCallback, useRef } from "react";
import { api } from "../messaging/api.js";
import { readAnswer } from "../../lib/aiSearch.js";

// Ask the API to read typed search text. Always resolves with {q, filters, preferred}; any failure (feature off, limit,
// network, bad answer) is a keyword search of the typed text. Resolves with null while an earlier call is still running.
export function useInterpret(url, extra) {
  const busy = useRef(false);
  const body = JSON.stringify(extra || {});
  return useCallback(async (text) => {
    const typed = String(text ?? "").trim();
    if (!typed || !url) return readAnswer(null, typed);
    if (busy.current) return null;
    busy.current = true;
    try {
      return readAnswer(await api(url, "POST", { prompt: typed, ...JSON.parse(body) }), typed);
    } catch {
      return readAnswer(null, typed);
    } finally {
      busy.current = false;
    }
  }, [url, body]);
}

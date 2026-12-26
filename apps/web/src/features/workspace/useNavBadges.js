// Counts for sidebar nav badges. A nav item opts in with `badge: "<name>"`.
//
// Inbox unread reuses the conversations list the inbox page already loads, so
// this adds one request a minute and no new endpoint. It is deliberately
// fail-quiet: a badge is decoration, and a failed count must not surface an
// error in the shell.
import { useEffect, useState } from "react";
import { api } from "../messaging/api.js";

const POLL_MS = 60000;

export function useNavBadges(session) {
  const [badges, setBadges] = useState({});
  const canInbox = !!session?.persona;

  useEffect(() => {
    if (!canInbox) return;
    let live = true;
    const count = async () => {
      try {
        const r = await api("/conversations");
        if (!live) return;
        const total = (r?.conversations || r?.items || []).reduce((n, c) => n + (c.unread || c.unread_count || 0), 0);
        setBadges((b) => ({ ...b, inbox: total || undefined }));
      } catch { /* badges stay empty */ }
    };
    count();
    const t = setInterval(count, POLL_MS);
    return () => { live = false; clearInterval(t); };
  }, [canInbox, session?.key]);

  return badges;
}

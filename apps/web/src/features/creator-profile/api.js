// Creator profile, rate suggestions, saved briefs and connection drafts: reads for the creator pages.
// Writes go through act() (see handlers.js) so the server re-checks permissions and the page reloads.
import { useEffect, useState } from "react";
import { api } from "../messaging/api.js";

// 403/404 mean "your role cannot see this": the section is empty, not an error.
async function optional(path, fallback) {
  try { return await api(path); } catch (e) { if (e.status === 403 || e.status === 404) return fallback; throw e; }
}

export const EMPTY = {
  loaded: false,
  options: { platforms: [], languages: [], limits: {}, uploads: {} },
  profile: null, platforms: [], media: { avatar: null, cover: null },
  suggestions: [], savedBriefIds: [], drafts: [],
};

export async function loadCreatorExtras(creatorId) {
  const base = `/creators/${creatorId}`;
  const [options, profile, platforms, media, suggestions, saved, drafts] = await Promise.all([
    optional(base + "/profile-options", EMPTY.options), optional(base + "/profile", null),
    optional(base + "/platforms", { platforms: [] }), optional(base + "/media", EMPTY.media),
    optional(base + "/rate-suggestions", { suggestions: [] }), optional(base + "/saved-briefs", { briefs: [] }),
    optional(base + "/collab-drafts", { drafts: [] }),
  ]);
  return {
    loaded: true, options, profile, platforms: platforms.platforms, media, suggestions: suggestions.suggestions,
    savedBriefIds: saved.briefs.map((b) => b.brief_id), drafts: drafts.drafts,
  };
}

// Reloads whenever `version` changes (the workspace state object is replaced after every action).
export function useCreatorExtras(creatorId, version) {
  const [data, setData] = useState(EMPTY);
  useEffect(() => {
    if (!creatorId) return undefined;
    let alive = true;
    loadCreatorExtras(creatorId).then((d) => { if (alive) setData(d); }).catch(() => { if (alive) setData((cur) => ({ ...cur, loaded: true })); });
    return () => { alive = false; };
  }, [creatorId, version]);
  return data;
}

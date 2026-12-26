// Creator actions for the profile, rate suggestions, saved briefs, leaving events and connection drafts.
// actions.js passes its own `api` (which turns an Ask me first answer into a toast) and `fail`.
// Each handler returns { text, tone } for the toast, or throws.

function portfolioItems(lines, existing, fail) {
  return lines.map((line) => {
    const [title, url] = line.split("|").map((x) => x.trim());
    const match = existing.find((p) => p.title === title && (!url || p.external_url === url));
    const link = url || match?.external_url;
    if (!link) fail(`Add a link for "${title}" as: ${title} | https://...`);
    return { ...(match && match.external_url === link ? { id: match.id } : {}), title, url: link };
  });
}

export function creatorProfileHandlers(api, fail) {
  const base = (ctx) => ctx.creator;
  return {
    PROFILE_BIO_SAVE: async (ctx, a) => {
      await api(`${base(ctx)}/profile`, "PATCH", {
        ...("bio" in a ? { bio: a.bio?.trim() || null } : {}),
        ...("headline" in a ? { headline: a.headline?.trim() || null } : {}),
        ...("city" in a ? { city: a.city?.trim() || null } : {}),
        ...("languages" in a ? { languages: a.languages } : {}),
      });
      return { text: "Profile details saved." };
    },
    PROFILE_PORTFOLIO_SAVE: async (ctx, a) => {
      const existing = ctx.state.creatorSettings.profile.portfolioItems || [];
      await api(`${base(ctx)}/profile`, "PATCH", { portfolio: portfolioItems(a.lines, existing, fail) });
      return { text: "Portfolio saved." };
    },
    DISCOVERABLE_SET: async (ctx, a) => {
      await api(`${base(ctx)}/profile`, "PATCH", { is_discoverable: !!a.value });
      return { text: a.value ? "Brands can find you in Discover." : "You are hidden from Discover.", tone: a.value ? "ok" : "warn" };
    },
    PLATFORMS_SAVE: async (ctx, a) => {
      const platforms = a.platforms.filter((p) => p.handle.trim()).map((p) => ({
        platform: p.platform, handle: p.handle.trim(), ...(p.profile_url?.trim() ? { profile_url: p.profile_url.trim() } : {}),
      }));
      await api(`${base(ctx)}/platforms`, "PUT", { platforms });
      return { text: "Platforms saved." };
    },
    MEDIA_SET: async (ctx, a) => {
      const file = a.file;
      const prepared = await api(`${base(ctx)}/media/${a.kind}/uploads`, "POST", { filename: file.name, mime_type: file.type, size_bytes: file.size });
      const put = await fetch(prepared.url, { method: "PUT", headers: { "Content-Type": prepared.content_type }, body: file });
      if (!put.ok) fail("The upload failed. Try again.");
      await api(`${base(ctx)}/media/${a.kind}/uploads/${prepared.id}/complete`, "POST", {});
      await api(`${base(ctx)}/media/${a.kind}`, "PUT", { file_id: prepared.id });
      return { text: a.kind === "avatar" ? "Profile photo saved. It shows after the safety scan." : "Cover image saved. It shows after the safety scan." };
    },
    MEDIA_CLEAR: async (ctx, a) => {
      await api(`${base(ctx)}/media/${a.kind}`, "DELETE");
      return { text: "Removed.", tone: "warn" };
    },
    RATE_SUGGEST: async (ctx, a) => {
      const r = a.line;
      if (!r.deliverable_type?.trim()) fail("Say which deliverable the rate is for.");
      if (!(Number(r.amount) >= 0) || r.amount === "") fail("Enter the suggested amount.");
      await api(`${base(ctx)}/rate-suggestions`, "POST", {
        platform: r.platform || null, deliverable_type: r.deliverable_type.trim(), amount: String(r.amount), currency: r.currency,
        ...(r.note?.trim() ? { note: r.note.trim() } : {}),
      });
      return { text: "Suggestion sent. The creator accepts or rejects it." };
    },
    RATE_SUGGESTION_DECIDE: async (ctx, a) => {
      await api(`${base(ctx)}/rate-suggestions/${a.id}/decision`, "POST", { decision: a.accept ? "accepted" : "rejected" });
      return a.accept ? { text: "Accepted. Your rate card is updated." } : { text: "Suggestion rejected.", tone: "warn" };
    },
    RATE_SUGGESTION_WITHDRAW: async (ctx, a) => {
      await api(`${base(ctx)}/rate-suggestions/${a.id}/withdraw`, "POST", {});
      return { text: "Suggestion withdrawn.", tone: "warn" };
    },
    FINDWORK_BRIEF_SAVE: async (ctx, a) => {
      await api(`${base(ctx)}/saved-briefs/${a.briefId}`, a.saved ? "PUT" : "DELETE");
      return { text: a.saved ? "Brief saved for later." : "Removed from saved briefs.", tone: a.saved ? "ok" : "warn" };
    },
    EVENT_LEAVE: async (ctx, a) => {
      await api(`${base(ctx)}/events/${a.eventId}/leave`, "POST", {});
      return { text: "Registration cancelled. The host is told.", tone: "warn" };
    },
    COLLAB_DRAFT_SAVE: async (ctx, a) => {
      const text = a.text.trim();
      const title = text.length > 120 ? `${text.slice(0, 117)}...` : text;
      const message = text.length > 120 ? text : null;
      if (a.id) await api(`${base(ctx)}/collab-drafts/${a.id}`, "PATCH", { title, message });
      else await api(`${base(ctx)}/collab-drafts`, "POST", { to_creator_id: a.toId, title, ...(message ? { message } : {}) });
      return { text: "Draft saved. Only the creator can send it." };
    },
    COLLAB_DRAFT_SEND: async (ctx, a) => {
      await api(`${base(ctx)}/collab-drafts/${a.id}/send`, "POST", {});
      return { text: "Collaboration request sent." };
    },
    COLLAB_DRAFT_DISCARD: async (ctx, a) => {
      await api(`${base(ctx)}/collab-drafts/${a.id}`, "DELETE");
      return { text: "Draft discarded.", tone: "warn" };
    },
  };
}

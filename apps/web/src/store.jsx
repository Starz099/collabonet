// App state and the rules that change it. The reducer plays the server: it re-checks business rules
// (outreach lock, limits, split duties, funding gates) no matter what the UI allowed.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { CREATORS, CREATOR_ME, MANAGER_PEOPLE, ORG, PEOPLE, PEOPLE_LIST, ROLE_LABEL, TODAY, day, inr, seedState, creatorById } from "./lib/data.js";
import { authorize } from "./lib/perms.js";
import { canSendOutreach, cooldownBlocks, outreachChip } from "./lib/outreach.js";
import { aiMediate, allDeliverablesDone, allReleased, brandSigned, dealTotal, disputeEligibility, fundedAmount, heldAmount, latest, milestones, releaseFor } from "./lib/deal.js";

const KEY = "collabonet-demo-v4";
const SESSION_KEY = "collabonet-session-v3";
const nowIso = () => new Date().toISOString();
const MARKETING_CAP = 150000;

export function reduce(prev, a) {
  const s = structuredClone(prev);
  s.fail = false;
  const id = (p) => `${p}-${++s.seq}`;
  const find = (arr, x) => arr.find((i) => i.id === x);
  const toast = (text, tone = "ok") => { s.toast = { id: ++s.seq, text, tone }; };
  const fail = (text) => { s.fail = true; toast(text, "bad"); return s; };
  const actor = a.actor || {};
  const log = (text, dealId = null) => s.audit.unshift({ id: id("a"), t: nowIso(), dealId, actor: actor.name, role: actor.roleLabel, onBehalfOf: actor.onBehalfOf || null, text });
  const sys = (text) => ({ id: id("m"), from: "system", by: "CollaboNet", label: "", text, t: nowIso() });
  const deal = a.dealId ? find(s.deals, a.dealId) : null;
  const threadOf = (creatorId) => s.threads.find((t) => t.creatorId === creatorId && !t.kind);
  const brandPerson = actor.persona === "brand" ? PEOPLE_LIST.find((p) => p.id === actor.id) : null;

  function ensureThread(creatorId, contact, branch, source, note) {
    let t = threadOf(creatorId);
    if (!t) {
      t = { id: `T-${creatorId}`, creatorId, branch, contactId: contact.id, source, participants: [{ name: contact.name, label: `Brand contact, ${branch}` }], messages: [], notesBrand: [], notesCreator: [] };
      s.threads.push(t);
    } else {
      t.source = source;
      if (!t.participants.some((p) => p.name === contact.name)) t.participants.push({ name: contact.name, label: `Colleague, ${branch}` });
    }
    if (note) t.messages.push(sys(note));
    return t;
  }
  function openEngagement(creatorId, ownerPerson, source, note) {
    // Inbound is never blocked. The brief or event owner handles it, and an existing relationship
    // owner is added as a watcher in the same thread so the creator still hears one voice.
    const c = s.claims[creatorId];
    const hasOwner = c && ["engaged", "invited", "claimed"].includes(c.status) && c.ownerId && c.ownerId !== ownerPerson.id && (c.status !== "claimed" || c.until > Date.now());
    const t = ensureThread(creatorId, ownerPerson, ownerPerson.branch, source, note);
    if (hasOwner) {
      if (!c.watchers.includes(c.ownerName)) c.watchers.push(c.ownerName);
      if (!t.participants.some((p) => p.name === c.ownerName)) t.participants.push({ name: c.ownerName, label: `Relationship owner (watching), ${c.branch}` });
    } else {
      s.claims[creatorId] = { ...(c || { delegations: [], watchers: [] }), status: "engaged", ownerId: ownerPerson.id, ownerName: ownerPerson.name, branch: ownerPerson.branch };
    }
    return t;
  }
  const evCount = (e) => e.attendees.filter((x) => x.status === "confirmed").length;
  const refreshEventFull = (e) => { if (e.status === "published" && evCount(e) >= e.capacity) e.status = "full"; else if (e.status === "full" && evCount(e) < e.capacity) e.status = "published"; };
  const stateMsg = (d, text) => { const t = threadOf(d.creatorId); if (t) t.messages.push(sys(text)); };
  function applyOutcome(d, pct) {
    const amount = heldAmount(d);
    const toCreator = Math.round((amount * pct) / 100);
    d.settled = { toCreator, toBrand: amount - toCreator, pct };
    d.dispute.status = "resolved";
    d.dispute.outcome = d.settled;
    d.status = "completed";
    d.completedAt = nowIso();
    stateMsg(d, `Dispute resolved. ${inr(toCreator)} to the creator, ${inr(amount - toCreator)} back to the brand.`);
    log(`Dispute outcome applied: ${inr(toCreator)} to the creator`, d.id);
  }
  function startDispute(d, side, reason, by) {
    d.prevStatus = d.status;
    d.status = "disputed";
    d.dispute = { id: id("DS"), side, by, reason, status: "evidence", startedAt: nowIso(), evidence: { brand: [], creator: [] }, ai: null, decisions: { brand: null, creator: null }, outcome: null };
    stateMsg(d, `A dispute was raised by the ${side}. Funds are frozen and the evidence window is open.`);
    log(`Raised a dispute: ${reason}`, d.id);
  }
  function releaseNow(d, rel, byName) {
    rel.status = "released";
    rel.releasedBy = byName;
    rel.at = nowIso();
    const m = milestones(d).find((x) => x.id === rel.milestoneId);
    stateMsg(d, `${inr(rel.amount)} released for "${m?.label}" to the creator's payout account.`);
    log(`Released ${inr(rel.amount)} for ${m?.label}`, d.id);
  }

  switch (a.type) {
    case "CLEAR_TOAST": s.toast = null; return s;
    case "AUDIT_NOTE": log(a.text); return s;
    case "RESET": return { ...seedState(), fail: false };
    case "QUEUE": {
      s.confirmations.unshift({ id: id("cf"), label: a.label, by: actor.name, at: nowIso(), status: "pending", action: a.pending });
      toast("Sent to the creator for confirmation (Ask me first).", "warn");
      return s;
    }
    case "CONFIRM_DECIDE": {
      const cf = find(s.confirmations, a.confirmationId);
      if (!cf) return s;
      cf.status = a.approve ? "approved" : "declined";
      if (a.approve) {
        const out = reduce({ ...s, toast: null }, { ...cf.action, confirmed: true });
        if (out.fail) { cf.status = "failed"; toast(out.toast.text, "bad"); return s; }
        out.confirmations = s.confirmations;
        out.audit.unshift({ id: `a-${++out.seq}`, t: nowIso(), dealId: null, actor: actor.name, role: actor.roleLabel, onBehalfOf: null, text: `Confirmed ${cf.by}'s action: ${cf.label}` });
        out.toast = { id: ++out.seq, text: "Confirmed and applied.", tone: "ok" };
        return out;
      }
      toast("Declined. The manager is told.", "warn");
      return s;
    }
    case "ACCESS_REQUEST":
      s.accessRequests.unshift({ id: id("ar"), item: a.item, by: actor.name, at: nowIso() });
      log(`Asked the creator for access to ${a.item}`);
      toast("Request sent to the creator.");
      return s;

    // ---------- outreach ----------
    case "CLAIM": {
      const chip = outreachChip(s, a.creatorId, brandPerson);
      if (chip.kind === "cooldown" && (chip.scope === "brand" || (a.refId && chip.cooldownRef === a.refId))) return fail(chip.label + ".");
      if (chip.kind === "unassigned") return fail("This creator is in the reassignment queue.");
      if (["contacted", "engaged"].includes(chip.kind) && !chip.mine) return fail(`Refused: the owner is ${chip.ownerName}, ${chip.branch}. Ask them, or request a handoff.`);
      const c = s.claims[a.creatorId];
      if (!chip.mine) s.claims[a.creatorId] = { ...c, status: "claimed", ownerId: brandPerson.id, ownerName: brandPerson.name, branch: brandPerson.branch || "Org", until: Date.now() + ORG.claimMinutes * 60000 };
      else if (c.status === "claimed") c.until = Date.now() + ORG.claimMinutes * 60000;
      if (chip.kind === "past") toast(`Claimed. ${chip.claim.lastOwner} gets a courtesy notice.`);
      return s;
    }
    case "RELEASE_CLAIM": {
      const c = s.claims[a.creatorId];
      if (c && c.ownerId === actor.id && c.status === "claimed") s.claims[a.creatorId] = { ...c, status: c.cooldownUntil >= TODAY ? "cooldown" : "available", ownerId: null };
      return s;
    }
    case "CLAIM_MANY": {
      s.lastCheck = { conflicts: [], claimed: [] };
      for (const cid of a.creatorIds) {
        const chip = outreachChip(s, cid, brandPerson);
        const c = s.claims[cid];
        const coolBlock = chip.kind === "cooldown" && (chip.scope === "brand" || (a.refId && chip.cooldownRef === a.refId));
        if (!coolBlock && (chip.kind === "available" || chip.kind === "past" || chip.kind === "cooldown" || chip.mine)) {
          if (!chip.mine) s.claims[cid] = { ...c, status: "claimed", ownerId: brandPerson.id, ownerName: brandPerson.name, branch: brandPerson.branch || "Org", until: Date.now() + ORG.claimMinutes * 60000 };
          s.lastCheck.claimed.push(cid);
        } else s.lastCheck.conflicts.push({ creatorId: cid, reason: chip.label });
      }
      toast(s.lastCheck.conflicts.length ? `${s.lastCheck.claimed.length} free, ${s.lastCheck.conflicts.length} in conflict. Resolve conflicts first.` : `All ${s.lastCheck.claimed.length} are free to invite.`, s.lastCheck.conflicts.length ? "warn" : "ok");
      return s;
    }
    case "SEND_INVITES": {
      const src = a.kind === "brief" ? find(s.briefs, a.refId) : find(s.events, a.refId);
      if (!src) return fail("Pick a brief or event first.");
      if (a.kind === "brief" && src.status !== "open") return fail("Invites go out only from an open brief.");
      if (a.kind === "event" && !["published", "full"].includes(src.status)) return fail("Publish the event before inviting.");
      if (a.kind === "event" && src.mode !== "invite") return fail("Walk-in events are open to all. Invites are for invite-only events.");
      if (a.kind === "event" && brandPerson.role === "marketing" && src.ownerId !== brandPerson.id) return fail("Only the event owner invites to an invite-only event.");
      let sent = 0;
      const blocked = [];
      for (const cid of a.creatorIds) {
        const chip = outreachChip(s, cid, brandPerson);
        if (!canSendOutreach(s, cid, brandPerson, a.refId) || cooldownBlocks(s.claims[cid], a.refId)) { blocked.push(creatorById(cid).name); continue; }
        if (s.invites.some((i) => i.creatorId === cid && i.refId === a.refId && i.status === "invited")) continue;
        s.invites.unshift({ id: id("I"), creatorId: cid, kind: a.kind, refId: a.refId, fromId: brandPerson.id, fromName: brandPerson.name, branch: brandPerson.branch || "Org", status: "invited", sentAt: nowIso(), expires: day(7), message: a.message || "" });
        const c = s.claims[cid];
        if (c.status !== "engaged") s.claims[cid] = { ...c, status: "invited", ownerId: c.ownerId || brandPerson.id, ownerName: c.ownerName || brandPerson.name, branch: c.branch || brandPerson.branch };
        sent++;
        log(`Sent an invite to ${creatorById(cid).name} for ${src.title}`);
      }
      if (blocked.length) {
        toast(`${sent ? `Sent ${sent}. ` : ""}Not sent to ${blocked.join(", ")}: you do not hold the claim, or the creator declined this brief and is cooling down.`, "bad");
        s.fail = sent === 0;
        return s;
      }
      toast(`${sent} invite${sent === 1 ? "" : "s"} sent. Each creator sees one invite from Lumen.`);
      return s;
    }
    case "INVITE_WITHDRAW": {
      const inv = find(s.invites, a.inviteId);
      if (!inv || inv.status !== "invited") return s;
      inv.status = "withdrawn";
      const c = s.claims[inv.creatorId];
      if (c.status === "invited") s.claims[inv.creatorId] = { ...c, status: "available", ownerId: null, lastOwner: c.ownerName, lastBranch: c.branch };
      toast("Invite withdrawn. The claim is released.");
      return s;
    }
    case "INVITE_RESPOND": {
      const inv = find(s.invites, a.inviteId);
      if (!inv || inv.status !== "invited") return fail("This invite is no longer open.");
      if (inv.expires < TODAY) { inv.status = "expired"; return fail("This invite has expired."); }
      const cr = creatorById(inv.creatorId);
      const c = s.claims[inv.creatorId];
      if (!a.accept) {
        inv.status = "declined";
        // An existing engagement stays. Otherwise the whole brand cools down for 30 days.
        if (c.status !== "engaged") s.claims[inv.creatorId] = { ...c, status: "cooldown", ownerId: null, cooldownUntil: day(ORG.cooldownDays), cooldownRef: inv.refId, cooldownScope: a.notInterested ? "brand" : "brief", lastOwner: c.ownerName, lastBranch: c.branch };
        toast("Declined. The slot is released and the brand is told.", "warn");
        log(`Declined the invite to ${inv.kind} ${inv.refId}`);
        return s;
      }
      const src = inv.kind === "event" ? find(s.events, inv.refId) : find(s.briefs, inv.refId);
      const owner = PEOPLE_LIST.find((p) => p.id === inv.fromId);
      if (inv.kind === "event") {
        if (evCount(src) >= src.capacity) return fail("This event is full.");
        src.attendees.push({ creatorId: cr.id, status: "confirmed", via: "invite" });
        refreshEventFull(src);
      } else if (inv.kind === "brief") {
        const accepted = s.invites.filter((i) => i.refId === src.id && i.status === "accepted").length + s.applications.filter((x) => x.briefId === src.id && x.status === "accepted").length;
        if (accepted + 1 >= src.needed) src.status = "filled";
      }
      inv.status = "accepted";
      s.claims[cr.id] = { ...s.claims[cr.id], status: "engaged", ownerId: owner.id, ownerName: owner.name, branch: owner.branch };
      ensureThread(cr.id, owner, owner.branch, { kind: inv.kind, refId: src.id, title: src.title }, `${cr.name} accepted the invite to "${src.title}". Chat is open.`);
      log(`Accepted the invite to ${src.title}`);
      toast("Accepted. Chat is now open in your Inbox.");
      return s;
    }
    case "REQUEST_HANDOFF": {
      const c = s.claims[a.creatorId];
      if (a.mode === "notify") { if (!c.watchers.includes(actor.name)) c.watchers.push(actor.name); toast("You will be notified when this creator is free."); return s; }
      if (a.mode === "ask") { toast(`Asked ${c.ownerName}. They get a notification with your question.`); log(`Asked ${c.ownerName} about ${creatorById(a.creatorId).name}`); return s; }
      if (s.approvals.some((x) => x.status === "pending" && x.type === "handoff" && x.creatorId === a.creatorId && x.requesterId === actor.id && x.mode === a.mode)) return fail("You already have this request open.");
      s.approvals.unshift({ id: id("AP"), type: "handoff", status: "pending", refId: a.creatorId, creatorId: a.creatorId, mode: a.mode, briefId: a.briefId || null, title: `${a.mode === "delegation" ? "Delegation" : "Handoff"} request: ${creatorById(a.creatorId).name}`, detail: a.reason, branch: brandPerson.branch || "Org", requesterId: actor.id, requesterName: actor.name, ownerId: c.ownerId, at: nowIso() });
      toast(`Sent to ${c.ownerName}. No reply in 24 hours escalates to the Branch Manager, then the Brand Manager.`);
      return s;
    }
    case "FORCE_REASSIGN": {
      const to = PEOPLE_LIST.find((p) => p.id === a.toPersonId);
      const c = s.claims[a.creatorId];
      s.claims[a.creatorId] = { ...c, ownerId: to.id, ownerName: to.name, branch: to.branch || "Org", status: c.status === "claimed" || c.needsReassign ? "engaged" : c.status, needsReassign: false };
      const t = threadOf(a.creatorId);
      if (t) { t.contactId = to.id; if (!t.participants.some((p) => p.name === to.name)) t.participants.push({ name: to.name, label: `Brand contact, ${to.branch || "Org"}` }); }
      log(`Reassigned ${creatorById(a.creatorId).name} to ${to.name}`);
      toast(`Reassigned to ${to.name}. Logged.`);
      return s;
    }
    case "APPROVAL_DECIDE": {
      const ap = find(s.approvals, a.approvalId);
      if (!ap || ap.status !== "pending") return s;
      ap.status = a.approve ? "approved" : "rejected";
      ap.decidedBy = actor.name;
      ap.decidedAt = nowIso();
      if (a.approve) {
        if (ap.type === "release") {
          const d0 = find(s.deals, ap.refId);
          const r0 = find(d0.releases, ap.releaseId);
          if (r0.approverId === actor.id && r0.amount > ORG.splitDutyAbove) { ap.status = "pending"; return fail("The approver of a high-value milestone cannot also be its second approver."); }
          if (d0.status !== "active") { ap.status = "pending"; return fail("Funds are frozen or the deal is not active."); }
        }
        if (ap.type === "handoff") {
          const req = PEOPLE_LIST.find((p) => p.id === ap.requesterId);
          const c = s.claims[ap.creatorId];
          if (ap.mode === "delegation") {
            c.delegations.push({ briefId: ap.briefId, personId: req.id, name: req.name });
            toast(`${req.name} can now send outreach for ${ap.briefId}. ${c.ownerName} keeps the relationship.`);
          } else {
            s.claims[ap.creatorId] = { ...c, ownerId: req.id, ownerName: req.name, branch: req.branch };
            const t = threadOf(ap.creatorId);
            if (t) { t.contactId = req.id; if (!t.participants.some((p) => p.name === req.name)) t.participants.push({ name: req.name, label: `Brand contact, ${req.branch}` }); }
            toast(`Ownership moved to ${req.name}.`);
          }
        } else if (ap.type === "publish") {
          const b = find(s.briefs, ap.refId) || find(s.events, ap.refId);
          if (b) b.status = ap.refId.startsWith("E") ? "published" : "open";
          toast("Approved and published.");
        } else if (ap.type === "contract") {
          const d = find(s.deals, ap.refId);
          d.contract.pendingApproval = false; d.contract.turn = "creator"; d.status = "negotiating";
          stateMsg(d, `Contract version ${latest(d).v} was sent to ${creatorById(d.creatorId).name}.`);
          toast("Approved. The version goes to the creator.");
        } else if (ap.type === "release") {
          const d = find(s.deals, ap.refId);
          const rel = find(d.releases, ap.releaseId);
          releaseNow(d, rel, `${rel.requestedBy} and ${actor.name}`);
          toast("Second approval given. Funds released.");
        } else if (ap.type === "dispute") {
          const d = find(s.deals, ap.refId);
          if (d.status !== "active") { ap.status = "pending"; return fail("The deal is not active."); }
          startDispute(d, "brand", ap.detail, ap.requesterName);
          toast("Dispute confirmed. Funds are frozen.", "warn");
        }
        log(`Approved: ${ap.title}`, ap.type === "contract" || ap.type === "release" || ap.type === "dispute" ? ap.refId : null);
      } else {
        if (ap.type === "publish") { const b = find(s.briefs, ap.refId) || find(s.events, ap.refId); if (b) b.status = "draft"; }
        if (ap.type === "contract") { const d = find(s.deals, ap.refId); d.contract.pendingApproval = false; }
        if (ap.type === "release") { const d = find(s.deals, ap.refId); const rel = find(d.releases, ap.releaseId); rel.status = "ready"; }
        toast("Request rejected. The requester is told.", "warn");
        log(`Rejected: ${ap.title}`);
      }
      return s;
    }

    // ---------- briefs and events ----------
    case "BRIEF_SAVE": {
      const b = a.brief;
      if (b.id) Object.assign(find(s.briefs, b.id), b);
      else s.briefs.unshift({ ...b, id: id("B"), status: "draft", ownerId: brandPerson.id, ownerName: brandPerson.name, branch: b.branch || brandPerson.branch || "Mumbai", cap: brandPerson.role === "marketing" ? MARKETING_CAP : 1000000 });
      toast("Brief saved as a draft.");
      return s;
    }
    case "BRIEF_PUBLISH": {
      const b = find(s.briefs, a.briefId);
      if (brandPerson.role === "marketing" && b.budget > b.cap) {
        b.status = "pending_approval";
        s.approvals.unshift({ id: id("AP"), type: "publish", status: "pending", refId: b.id, title: `Publish brief: ${b.title}`, detail: `Budget ${inr(b.budget)} is above the drafter's cap of ${inr(b.cap)}.`, amount: b.budget, branch: b.branch, requesterId: actor.id, requesterName: actor.name, at: nowIso() });
        toast("Above your budget cap. Sent to a Branch or Brand Manager.", "warn");
      } else { b.status = "open"; toast("Brief published. It now shows in Find Work."); }
      log(`Published brief ${b.title}`);
      return s;
    }
    case "BRIEF_CLOSE": {
      const b = find(s.briefs, a.briefId);
      b.status = "closed";
      s.applications.filter((x) => x.briefId === b.id && x.status === "applied").forEach((x) => (x.status = "rejected"));
      s.invites.filter((x) => x.refId === b.id && x.status === "invited").forEach((x) => {
        x.status = "expired";
        const c = s.claims[x.creatorId];
        if (c.status === "invited") s.claims[x.creatorId] = { ...c, status: "available", ownerId: null };
      });
      toast("Brief closed. Open applications were rejected and pending invites expired.");
      log(`Closed brief ${b.title}`);
      return s;
    }
    case "EVENT_SAVE": {
      const e = a.event;
      if (e.id) Object.assign(find(s.events, e.id), e);
      else s.events.unshift({ ...e, id: id("E"), status: "draft", ownerId: brandPerson.id, ownerName: brandPerson.name, branch: e.branch || brandPerson.branch || "Mumbai", attendees: [] });
      toast("Event saved as a draft.");
      return s;
    }
    case "TASK_ADD": {
      const t = a.task || {};
      if (!t.title?.trim()) return fail("Give the task a title.");
      if (!/^\d{4}-\d{2}-\d{2}$/.test(t.date || "")) return fail("Pick a date for the task.");
      s.tasks = s.tasks || [];
      s.tasks.unshift({ id: id("TK"), title: t.title.trim(), date: t.date, time: t.time || "", note: (t.note || "").trim(), ownerId: actor.persona === "brand" ? actor.id : actor.creatorId, persona: actor.persona, byName: actor.name });
      toast("Task scheduled on your calendar.");
      return s;
    }
    case "TASK_DELETE": {
      s.tasks = (s.tasks || []).filter((x) => x.id !== a.taskId);
      toast("Task removed.");
      return s;
    }
    case "EVENT_PUBLISH": {
      const e = find(s.events, a.eventId);
      if (brandPerson.role === "marketing") {
        e.status = "pending_approval";
        s.approvals.unshift({ id: id("AP"), type: "publish", status: "pending", refId: e.id, title: `Publish event: ${e.title}`, detail: "Marketing drafts events. A Branch Manager or above publishes.", amount: 0, branch: e.branch, requesterId: actor.id, requesterName: actor.name, at: nowIso() });
        toast("Sent to a Branch Manager to publish.", "warn");
      } else { e.status = "published"; toast(e.mode === "walkin" ? "Event published in Find Work." : "Event published. Invitees see it in Invites & Applications."); }
      log(`Published event ${e.title}`);
      return s;
    }
    case "EVENT_CANCEL": {
      const e = find(s.events, a.eventId);
      e.status = "cancelled";
      s.invites.filter((x) => x.refId === e.id && x.status === "invited").forEach((x) => (x.status = "expired"));
      toast("Event cancelled. Attendees are notified.", "warn");
      return s;
    }
    case "EVENT_JOIN": {
      const e = find(s.events, a.eventId);
      if (!e || e.mode !== "walkin" || !["published", "full"].includes(e.status)) return fail("This event is not open to join.");
      if (e.attendees.some((x) => x.creatorId === a.creatorId && x.status !== "rejected")) return fail("You already joined.");
      const cr = creatorById(a.creatorId);
      if (!cr.verified) return fail("Walk-in events are for verified creators. Finish verification first.");
      if (e.approval) { e.attendees.push({ creatorId: cr.id, status: "pending", via: "walkin" }); toast("Request sent. The host approves or rejects."); return s; }
      if (evCount(e) >= e.capacity) return fail("This event is full.");
      e.attendees.push({ creatorId: cr.id, status: "confirmed", via: "walkin" });
      refreshEventFull(e);
      openEngagement(cr.id, PEOPLE_LIST.find((p) => p.id === e.ownerId), { kind: "event", refId: e.id, title: e.title }, `${cr.name} joined "${e.title}". Chat is open.`);
      toast("Spot confirmed. Chat is open in your Inbox.");
      return s;
    }
    case "EVENT_DECIDE": {
      const e = find(s.events, a.eventId);
      const at = e.attendees.find((x) => x.creatorId === a.creatorId && x.status === "pending");
      if (!at) return s;
      if (!a.approve) { at.status = "rejected"; toast("Rejected. The creator is told.", "warn"); return s; }
      if (evCount(e) >= e.capacity) return fail("The event is full.");
      at.status = "confirmed";
      refreshEventFull(e);
      const cr = creatorById(a.creatorId);
      openEngagement(cr.id, PEOPLE_LIST.find((p) => p.id === e.ownerId), { kind: "event", refId: e.id, title: e.title }, `${cr.name}'s spot at "${e.title}" is confirmed. Chat is open.`);
      toast("Spot confirmed. Chat opened.");
      return s;
    }

    // ---------- applications and network ----------
    case "APPLY": {
      const b = find(s.briefs, a.briefId);
      if (!b || b.status !== "open") return fail("This brief is not open.");
      if (s.applications.some((x) => x.briefId === b.id && x.creatorId === a.creatorId && ["applied", "accepted"].includes(x.status))) return fail("Already applied.");
      s.applications.unshift({ id: id("A"), creatorId: a.creatorId, briefId: b.id, pitch: a.pitch, rate: a.rate, status: "applied", at: nowIso(), by: actor.isManager ? actor.name : "creator" });
      log(`Applied to ${b.title}`);
      toast("Application sent.");
      return s;
    }
    case "APPLICATION_WITHDRAW": {
      const x = find(s.applications, a.applicationId);
      if (x && x.status === "applied") { x.status = "withdrawn"; toast("Application withdrawn.", "warn"); }
      return s;
    }
    case "APPLICATION_DECIDE": {
      const x = find(s.applications, a.applicationId);
      if (!x || x.status !== "applied") return s;
      const b = find(s.briefs, x.briefId);
      if (!a.accept) { x.status = "rejected"; toast("Application rejected.", "warn"); return s; }
      x.status = "accepted";
      const owner = PEOPLE_LIST.find((p) => p.id === b.ownerId);
      const cr = creatorById(x.creatorId);
      openEngagement(cr.id, owner, { kind: "brief", refId: b.id, title: b.title }, `${cr.name}'s application to "${b.title}" was accepted. Chat is open.`);
      const accepted = s.applications.filter((y) => y.briefId === b.id && y.status === "accepted").length + s.invites.filter((i) => i.refId === b.id && i.status === "accepted").length;
      if (accepted >= b.needed) b.status = "filled";
      log(`Accepted ${cr.name}'s application to ${b.title}`);
      toast("Accepted. Chat is open. Use Propose contract in the thread.");
      return s;
    }
    case "COLLAB_REQUEST": {
      if (s.collab.requests.some((r) => r.fromId === a.fromId && r.toId === a.toId && r.status === "pending")) return fail("A request is already pending.");
      s.collab.requests.unshift({ id: id("CR"), fromId: a.fromId, toId: a.toId, text: a.text, status: "pending", at: nowIso() });
      toast("Collaboration request sent.");
      return s;
    }
    case "COLLAB_DECIDE": {
      const r = find(s.collab.requests, a.requestId);
      if (!r || r.status !== "pending") return s;
      r.status = a.accept ? "accepted" : "declined";
      if (a.accept) {
        s.collab.connections.push(r.fromId);
        s.collab.collabs.unshift({ id: id("CB"), withId: r.fromId, title: r.text, status: "active", at: nowIso() });
        s.threads.push({ id: `T-cc-${r.fromId}`, kind: "collab", creatorId: r.toId, withId: r.fromId, source: { kind: "collab", title: "Collaboration request" }, participants: [], messages: [sys("Request accepted. Chat is open.")], notesBrand: [], notesCreator: [] });
        toast("Connected. Chat is open.");
      } else toast("Declined.", "warn");
      return s;
    }

    // ---------- chat ----------
    case "MESSAGE": {
      const t = find(s.threads, a.threadId);
      if (!t || (!a.text?.trim() && !a.media)) return s;
      const label = actor.persona === "brand" ? `${actor.roleLabel}, ${actor.branch || "Org"}` : actor.isManager ? "Manager, on behalf of creator" : "Creator";
      t.messages.push({ id: id("m"), from: actor.persona, by: actor.name, label, text: (a.text || "").trim(), kind: a.kind || "text", media: a.media || null, pinned: false, t: nowIso() });
      if (actor.persona === "brand" && !t.participants.some((p) => p.name === actor.name)) t.participants.push({ name: actor.name, label: `${actor.roleLabel}, ${actor.branch || "Org"}` });
      return s;
    }
    case "TOAST": toast(a.text, a.tone || "bad"); return s;
    case "PIN_MESSAGE": {
      const t = find(s.threads, a.threadId);
      const m = t?.messages.find((x) => x.id === a.messageId);
      if (!m || m.from === "system") return s;
      if (!m.pinned && t.messages.filter((x) => x.pinned).length >= 3) return fail("You can pin up to 3 messages. Unpin one first.");
      m.pinned = !m.pinned;
      m.pinnedBy = m.pinned ? actor.name : null;
      toast(m.pinned ? "Message pinned" : "Message unpinned", "ok");
      return s;
    }
    case "NOTE": {
      const t = find(s.threads, a.threadId);
      (a.side === "brand" ? t.notesBrand : t.notesCreator).push({ id: id("n"), by: actor.name, text: a.text, t: nowIso() });
      return s;
    }

    // ---------- contract ----------
    case "DEAL_CREATE": {
      const t = find(s.threads, a.threadId);
      const terms = a.terms;
      const d = {
        id: `D-${1000 + ++s.seq}`, creatorId: t.creatorId, title: terms.title, branch: t.branch, ownerId: brandPerson.id, ownerName: brandPerson.name, backupName: "Meera Iyer", participants: [brandPerson.id, t.contactId], source: t.source, status: "draft", fundMode: "full", managerOnDeal: [],
        contract: { versions: [{ v: 1, by: "brand", at: nowIso(), total: terms.total, deliverables: terms.deliverables, milestones: terms.milestones, rounds: terms.rounds, payee: "Creator's verified payout account", note: terms.note || "First draft, prefilled from the brief and chat." }], turn: "brand", pendingApproval: false, accepted: false, locked: false, signatures: { creator: null, brand: [] }, changeRequests: [] },
        deliverables: [], releases: [], dispute: null, reviews: { brand: null, creator: null }, completedAt: null,
      };
      s.deals.unshift(d);
      log(`Opened a deal room for ${creatorById(t.creatorId).name}, prefilled from ${t.source.title}`, d.id);
      toast("Deal room opened, prefilled from the brief and chat.");
      s.lastDealId = d.id;
      return s;
    }
    case "CONTRACT_SEND": {
      if (!deal || !["draft", "negotiating"].includes(deal.status)) return fail("This contract is locked.");
      if (deal.contract.pendingApproval) return fail("This version is waiting for internal approval.");
      if (deal.status === "negotiating" && deal.contract.turn !== "brand") return fail("It is the creator's turn to respond.");
      const terms = a.terms;
      const v = { v: deal.status === "draft" ? 1 : latest(deal).v + 1, by: "brand", at: nowIso(), total: terms.total, deliverables: terms.deliverables, milestones: terms.milestones, rounds: terms.rounds, payee: "Creator's verified payout account", note: terms.note || "" };
      if (deal.status === "draft") deal.contract.versions[0] = v; else deal.contract.versions.push(v);
      const limit = brandPerson.limits.approval;
      if (v.total > limit) {
        deal.contract.pendingApproval = true;
        deal.status = "draft";
        s.approvals.unshift({ id: id("AP"), type: "contract", status: "pending", refId: deal.id, title: `Approve contract: ${deal.title}`, detail: `Total ${inr(v.total)} is above ${actor.name}'s approval limit of ${inr(limit)}.`, amount: v.total, branch: deal.branch, requesterId: actor.id, requesterName: actor.name, at: nowIso() });
        toast("Above your approval limit. Sent for internal approval first.", "warn");
        return s;
      }
      deal.contract.turn = "creator"; deal.status = "negotiating"; deal.contract.pendingApproval = false;
      stateMsg(deal, `Contract version ${v.v} was sent to ${creatorById(deal.creatorId).name}.`);
      log(`Sent contract version ${v.v}`, deal.id);
      toast("Version sent to the creator.");
      return s;
    }
    case "CONTRACT_COUNTER": {
      if (!deal || deal.status !== "negotiating" || deal.contract.turn !== "creator") return fail("It is not the creator's turn.");
      const prev = latest(deal);
      const terms = a.terms;
      const same = terms.total === prev.total && terms.rounds === prev.rounds && JSON.stringify(terms.deliverables) === JSON.stringify(prev.deliverables);
      if (same) return fail("Change at least one term to counter. Otherwise accept the version.");
      deal.contract.versions.push({ v: prev.v + 1, by: "creator", at: nowIso(), total: terms.total, deliverables: terms.deliverables, milestones: terms.milestones, rounds: terms.rounds, payee: prev.payee, note: terms.note || "" });
      deal.contract.turn = "brand";
      stateMsg(deal, `${creatorById(deal.creatorId).name} countered with version ${prev.v + 1}.`);
      log(`Countered with version ${prev.v + 1}`, deal.id);
      toast("Counter sent to the brand.");
      return s;
    }
    case "CONTRACT_ACCEPT": {
      if (!deal || deal.status !== "negotiating") return fail("Nothing to accept.");
      const lv = latest(deal);
      const side = actor.persona;
      if (lv.by === side || deal.contract.turn !== side) return fail("You can only accept the other side's version.");
      if (side === "brand" && lv.total > actor.limits.approval) return fail(`${inr(lv.total)} is above your approval limit of ${inr(actor.limits.approval)}. A Branch or Brand Manager accepts this version.`);
      deal.status = "signing";
      deal.contract.accepted = true;
      deal.deliverables = lv.deliverables.map((d) => ({ id: d.id, title: d.title, due: d.due, status: "not_started", criteria: "Matches the brief, brand tag and link present, no competing brand shown.", submissions: [], comments: [], revisionsUsed: 0, milestoneId: lv.milestones.find((m) => m.deliverableId === d.id)?.id }));
      stateMsg(deal, `Version ${lv.v} accepted. Both sides now sign.`);
      log(`Accepted contract version ${lv.v}`, deal.id);
      toast("Accepted. Now both sides sign.");
      return s;
    }
    case "SIGN_CREATOR": {
      if (!deal || deal.status !== "signing") return fail("The contract is not ready to sign.");
      if (deal.contract.signatures.creator) return fail("Already signed.");
      const m = actor.isManager ? s.creatorSettings.managers.find((x) => x.key === actor.key) : null;
      if (m && dealTotal(deal) > m.toggles.signCap) return fail(`Above the delegated signing cap of ${inr(m.toggles.signCap)}. The creator signs this one.`);
      deal.contract.signatures.creator = { by: actor.name, capacity: m ? `Manager with delegated signing, on behalf of creator (cap ${inr(m.toggles.signCap)})` : "Creator", at: nowIso() };
      log("Signed the contract", deal.id);
      afterSign(deal);
      return s;
    }
    case "SIGN_BRAND": {
      if (!deal || deal.status !== "signing") return fail("The contract is not ready to sign.");
      const sigs = deal.contract.signatures.brand;
      if (sigs.some((x) => x.by === actor.name)) return fail("You already signed. A second signatory signs above the signing limit.");
      if (brandSigned(deal)) return fail("The brand has already signed.");
      const total = dealTotal(deal);
      if (actor.limits.signing <= 0) return fail("You have no signing limit.");
      sigs.push({ by: actor.name, capacity: sigs.length ? "Second signatory, above signing limit" : `Authorized signatory, ${actor.branch || "Org"}`, at: nowIso(), limit: actor.limits.signing === Infinity ? null : actor.limits.signing });
      log(`Signed for the brand as ${sigs[sigs.length - 1].capacity}`, deal.id);
      if (!brandSigned(deal)) toast(`${inr(total)} is above your signing limit of ${inr(actor.limits.signing)}. A second signatory must sign.`, "warn");
      afterSign(deal);
      return s;
    }
    case "FUND": {
      if (!deal || !["pending_funding", "active"].includes(deal.status)) return fail("Funding opens once both sides have signed.");
      const ms = latest(deal).milestones;
      const todo = a.milestoneId ? ms.filter((m) => m.id === a.milestoneId && !m.funded) : ms.filter((m) => !m.funded);
      if (!todo.length) return fail("Nothing left to fund.");
      const target = a.mode === "milestone" ? [todo[0]] : todo;
      target.forEach((m) => (m.funded = true));
      const amt = target.reduce((n, m) => n + m.amount, 0);
      deal.fundMode = a.mode;
      log(`Placed a protected payment hold of ${inr(amt)}`, deal.id);
      if (deal.status === "pending_funding") {
        deal.status = "active";
        stateMsg(deal, `Protected payment hold of ${inr(amt)} is in place. The deal is now Active.`);
        toast("Funded. The deal is Active. Due dates are on the calendar.");
      } else toast(`Held ${inr(amt)} for the next milestone.`);
      return s;
    }
    case "DELIVERABLE_START": {
      const d = deal.deliverables.find((x) => x.id === a.deliverableId);
      if (deal.status === "active" && d.status === "not_started") d.status = "in_progress";
      return s;
    }
    case "SUBMIT_DELIVERABLE": {
      const d = deal?.deliverables.find((x) => x.id === a.deliverableId);
      if (!d || deal.status !== "active") return fail("Deliverables open when the deal is Active.");
      if (!["not_started", "in_progress", "changes_requested"].includes(d.status)) return fail("This deliverable is already with the brand.");
      if (!a.link.trim()) return fail("Add a file link.");
      d.submissions.push({ id: id("S"), link: a.link, note: a.note, at: nowIso(), by: actor.name + (actor.isManager ? " (Manager)" : "") });
      d.status = "submitted";
      stateMsg(deal, `${creatorById(deal.creatorId).name} submitted "${d.title}".`);
      log(`Submitted deliverable: ${d.title}`, deal.id);
      toast("Submitted. The brand is notified.");
      return s;
    }
    case "REVIEW_DELIVERABLE": {
      const d = deal?.deliverables.find((x) => x.id === a.deliverableId);
      if (!d || deal.status !== "active") return fail("The deal is not active.");
      if (a.decision === "open") { if (d.status === "submitted") d.status = "under_review"; return s; }
      if (!["submitted", "under_review"].includes(d.status)) return fail("Nothing to review.");
      if (a.decision === "approve") {
        d.status = "approved"; d.approvedBy = actor.name; d.approvedById = actor.id;
        const m = milestones(deal).find((x) => x.id === d.milestoneId);
        if (m) deal.releases.push({ id: id("R"), milestoneId: m.id, amount: m.amount, status: "ready", approverId: actor.id, approverName: actor.name });
        log(`Approved deliverable: ${d.title}`, deal.id);
        toast("Approved. Release is a separate step in Payments.");
      } else {
        if (d.revisionsUsed >= latest(deal).rounds) return fail("The included revision rounds are used up. You can approve, or raise a dispute.");
        d.revisionsUsed += 1; d.status = "changes_requested";
        d.comments.push({ id: id("c"), by: actor.name, text: a.comment || "Please revise.", t: nowIso() });
        stateMsg(deal, `Changes requested on "${d.title}" (round ${d.revisionsUsed} of ${latest(deal).rounds}).`);
        log(`Requested changes on ${d.title}`, deal.id);
        toast("Changes requested. The creator is notified.");
      }
      return s;
    }
    case "RELEASE": {
      const rel = deal?.releases.find((r) => r.milestoneId === a.milestoneId);
      if (!rel || rel.status !== "ready") return fail("Approve the deliverable first.");
      if (deal.status !== "active") return fail("Funds are frozen.");
      const m = milestones(deal).find((x) => x.id === rel.milestoneId);
      if (!m.funded) return fail("This milestone is not funded yet.");
      const high = rel.amount > actor.limits.release || (rel.amount > ORG.splitDutyAbove && rel.approverId === actor.id);
      if (high) {
        rel.status = "awaiting_second"; rel.requestedBy = actor.name; rel.requestedById = actor.id;
        s.approvals.unshift({ id: id("AP"), type: "release", status: "pending", refId: deal.id, releaseId: rel.id, title: `Second approval: release ${inr(rel.amount)} for ${deal.title}`, detail: rel.approverId === actor.id && rel.amount <= actor.limits.release ? "The approver cannot be the only releaser of a high-value milestone." : `Above ${actor.name}'s release limit of ${inr(actor.limits.release)}.`, amount: rel.amount, branch: deal.branch, requesterId: actor.id, requesterName: actor.name, at: nowIso() });
        toast("Needs a second approver (Finance or Brand Manager).", "warn");
        return s;
      }
      releaseNow(deal, rel, actor.name);
      toast("Released to the creator's payout account.");
      return s;
    }
    case "DEAL_COMPLETE": {
      if (deal.status !== "active") return fail("Only an active deal can be completed.");
      if (!allDeliverablesDone(deal) || !allReleased(deal)) return fail("Resolve every deliverable and release every milestone first.");
      deal.status = "completed"; deal.completedAt = nowIso();
      stateMsg(deal, "Deal marked complete. Feedback and reviews are open.");
      log("Marked the deal complete", deal.id);
      toast("Deal complete. Both sides can leave a review.");
      return s;
    }

    // ---------- dispute ----------
    case "DISPUTE_RAISE": {
      const el = disputeEligibility(deal);
      if (!el.ok) return fail(el.reason);
      if (!a.reason?.trim()) return fail("Describe the problem.");
      if (actor.persona === "creator") { startDispute(deal, "creator", a.reason, actor.name); toast("Dispute raised. Funds are frozen.", "warn"); return s; }
      if (["owner", "brand_manager"].includes(actor.role)) { startDispute(deal, "brand", a.reason, actor.name); toast("Dispute raised. Funds are frozen.", "warn"); return s; }
      s.approvals.unshift({ id: id("AP"), type: "dispute", status: "pending", refId: deal.id, title: `Confirm dispute: ${deal.title}`, detail: a.reason, amount: 0, branch: deal.branch, requesterId: actor.id, requesterName: actor.name, at: nowIso() });
      toast("Dispute requested. A manager confirms before funds freeze.", "warn");
      return s;
    }
    case "DISPUTE_EVIDENCE": {
      if (deal.dispute?.status !== "evidence") return fail("The evidence window is closed.");
      deal.dispute.evidence[a.side].push({ id: id("ev"), by: actor.name, text: a.text, t: nowIso() });
      toast("Evidence added.");
      return s;
    }
    case "DISPUTE_AI": {
      if (deal.dispute?.status !== "evidence") return s;
      deal.dispute.ai = aiMediate(deal, threadOf(deal.creatorId));
      deal.dispute.status = deal.dispute.ai.auto ? "recommended" : "panel";
      toast(deal.dispute.ai.auto ? "The AI mediator scored both sides." : "Low confidence or high amount. Sent to the human review panel.", deal.dispute.ai.auto ? "ok" : "warn");
      log("Evidence window closed. The AI mediator reviewed the case.", deal.id);
      return s;
    }
    case "DISPUTE_DECIDE": {
      if (deal.dispute?.status !== "recommended") return fail("There is no recommendation to answer.");
      if (actor.role === "branch_manager" && deal.dispute.ai.amount > actor.limits.approval) return fail("This amount is above the Branch Manager's limit. A Brand Manager or Owner answers.");
      deal.dispute.decisions[a.side] = a.accept;
      const d = deal.dispute.decisions;
      if (d.brand === false || d.creator === false) { deal.dispute.status = "panel"; toast("Rejected. A human review panel decides.", "warn"); }
      else if (d.brand && d.creator) { applyOutcome(deal, deal.dispute.ai.creatorPct); toast("Both accepted. Outcome applied."); }
      else toast("Recorded. Waiting for the other side.");
      return s;
    }
    case "DISPUTE_PANEL": {
      if (deal.dispute?.status !== "panel") return s;
      deal.dispute.ai = deal.dispute.ai || aiMediate(deal, threadOf(deal.creatorId));
      deal.dispute.panel = { at: nowIso(), pct: deal.dispute.ai.creatorPct };
      applyOutcome(deal, deal.dispute.ai.creatorPct);
      toast("Panel decision applied. It is final for both sides.");
      return s;
    }
    case "REVIEW_SUBMIT": {
      if (!["completed", "closed"].includes(deal.status)) return fail("Reviews open when the deal ends.");
      if (deal.reviews[a.side]) return fail("Already submitted.");
      deal.reviews[a.side] = { rating: a.rating, text: a.text, at: nowIso(), by: a.side === "brand" ? `${ORG.name}, ${deal.branch}` : creatorById(deal.creatorId).name };
      if (deal.reviews.brand && deal.reviews.creator) { deal.status = "closed"; toast("Both reviews are in. Revealed together."); }
      else toast("Review saved. It is revealed when the other side submits.");
      log("Submitted a review", deal.id);
      return s;
    }

    // ---------- team (brand) ----------
    case "TEAM_ADD_MEMBER": {
      const rank = { owner: 5, brand_manager: 4, branch_manager: 3, marketing: 2, finance: 2, viewer: 1 };
      if (rank[a.role] > rank[actor.role]) return fail("You cannot grant a role above your own.");
      if (actor.role === "branch_manager" && !["marketing", "viewer"].includes(a.role)) return fail("A Branch Manager adds Marketing and Viewer members of their own branch only.");
      s.members.push({ id: id("p"), name: a.name, role: a.role, branch: actor.role === "branch_manager" ? actor.branch : a.branch, customRole: null, status: "invited" });
      log(`Invited ${a.name} as ${ROLE_LABEL[a.role]}`);
      toast("Invite sent. Role changes need 2FA and alert the Owners.");
      return s;
    }
    case "TEAM_SET_ROLE": {
      const rank = { owner: 5, brand_manager: 4, branch_manager: 3, marketing: 2, finance: 2, viewer: 1 };
      const m = find(s.members, a.memberId);
      if (m.role === "owner" && actor.role !== "owner") return fail("Only an Owner changes an Owner.");
      if (m.role === "owner" && s.members.filter((x) => x.role === "owner" && x.status === "active").length < 2) return fail("Keep at least two Owners. Add a second Owner first.");
      if (rank[a.role] > rank[actor.role]) return fail("You cannot grant a role above your own.");
      if (actor.role === "branch_manager" && (m.branch !== actor.branch || !["marketing", "viewer"].includes(a.role))) return fail("A Branch Manager manages Marketing and Viewer members of their own branch only.");
      m.role = a.role; m.customRole = a.customRole || null;
      log(`Changed ${m.name}'s role to ${a.customRole || ROLE_LABEL[a.role]}`);
      toast("Role updated. Logged and the Owners are alerted.");
      return s;
    }
    case "TEAM_OFFBOARD": {
      const m = find(s.members, a.memberId);
      if (m.role === "owner") return fail("Owners cannot be removed except by another Owner, and at least two must remain.");
      m.status = "suspended";
      let moved = 0;
      Object.entries(s.claims).forEach(([cid, c]) => { if (c.ownerId === m.id) { s.claims[cid] = { ...c, needsReassign: true, ownerName: "Unassigned" }; moved++; } });
      log(`Suspended ${m.name}. ${moved} engagements moved to the reassignment queue.`);
      toast(`${m.name} suspended. Sessions ended, ${moved} engagement${moved === 1 ? "" : "s"} queued for reassignment.`, "warn");
      return s;
    }
    case "CUSTOM_ROLE_SAVE": {
      if (!a.name.trim()) return fail("Name the role.");
      s.customRoles.push({ id: id("cr"), name: a.name, perms: a.perms });
      toast(`Custom role "${a.name}" created.`);
      return s;
    }

    // ---------- creator side ----------
    case "MANAGER_INVITE": {
      s.creatorSettings.managers.push({ key: id("manager_new"), name: a.name, preset: a.preset, status: "invited", toggles: { amounts: false, earnings: false, disputes: false, delegatedSigning: false, signCap: 100000, askFirst: false } });
      toast("Invite sent. The manager is verified before they get access.");
      return s;
    }
    case "MANAGER_REVOKE": {
      const m = s.creatorSettings.managers.find((x) => x.key === a.key);
      m.status = "revoked";
      s.threads.filter((t) => !t.kind && t.creatorId === CREATOR_ME).forEach((t) => t.messages.push(sys(`The creator's contact changed. ${m.name} no longer acts for them.`)));
      toast(`${m.name} revoked. Sessions ended and pending actions frozen. Running deals continue with you.`, "warn");
      return s;
    }
    case "MANAGER_SETTINGS": {
      const m = s.creatorSettings.managers.find((x) => x.key === a.key);
      if (a.preset) m.preset = a.preset;
      if (a.toggles) m.toggles = { ...m.toggles, ...a.toggles };
      return s;
    }
    case "ROUTING": s.creatorSettings.routing = a.value; return s;
    case "PAYOUT_CHANGE": {
      s.creatorSettings.payout = { account: a.account, cooldownUntil: day(2) };
      toast("Payout account changed. A 48 hour cooling-off applies and an alert was sent.", "warn");
      return s;
    }
    case "PROFILE_SAVE": Object.assign(s.creatorSettings.profile, a.patch); toast("Media Kit saved."); return s;
    case "RATES_SAVE": Object.assign(s.creatorSettings.profile, { rates: a.rates, floor: a.floor }); toast("Rates saved."); return s;
    default: return s;
  }

  function afterSign(d) {
    if (d.contract.signatures.creator && brandSigned(d)) {
      d.contract.locked = true;
      d.status = "pending_funding";
      stateMsg(d, "Both sides signed. Signed snapshot locked. Waiting for the protected payment hold.");
      toast("Signed by both sides. The deal is pending funding.");
    } else if (!toastIsWarn()) toast("Signature recorded.");
  }
  function toastIsWarn() { return s.toast?.tone === "warn"; }
}

// ---------------- provider ----------------
const Ctx = createContext(null);
export const useApp = () => useContext(Ctx);

export function buildActor(state, session) {
  if (session.persona === "brand") {
    const p = session.person;
    return { persona: "brand", id: p.id, name: p.name, role: p.role, roleLabel: ROLE_LABEL[p.role], branch: p.branch, flags: p.flags, limits: p.limits, onBehalfOf: ORG.name };
  }
  const cr = creatorById(CREATOR_ME);
  if (!session.isManager) return { persona: "creator", id: "c1", creatorId: "c1", name: cr.name, roleLabel: "Creator", isManager: false };
  const m = MANAGER_PEOPLE[session.key];
  const preset = state.creatorSettings.managers.find((x) => x.key === session.key)?.preset || m.preset;
  return { persona: "creator", id: m.id, creatorId: "c1", key: session.key, name: m.name, roleLabel: `Manager (${preset})`, isManager: true, onBehalfOf: cr.name };
}

export function sessionFor(key) {
  if (PEOPLE[key]) return { key, persona: "brand", person: PEOPLE[key], isManager: false };
  if (MANAGER_PEOPLE[key]) return { key, persona: "creator", creatorId: CREATOR_ME, isManager: true, person: MANAGER_PEOPLE[key] };
  if (key === "creator") return { key, persona: "creator", creatorId: CREATOR_ME, isManager: false, person: { name: creatorById(CREATOR_ME).name } };
  return null;
}

export function AppProvider({ children }) {
  const [state, setState] = useState(() => {
    try { const raw = localStorage.getItem(KEY); if (raw) return { ...seedState(), ...JSON.parse(raw), toast: null }; } catch { /* ignore */ }
    return seedState();
  });
  const [sessionKey, setSessionKey] = useState(() => localStorage.getItem(SESSION_KEY) || "");
  const [branchView, setBranchView] = useState("All branches");
  const ref = useRef(state);
  ref.current = state;

  useEffect(() => { try { localStorage.setItem(KEY, JSON.stringify({ ...state, toast: null })); } catch { /* ignore */ } }, [state]);
  useEffect(() => { if (sessionKey) localStorage.setItem(SESSION_KEY, sessionKey); else localStorage.removeItem(SESSION_KEY); }, [sessionKey]);
  useEffect(() => {
    if (!state.toast) return;
    const t = setTimeout(() => commit(reduce(ref.current, { type: "CLEAR_TOAST" })), 4200);
    return () => clearTimeout(t);
  }, [state.toast]);

  const commit = (next) => { ref.current = next; setState(next); };
  const session = useMemo(() => {
    const base = sessionFor(sessionKey);
    if (!base) return null;
    if (base.persona === "brand" && base.person.scope === "branch") return { ...base, branch: base.person.branch };
    return { ...base, branch: base.persona === "brand" ? branchView : null };
  }, [sessionKey, branchView]);

  // Run an action through the server-side checks. Returns true when it was applied.
  const act = useCallback((type, payload = {}) => {
    const cur = ref.current;
    if (!session) return false;
    const actorObj = buildActor(cur, session);
    const action = { type, ...payload, actor: actorObj };
    const auth = authorize(cur, session, action);
    if (!auth.ok) { commit({ ...cur, toast: { id: Date.now(), text: auth.reason, tone: "bad" } }); return false; }
    if (auth.queue && !payload.confirmed) {
      const { actor: _a, ...pending } = action;
      commit(reduce(cur, { type: "QUEUE", actor: actorObj, label: payload.label || type, pending: { ...pending, actor: actorObj } }));
      return false;
    }
    const next = reduce(cur, action);
    commit(next);
    return !next.fail;
  }, [session]);

  const value = useMemo(() => ({
    state, session, act, branchView, setBranchView,
    signIn: setSessionKey, signOut: () => setSessionKey(""),
    reset: () => commit(reduce(ref.current, { type: "RESET" })),
    getState: () => ref.current,
    actor: session ? buildActor(state, session) : null,
  }), [state, session, act, branchView]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export { CREATORS, fundedAmount };

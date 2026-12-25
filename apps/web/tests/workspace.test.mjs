import test from "node:test";
import assert from "node:assert/strict";
import * as A from "../src/features/workspace/adapters.js";
import { fundingStatus, heldAmount } from "../src/lib/deal.js";

const version = (over = {}) => ({
  id: "v1", version_no: 1, status: "sent", authored_by_party: "brand", total_amount: "30000.00", currency: "INR",
  revision_rounds_included: 2, content_hash: "ab".repeat(32), sent_at: "2026-12-20T10:00:00Z",
  milestones: [{ id: "cm1", position: 1, title: "Reel approved", amount: "30000.00", due_at: "2027-01-10T12:00:00Z" }],
  deliverables: [{ id: "cd1", position: 1, title: "Reel", due_at: "2027-01-10T12:00:00Z", milestone_id: "cm1" }],
  ...over,
});
const room = (over = {}) => ({
  id: "d1", deal_number: "DL-1001", org_id: "o1", organization_name: "Lumen Beverages", branch: "Delhi", branch_id: "b1",
  creator_id: "c1", creator_name: "Farhan Ali", title: "Street", source: "brief", source_brief_id: "br1", source_title: "Street Food",
  status: "negotiating", funding_status: "unfunded", owner_member_id: "m1", owner_name: "Aman", thread_id: "t1",
  current_version_id: "v1", party: "brand", versions: [version()], milestones: [], deliverables: [], holds: [], releases: [],
  signatures: [], participants: [{ party: "brand", org_member_id: "m1" }], ...over,
});

test("a sent brand version is the creator's turn, with positional deliverable ids for diffs", () => {
  const d = A.deal(room());
  assert.equal(d.status, "negotiating");
  assert.equal(d.contract.turn, "creator");
  assert.equal(d.number, "DL-1001");
  const v = d.contract.versions[0];
  assert.equal(v.total, 30000);
  assert.deepEqual(v.deliverables.map((x) => x.id), ["DL-1"]);
  assert.equal(v.milestones[0].deliverableId, "DL-1");
  assert.equal(v.contentHash, "ab".repeat(32));
  assert.deepEqual(d.participants, ["m1"]);
});

test("an unsent first draft shows as a draft on the brand's turn, and pending approval is flagged", () => {
  assert.equal(A.deal(room({ versions: [version({ status: "draft", sent_at: null })] })).status, "draft");
  const pending = A.deal(room({ versions: [version({ status: "pending_internal_approval", sent_at: null })] }));
  assert.equal(pending.status, "draft");
  assert.equal(pending.contract.pendingApproval, true);
  const none = A.deal(room({ status: "draft", versions: [], current_version_id: null }));
  assert.equal(none.contract.versions.length, 1, "pages always get a version to read");
  assert.equal(none.status, "draft");
});

test("signing maps to the signing stage and a missing second signatory blocks brandSigned", () => {
  const accepted = version({ status: "accepted" });
  const signatures = [
    { party: "creator", capacity: "creator", signer_name: "Farhan Ali", signed_at: "2026-12-21T10:00:00Z", version_id: "v1" },
    { party: "brand", capacity: "authorized_signatory", signer_name: "Bela", signed_at: "2026-12-21T11:00:00Z", version_id: "v1" },
  ];
  const d = A.deal(room({ status: "pending_signature", versions: [accepted], signatures }));
  assert.equal(d.status, "signing");
  assert.equal(d.contract.signatures.creator.by, "Farhan Ali");
  assert.equal(d.contract.signatures.brand[0].limit, 0, "accepted but unsigned with both parties signed means a second signatory is needed");
  const justCreator = A.deal(room({ status: "pending_signature", versions: [accepted], signatures: [signatures[0]] }));
  assert.equal(justCreator.contract.signatures.brand.length, 0);
});

test("live milestones drive funding, ready releases and paid releases", () => {
  const signed = version({ status: "signed" });
  const base = {
    status: "active", funding_status: "held", signed_version_id: "v1", versions: [signed],
    milestones: [{ id: "lm1", position: 1, title: "Reel approved", amount: "6000.00", status: "pending" },
                 { id: "lm2", position: 2, title: "Story approved", amount: "4000.00", status: "pending" }],
    deliverables: [
      { id: "ld1", milestone_id: "lm1", position: 1, title: "Reel", status: "approved", approved_by_name: "Riya", approved_by_member_id: "m1",
        submissions: [{ id: "s1", link_url: "https://x.example/r", submitted_by_name: "Max", via_manager: true, submitted_at: "2026-12-22T00:00:00Z" }] },
      { id: "ld2", milestone_id: "lm2", position: 2, title: "Story", status: "changes_requested", revisions_used: 1,
        submissions: [{ id: "s2", link_url: "https://x.example/s", submitted_by_name: "Cara", decision: "changes_requested", comments: "Brighter", reviewed_by_name: "Riya" }] },
    ],
    holds: [{ id: "h1", milestone_id: null, amount: "6000.00", status: "held" }],
  };
  const ready = A.deal(room(base));
  const ms = ready.contract.versions.at(-1).milestones;
  assert.deepEqual(ms.map((m) => [m.id, m.funded, m.deliverableId]), [["lm1", true, "ld1"], ["lm2", false, "ld2"]]);
  assert.deepEqual(ready.releases.map((r) => [r.milestoneId, r.status]), [["lm1", "ready"]]);
  assert.equal(ready.deliverables[0].submissions[0].by, "Max (Manager)");
  assert.equal(ready.deliverables[0].latestSubmissionId, "s1");
  assert.equal(ready.deliverables[1].comments[0].text, "Brighter");

  const paid = A.deal(room({ ...base, releases: [{ id: "r1", milestone_id: "lm1", amount: "6000.00", status: "paid", requested_by_name: "Riya", second_approver_name: "Fiona" }] }));
  assert.equal(paid.releases[0].status, "released");
  assert.equal(paid.releases[0].releasedBy, "Riya and Fiona");
  const waiting = A.deal(room({ ...base, releases: [{ id: "r1", milestone_id: "lm1", amount: "6000.00", status: "pending_second_approval" }] }));
  assert.equal(waiting.releases[0].status, "awaiting_second");
});

test("outreach claims cover every creator, with live claims over cooldowns over past owners", () => {
  const claims = A.claims({
    claims: [{ creator_id: "c1", state: "engaged", owner_member_id: "m1", owner_name: "Riya", branch: "Mumbai", delegations: [{ brief_id: "b9", delegate_member_id: "m2", name: "Aman" }], watchers: ["Aman"] }],
    cooldowns: [{ creator_id: "c2", brief_id: "b1", until: "2027-01-20T00:00:00Z" }, { creator_id: "c1", brief_id: "b2", until: "2027-01-20T00:00:00Z" }],
    past: [{ creator_id: "c3", last_owner_name: "Riya", last_branch: "Mumbai" }],
  }, ["c1", "c2", "c3", "c4"]);
  assert.equal(claims.c1.status, "engaged");
  assert.deepEqual(claims.c1.delegations, [{ briefId: "b9", personId: "m2", name: "Aman" }]);
  assert.equal(claims.c2.status, "cooldown");
  assert.equal(claims.c2.cooldownRef, "b1");
  assert.equal(claims.c3.lastOwner, "Riya");
  assert.deepEqual(claims.c4, { status: "available", ownerId: null, delegations: [], watchers: [] });
  assert.equal(A.claims(null, ["x"]).x.status, "available");
});

test("briefs and events map API rows to the page shapes", () => {
  const b = A.brief({ id: "b1", title: "Winter", branch: "Mumbai", owner_member_id: "m1", owner_name: "Riya", status: "pending_approval", budget_amount: "80000.00", budget_cap: "50000.00", deadline: "2027-02-01T18:29:00Z", genres: ["Lifestyle"], platforms: ["instagram", "youtube"], deliverables: [{ title: "Reel" }, { title: "Story" }], required_creator_count: 2 });
  assert.equal(b.budget, 80000);
  assert.equal(b.cap, 50000);
  assert.deepEqual(b.platforms, ["Instagram", "YouTube"]);
  assert.equal(b.deliverables, "Reel, Story");
  assert.equal(b.needed, 2);
  const e = A.event({ id: "e1", title: "Mixer", mode: "walk_in", status: "published", starts_at: "2027-01-12T12:30:00Z", venue_name: "Hauz Khas", city: "New Delhi", capacity: 30, requires_approval: true, confirmed_count: 3, registrations: [{ id: "r1", creator_id: "c1", status: "pending_approval", via: "walk_in" }] });
  assert.equal(e.mode, "walkin");
  assert.equal(e.venue, "Hauz Khas, New Delhi");
  assert.equal(e.confirmedCount, 3);
  assert.deepEqual(e.attendees, [{ creatorId: "c1", registrationId: "r1", status: "pending", via: "walkin" }]);
});

test("approvals keep the server's decision right and map types", () => {
  const a = A.approval({ id: "a1", type: "release_second_approval", status: "pending", subject_id: "r1", deal_id: "d1", subject_title: "Street", amount: "30000", requested_by_member_id: "m1", requested_by_name: "Aman", can_decide: true });
  assert.equal(a.type, "release");
  assert.equal(a.refId, "d1");
  assert.equal(a.canDecide, true);
  assert.equal(a.title, "Second approval: release: Street");
});

test("contract terms become an API body whose milestones add up to the total", () => {
  const body = A.termsBody("brand", {
    total: 30001, rounds: 2,
    deliverables: [{ id: "DL-1", title: "Reel", due: "2027-01-10" }, { id: "DL-2", title: "Story", due: "2027-01-15" }],
    milestones: [{ label: "Reel approved", amount: 15000 }, { label: "Story approved", amount: 15001 }],
  });
  assert.equal(body.party, "brand");
  assert.equal(body.total_amount, "30001");
  assert.equal(body.milestones.reduce((n, m) => n + Number(m.amount), 0), 30001);
  assert.deepEqual(body.deliverables.map((d) => d.milestone), [1, 2]);
  assert.equal(body.deliverables[0].due_at, "2027-01-10T12:00:00Z");
  assert.ok(body.deliverables.every((d) => d.acceptance_criteria));
});

test("rates get readable labels and keep the source rows for saving", () => {
  const r = A.rates([
    { platform: "instagram", deliverable_type: "reel", amount: "8000.00", currency: "INR", is_public: true },
    { platform: "youtube", deliverable_type: "video", amount: "20000.00", currency: "INR", is_public: true },
    { platform: "instagram", deliverable_type: "story", amount: "2500.00", currency: "INR", is_public: true },
    { platform: "youtube", deliverable_type: "story", amount: "3000.00", currency: "INR", is_public: false },
  ]);
  assert.deepEqual(r.rates, { Reel: 8000, Video: 20000, "Instagram story": 2500, "YouTube story": 3000 });
  assert.equal(r.source["YouTube story"].platform, "youtube");
});

test("people get unlimited limits as Infinity and branch scope from the role assignment", () => {
  const owner = A.person({ member_id: "m1", name: "Olivia", role_key: "owner", branch: null }, { is_authorized_signatory: true, is_funder: true, approval_limit: null, signing_limit: null, release_limit: null });
  assert.equal(owner.scope, "org");
  assert.equal(owner.limits.signing, Infinity);
  const riya = A.person({ member_id: "m2", name: "Riya", role_key: "marketing", branch: "Mumbai" }, { approval_limit: "50000.00", signing_limit: "0", release_limit: "5000.00" });
  assert.equal(riya.scope, "branch");
  assert.equal(riya.limits.release, 5000);
  assert.deepEqual(A.person({ member_id: "m3", name: "X", role_key: "viewer" }).limits, { approval: 0, signing: 0, release: 0 });
});

// ---------------------------------------------------------------- disputes and reviews
const disputeRow = (over = {}) => ({
  id: "ds1", status: "evidence_open", reason: "deadline_missed", raised_by_party: "brand", deliverable_id: "ld1",
  amount_in_dispute: "30000.00", summary: "The reel never arrived.", requested_by_name: "Aman", requested_at: "2026-12-20T10:00:00Z",
  confirmed_at: "2026-12-20T11:00:00Z", evidence_closes_at: "2026-12-23T11:00:00Z", resolved_at: null, approval_request_id: null,
  can_view_details: true,
  evidence: [
    { id: "e1", party: "brand", kind: "statement", statement: "The reel never arrived.", url: null, submitted_by_name: "Aman", via_manager: false, created_at: "2026-12-20T11:00:00Z" },
    { id: "e2", party: "creator", kind: "statement", statement: "Shoot moved by a week.", url: null, submitted_by_name: "Max", via_manager: true, created_at: "2026-12-21T09:00:00Z" },
    { id: "e3", party: "brand", kind: "statement", statement: "No message either.", url: null, submitted_by_name: "Bela", via_manager: false, created_at: "2026-12-21T10:00:00Z" },
  ],
  assessment: null, responses: { brand: null, creator: null }, resolution: null,
  ...over,
});
const assessment = (over = {}) => ({
  id: "as1", brand_score: 72, creator_score: 22, recommended_outcome: "brand_favor", recommended_creator_share: "0",
  confidence: "0.850", auto_eligible: true, rationale: "No submission was made by the deadline. The held amount returns to the brand.", created_at: "2026-12-23T12:00:00Z",
  ...over,
});

test("every API dispute status maps to the page status, and evidence is grouped by party with the manager label", () => {
  const map = { pending_confirmation: "pending", evidence_open: "evidence", ai_review: "evidence", awaiting_responses: "recommended", panel_review: "panel", resolved: "resolved" };
  for (const [api, page] of Object.entries(map)) {
    const d = A.dispute(disputeRow({ status: api }));
    assert.equal(d.status, page, api);
    assert.equal(d.apiStatus, api);
  }
  const d = A.dispute(disputeRow());
  assert.equal(d.id, "ds1");
  assert.equal(d.side, "brand");
  assert.equal(d.reason, "The reel never arrived.");
  assert.equal(d.kind, "deadline_missed");
  assert.equal(d.amount, 30000);
  assert.equal(d.hidden, false);
  assert.deepEqual(d.evidence.brand.map((e) => [e.id, e.text, e.by]), [["e1", "The reel never arrived.", "Aman"], ["e3", "No message either.", "Bela"]]);
  assert.deepEqual(d.evidence.creator.map((e) => [e.id, e.text, e.by]), [["e2", "Shoot moved by a week.", "Max (Manager)"]]);
  assert.equal(d.ai, null);
  assert.deepEqual(d.decisions, { brand: null, creator: null });
  assert.equal(d.outcome, null);
  assert.equal(A.dispute(null), null);
  assert.equal(A.dispute(undefined), null);
});

test("a pending dispute keeps its approval request and has no amount yet", () => {
  const d = A.dispute(disputeRow({ status: "pending_confirmation", amount_in_dispute: null, confirmed_at: null, evidence_closes_at: null, approval_request_id: "ap9", evidence: [] }));
  assert.equal(d.status, "pending");
  assert.equal(d.approvalRequestId, "ap9");
  assert.equal(d.amount, null);
  assert.equal(d.closesAt, null);
  assert.equal(d.requestedBy, "Aman");
});

test("hidden dispute details give an empty reason and no evidence or assessment", () => {
  const d = A.dispute(disputeRow({ can_view_details: false, summary: null, evidence: [], assessment: null }));
  assert.equal(d.hidden, true);
  assert.equal(d.reason, "");
  assert.deepEqual(d.evidence, { brand: [], creator: [] });
  assert.equal(d.ai, null);
});

test("the AI assessment maps scores, share and confidence high or low", () => {
  const high = A.dispute(disputeRow({ status: "awaiting_responses", assessment: assessment() })).ai;
  assert.deepEqual(high, { scores: { creator: 22, brand: 72 }, summary: "No submission was made by the deadline. The held amount returns to the brand.", creatorPct: 0, amount: 30000, confidence: "high", auto: true });
  const low = A.dispute(disputeRow({ status: "panel_review", assessment: assessment({ recommended_outcome: "split", recommended_creator_share: "56", confidence: "0.550", auto_eligible: false }) })).ai;
  assert.equal(low.confidence, "low");
  assert.equal(low.creatorPct, 56);
  assert.equal(low.auto, false);
  assert.equal(A.dispute(disputeRow({ assessment: assessment({ confidence: "0.800" }) })).ai.confidence, "high", "0.8 is the high-confidence threshold");
  const favor = A.dispute(disputeRow({ assessment: assessment({ recommended_outcome: "creator_favor", recommended_creator_share: null }) })).ai;
  assert.equal(favor.creatorPct, 100, "a creator_favor run without a share releases everything");
});

test("party responses become accept true, reject false, or null while waiting", () => {
  assert.deepEqual(A.dispute(disputeRow({ responses: { brand: "accept", creator: null } })).decisions, { brand: true, creator: null });
  assert.deepEqual(A.dispute(disputeRow({ responses: { brand: "accept", creator: "reject" } })).decisions, { brand: true, creator: false });
  assert.deepEqual(A.dispute(disputeRow({ responses: undefined })).decisions, { brand: null, creator: null });
});

test("a resolution becomes the dispute outcome and the deal's settled split", () => {
  const resolution = { outcome: "split", decided_via: "panel", creator_share: "40", creator_amount: "12000.00", brand_refund_amount: "18000.00", decided_at: "2026-12-24T10:00:00Z" };
  const row = disputeRow({ status: "resolved", resolved_at: "2026-12-24T10:00:00Z", assessment: assessment(), resolution });
  assert.deepEqual(A.dispute(row).outcome, { toCreator: 12000, toBrand: 18000 });
  const signed = version({ status: "signed" });
  const d = A.deal(room({
    status: "completed", funding_status: "released", signed_version_id: "v1", versions: [signed], dispute: row,
    milestones: [{ id: "lm1", position: 1, title: "Reel approved", amount: "30000.00", status: "released" }],
    holds: [{ id: "h1", milestone_id: null, amount: "30000.00", status: "released" }],
  }));
  assert.equal(d.dispute.status, "resolved");
  assert.deepEqual(d.settled, { toCreator: 12000, toBrand: 18000 });
  assert.equal(heldAmount(d), 0, "nothing stays held once the outcome is applied");
  assert.equal(fundingStatus(d), "split");
  const open = A.deal(room({ status: "disputed", dispute: disputeRow() }));
  assert.equal(open.settled, null);
  assert.equal(open.dispute.status, "evidence");
  assert.equal(A.deal(room()).dispute, null, "no dispute on the read model means none on the page");
});

test("reviews: the caller's own side is full, the other side is hidden until the cycle is revealed", () => {
  const own = { submitted: true, rating: 4, body: "Clear brief, quick feedback.", by: "Lumen Beverages, Mumbai", submitted_at: "2026-12-26T10:00:00Z" };
  const theirs = { submitted: true, rating: 5, body: "Delivered early.", by: "Nia Banerjee", submitted_at: "2026-12-25T10:00:00Z" };
  const none = A.deal(room({ status: "completed" })).reviews;
  assert.deepEqual(none, { brand: null, creator: null, revealed: false, closesAt: null });
  const waiting = A.deal(room({ status: "completed", reviews: { revealed: false, closes_at: "2027-01-08T10:00:00Z", brand: null, creator: { submitted: true } } })).reviews;
  assert.deepEqual(waiting.creator, { hidden: true });
  assert.equal(waiting.brand, null);
  assert.equal(waiting.revealed, false);
  assert.equal(waiting.closesAt, "2027-01-08T10:00:00Z");
  const mine = A.reviews({ revealed: false, closes_at: "2027-01-08T10:00:00Z", brand: own, creator: null });
  assert.deepEqual(mine.brand, { rating: 4, text: "Clear brief, quick feedback.", at: "2026-12-26T10:00:00Z", by: "Lumen Beverages, Mumbai" });
  const both = A.reviews({ revealed: true, closes_at: "2027-01-08T10:00:00Z", brand: own, creator: theirs });
  assert.equal(both.revealed, true);
  assert.deepEqual(both.creator, { rating: 5, text: "Delivered early.", at: "2026-12-25T10:00:00Z", by: "Nia Banerjee" });
});

test("a dispute confirmation request is a dispute approval with its own title", () => {
  const a = A.approval({ id: "a2", type: "other", subject_type: "dispute", subject_id: "ds1", deal_id: "d1", subject_title: "Street", status: "pending", amount: "30000.00", reason: "The reel never arrived.", requested_by_member_id: "m5", requested_by_name: "Aman", can_decide: true });
  assert.equal(a.type, "dispute");
  assert.equal(a.subjectType, "dispute");
  assert.equal(a.title, "Confirm dispute: Street");
  assert.equal(a.dealId, "d1");
  assert.equal(a.refId, "d1");
  assert.equal(a.detail, "The reel never arrived.");
  assert.equal(A.approval({ id: "a3", type: "brief_publish", subject_type: "brief", subject_title: "Winter" }).subjectType, "brief");
});

// ---------------------------------------------------------------- team and creator administration
test("a claim waiting for reassignment shows as unassigned", () => {
  const claims = A.claims({ claims: [
    { creator_id: "c1", state: "engaged", owner_member_id: "m9", owner_name: "Rohan", branch: "Mumbai", needs_reassignment: true, owner_status: "suspended" },
    { creator_id: "c2", state: "engaged", owner_member_id: "m1", owner_name: "Riya", branch: "Mumbai", needs_reassignment: false, owner_status: "active" },
  ] }, ["c1", "c2"]);
  assert.equal(claims.c1.needsReassign, true);
  assert.equal(claims.c1.ownerName, "Rohan");
  assert.equal(claims.c2.needsReassign, false);
});

test("team members carry their first custom role, and pending invites become invited rows", () => {
  const m = A.member({ member_id: "m7", name: "Sam", role_key: "viewer", branch: "Delhi", status: "active", custom_roles: [{ id: "cr1", name: "Social Lead" }] });
  assert.deepEqual(m, { id: "m7", name: "Sam", role: "viewer", roles: [{ id: "cr1", name: "Social Lead" }], branch: "Delhi", customRole: "Social Lead", customRoleId: "cr1", status: "active", isOwner: false });
  const plain = A.member({ member_id: "m8", name: "Olivia", role_key: "owner", branch: null, home_branch: "Mumbai" });
  assert.equal(plain.customRole, null);
  assert.equal(plain.customRoleId, null);
  assert.equal(plain.branch, "Mumbai");
  assert.equal(plain.status, "active");
  assert.equal(A.member({ member_id: "m9", name: "Ana", role_key: "brand_manager" }).branch, "All branches");
  const inv = A.teamInvite({ id: "i1", email: "kiran@lumen.example", role_key: "marketing", role: "Marketing Employee", branch_id: "b2", branch: "Delhi", status: "pending", invited_by_name: "Bela", created_at: "2026-12-24T10:00:00Z", expires_at: "2026-12-31T10:00:00Z" });
  assert.equal(inv.id, "i1");
  assert.equal(inv.name, "kiran@lumen.example");
  assert.equal(inv.email, "kiran@lumen.example");
  assert.equal(inv.role, "marketing");
  assert.equal(inv.branch, "Delhi");
  assert.equal(inv.status, "invited");
  assert.equal(inv.invite, true);
  assert.equal(inv.customRole, null);
  assert.equal(A.teamInvite({ id: "i2", email: "x@y.example", role_key: "brand_manager", branch: null }).branch, "All branches");
});

test("custom role permissions map UI keys to API keys and back", () => {
  const ui = ["discover", "draftBrief", "chat"];
  const api = A.apiPermissions(ui);
  assert.deepEqual(api, ["brand.creators.discover", "brand.briefs.draft", "brand.events.draft", "brand.chat.participate", "brand.chat.view"]);
  assert.deepEqual(A.uiPermissions(api), ui);
  assert.deepEqual(A.apiPermissions(["fund", "release"]), ["brand.payments.hold", "brand.deals.view", "brand.payments.release"], "shared keys are sent once");
  const all = Object.keys(A.PERM_KEYS);
  assert.deepEqual(A.uiPermissions(A.apiPermissions(all)), all, "every UI key survives the round trip");
  assert.ok(A.apiPermissions(all).length <= 33);
  assert.deepEqual(A.uiPermissions(["brand.deals.view", "brand.chat.view"]), [], "a UI key needs its first API key");
  const role = A.customRole({ id: "cr1", name: "Social Lead", description: null, rank: 30, permissions: ["brand.creators.discover", "brand.briefs.draft", "brand.events.draft", "brand.chat.participate", "brand.chat.view"], created_at: "2026-12-20T10:00:00Z" });
  assert.deepEqual(role, { id: "cr1", name: "Social Lead", description: "", perms: ["discover", "draftBrief", "chat"] });
});

test("the payout cooling-off shows only while the new account is not usable yet", () => {
  const now = Date.parse("2026-12-25T12:00:00Z");
  const fresh = A.payout({ id: "p2", provider: "HDFC Bank", account_mask: "****4821", status: "cooling_off", usable_from: "2026-12-27T12:00:00Z" }, now);
  assert.equal(fresh.account, "HDFC Bank ****4821");
  assert.equal(fresh.cooldownUntil, A.dateOf("2026-12-27T12:00:00Z"));
  const old = A.payout({ id: "p1", provider: "demo_psp", account_mask: "****1234", status: "active", usable_from: "2026-11-01T00:00:00Z" }, now);
  assert.deepEqual(old, { account: "Demo bank ****1234", cooldownUntil: null });
  assert.deepEqual(A.payout(null, now), { account: "Not set up", cooldownUntil: null });
});

test("a payout change reads the bank name and the last four digits, ignoring separators", () => {
  assert.deepEqual(A.payoutInput("HDFC Bank 4821"), { bank_name: "HDFC Bank", account_last4: "4821" });
  assert.deepEqual(A.payoutInput("  HDFC Bank •• 4821 "), { bank_name: "HDFC Bank", account_last4: "4821" });
  assert.deepEqual(A.payoutInput("ICICI ****7788"), { bank_name: "ICICI", account_last4: "7788" });
  assert.deepEqual(A.payoutInput("State Bank of India - 0042"), { bank_name: "State Bank of India", account_last4: "0042" });
  for (const bad of ["", "4821", "HDFC Bank", "HDFC 482", "HDFC 123456", "•• 4821", `${"B".repeat(61)} 4821`]) assert.equal(A.payoutInput(bad), null, bad);
});

test("access requests name the deal when there is one", () => {
  const onDeal = A.accessRequest({ id: "r1", item: "Contract terms", deal_id: "d1", deal_title: "Summer Cooler Reel", status: "pending", requested_by_name: "Tanvi Rao", created_at: "2026-12-24T10:00:00Z", decided_at: null, valid_until: null });
  assert.deepEqual(onDeal, { id: "r1", item: "Contract terms on Summer Cooler Reel", by: "Tanvi Rao", at: "2026-12-24T10:00:00Z", status: "pending" });
  assert.equal(A.accessRequest({ id: "r2", item: "Find Work", deal_id: null, deal_title: null, status: "pending", requested_by_name: "Tanvi Rao" }).item, "Find Work");
});

test("activity sentences cover the dispute, review, team and creator admin actions", () => {
  const actions = ["dispute.requested", "dispute.raised", "dispute.cancelled", "dispute.evidence_added", "dispute.ai_assessed", "dispute.responded", "dispute.resolved",
    "review.submitted", "member.invited", "member.role_changed", "member.suspended", "role.created", "outreach.reassigned", "manager.invited", "payout.changed",
    "access.requested", "manager.updated"];
  const fallback = (action) => action.charAt(0).toUpperCase() + action.slice(1).replace(".", " ").replace(/_/g, " ");
  for (const action of actions) {
    const text = A.auditEntry({ id: 1, occurred_at: "2026-12-24T10:00:00Z", action, actor_capacity: "brand_member" }).text;
    assert.ok(text && text !== fallback(action), `${action} has a sentence`);
  }
  assert.equal(A.auditEntry({ id: 2, occurred_at: "2026-12-24T10:00:00Z", action: "dispute.raised", actor_capacity: "self" }).text, "Raised a dispute");
});

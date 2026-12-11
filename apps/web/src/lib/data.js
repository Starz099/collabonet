// Demo data for the front end. Mirrors docs/source "real real flow" and the seed in apps/api/db/seed.py
// (Lumen Beverages, Mumbai + Delhi). Nothing here talks to the API yet.

export const TODAY = "2026-12-10";
export const day = (n) => {
  const d = new Date(TODAY + "T00:00:00");
  d.setDate(d.getDate() + n);
  return d.toISOString().slice(0, 10);
};
export const inr = (n) => (n === Infinity ? "No limit" : "₹" + Intl.NumberFormat("en-IN").format(Math.round(n || 0)));
export const fmtDate = (s) => (s ? new Date(s + (s.length === 10 ? "T00:00:00" : "")).toLocaleDateString("en-IN", { day: "numeric", month: "short" }) : "–");

export const ORG = { name: "Lumen Beverages", branches: ["Mumbai", "Delhi"], splitDutyAbove: 200000, claimMinutes: 30, cooldownDays: 30 };

// One account per demo identity. `key` is also the "View as" key and maps to the dev test users.
export const PEOPLE = {
  owner: { id: "p-owner", key: "owner", name: "Ananya Rao", role: "owner", scope: "org", flags: { signatory: true, funder: true }, limits: { approval: Infinity, signing: Infinity, release: 1000000 } },
  brand_manager: { id: "p-bm", key: "brand_manager", name: "Kabir Shah", role: "brand_manager", scope: "org", flags: { signatory: true, funder: true }, limits: { approval: 1000000, signing: 500000, release: 500000 } },
  branch_manager: { id: "p-mm", key: "branch_manager", name: "Meera Iyer", role: "branch_manager", scope: "branch", branch: "Mumbai", flags: { signatory: true }, limits: { approval: 300000, signing: 200000, release: 100000 } },
  marketing: { id: "p-riya", key: "marketing", name: "Riya Patel", role: "marketing", scope: "branch", branch: "Mumbai", flags: {}, limits: { approval: 100000, signing: 0, release: 25000 } },
  marketing_delhi: { id: "p-aman", key: "marketing_delhi", name: "Aman Verma", role: "marketing", scope: "branch", branch: "Delhi", flags: {}, limits: { approval: 100000, signing: 0, release: 25000 } },
  finance: { id: "p-fin", key: "finance", name: "Dev Malhotra", role: "finance", scope: "org", flags: { funder: true }, limits: { approval: 0, signing: 0, release: 1000000 } },
  viewer: { id: "p-view", key: "viewer", name: "Sana Khan", role: "viewer", scope: "org", flags: {}, limits: { approval: 0, signing: 0, release: 0 } },
};
export const PEOPLE_LIST = Object.values(PEOPLE);

export const ROLE_LABEL = {
  owner: "Owner", brand_manager: "Brand Manager", branch_manager: "Branch Manager", marketing: "Marketing", finance: "Finance", viewer: "Viewer",
};

export const CREATOR_ME = "c1";
export const MANAGER_PEOPLE = {
  manager_scheduler: { key: "manager_scheduler", id: "m-sch", name: "Tanvi Rao", preset: "scheduler" },
  manager_negotiator: { key: "manager_negotiator", id: "m-neg", name: "Pranav Kulkarni", preset: "negotiator" },
  manager_operator: { key: "manager_operator", id: "m-ops", name: "Ishaan Gill", preset: "operator" },
};

export const CREATORS = [
  { id: "c1", name: "Zoya Mehta", handle: "@zoya.eats", city: "Mumbai", genres: ["Food", "Lifestyle"], platforms: [["Instagram", 182000], ["YouTube", 64000]], rates: { Reel: 40000, Post: 22000, Event: 30000 }, floor: 28000, rating: 4.8, deals: 14, verified: true, bio: "Food and city stories from Mumbai. Short, warm, honest." },
  { id: "c2", name: "Arjun Kapoor", handle: "@arjunreviews", city: "Delhi", genres: ["Tech", "Beverages"], platforms: [["YouTube", 410000], ["Instagram", 120000]], rates: { Video: 110000, Short: 25000, Event: 40000 }, floor: 80000, rating: 4.6, deals: 22, verified: true, bio: "Long-form product reviews with a clear opinion." },
  { id: "c3", name: "Neha Joshi", handle: "@nehacooks", city: "Delhi", genres: ["Food"], platforms: [["Instagram", 96000]], rates: { Reel: 30000, Post: 15000, Event: 20000 }, floor: 18000, rating: 4.5, deals: 8, verified: true, bio: "Home cooking, street food, and the people behind them." },
  { id: "c4", name: "Rohan Das", handle: "@rohandas", city: "Pune", genres: ["Fitness", "Beverages"], platforms: [["Instagram", 143000], ["YouTube", 58000]], rates: { Reel: 35000, Post: 18000, Event: 25000 }, floor: 22000, rating: 4.4, deals: 11, verified: true, bio: "Training, nutrition, and what is actually in the bottle." },
  { id: "c5", name: "Isha Nair", handle: "@ishanair", city: "Mumbai", genres: ["Lifestyle", "Travel"], platforms: [["Instagram", 210000]], rates: { Reel: 55000, Post: 30000, Event: 45000 }, floor: 38000, rating: 4.9, deals: 19, verified: true, bio: "Slow travel and everyday design." },
  { id: "c6", name: "Vikram Sen", handle: "@vikramsen", city: "Bengaluru", genres: ["Beverages", "Food"], platforms: [["YouTube", 88000], ["Instagram", 71000]], rates: { Video: 60000, Short: 15000, Event: 20000 }, floor: 40000, rating: 4.3, deals: 6, verified: false, bio: "Craft drinks, home bars, and honest tasting notes." },
  { id: "c7", name: "Tara Bose", handle: "@tarabose", city: "Delhi", genres: ["Food", "Travel"], platforms: [["YouTube", 152000], ["Instagram", 99000]], rates: { Video: 90000, Reel: 28000, Event: 30000 }, floor: 60000, rating: 4.7, deals: 17, verified: true, bio: "Street food trails across North India." },
];
export const creatorById = (id) => CREATORS.find((c) => c.id === id);
export const GENRES = ["Food", "Lifestyle", "Tech", "Beverages", "Fitness", "Travel"];

const msg = (id, from, by, label, text, t) => ({ id, from, by, label, text, t });

export function seedState() {
  const briefs = [
    { id: "B-1", title: "Winter Citrus Launch", branch: "Mumbai", ownerId: "p-riya", ownerName: "Riya Patel", status: "open", budget: 240000, cap: 300000, deadline: day(24), genre: "Beverages", platforms: ["YouTube", "Instagram"], deliverables: "1 long-form review, 3 shorts", description: "Introduce the new citrus line to a winter audience. Honest tasting, clear product shots, a link in the description.", needed: 1 },
    { id: "B-2", title: "Delhi Street Food Series", branch: "Delhi", ownerId: "p-aman", ownerName: "Aman Verma", status: "open", budget: 180000, cap: 200000, deadline: day(30), genre: "Food", platforms: ["Instagram", "YouTube"], deliverables: "4 episodes, 1 reel each", description: "A four-part street food series with Lumen sparkling water on the table. Creator keeps full editorial control.", needed: 2 },
    { id: "B-3", title: "Monsoon Reels", branch: "Mumbai", ownerId: "p-riya", ownerName: "Riya Patel", status: "filled", budget: 120000, cap: 150000, deadline: day(12), genre: "Food", platforms: ["Instagram"], deliverables: "3 reels, 5 story frames", description: "Seasonal reels for the monsoon range.", needed: 1 },
    { id: "B-4", title: "Diwali Gifting Series", branch: "Mumbai", ownerId: "p-riya", ownerName: "Riya Patel", status: "pending_approval", budget: 320000, cap: 150000, deadline: day(50), genre: "Lifestyle", platforms: ["Instagram"], deliverables: "6 reels across 3 creators", description: "Gift box unboxings. Needs approval because the budget is above the drafter's cap.", needed: 3 },
  ];
  const events = [
    { id: "E-1", title: "Lumen Rooftop Tasting", mode: "invite", branch: "Mumbai", ownerId: "p-riya", ownerName: "Riya Patel", status: "published", date: day(10), venue: "Bandra rooftop, Mumbai", capacity: 12, approval: false, paid: true, description: "An evening tasting of the winter range with a small group of food creators.", attendees: [] },
    { id: "E-2", title: "Creator Mixer Delhi", mode: "walkin", branch: "Delhi", ownerId: "p-aman", ownerName: "Aman Verma", status: "published", date: day(18), venue: "Hauz Khas, Delhi", capacity: 30, approval: true, paid: false, description: "Open evening for verified creators to meet the Delhi team and taste the range.", attendees: [{ creatorId: "c6", status: "pending", via: "walkin" }] },
  ];
  const invites = [
    { id: "I-1", creatorId: "c1", kind: "event", refId: "E-1", fromId: "p-riya", fromName: "Riya Patel", branch: "Mumbai", status: "invited", sentAt: day(-1), expires: day(5) },
    { id: "I-2", creatorId: "c3", kind: "brief", refId: "B-2", fromId: "p-aman", fromName: "Aman Verma", branch: "Delhi", status: "invited", sentAt: day(-2), expires: day(6) },
    { id: "I-3", creatorId: "c4", kind: "brief", refId: "B-1", fromId: "p-riya", fromName: "Riya Patel", branch: "Mumbai", status: "declined", sentAt: day(-9), expires: day(-2) },
  ];
  const applications = [
    { id: "A-1", creatorId: "c6", briefId: "B-1", pitch: "I review craft drinks weekly and can cover the citrus line in a long-form tasting plus three shorts.", rate: 60000, status: "applied", at: day(-1), by: "creator" },
    { id: "A-2", creatorId: "c1", briefId: "B-2", pitch: "Delhi street food is a favourite of my audience. I can shoot two episodes on a visit in January.", rate: 48000, status: "applied", at: day(-1), by: "creator" },
  ];
  const claims = {
    c1: { status: "engaged", ownerId: "p-riya", ownerName: "Riya Patel", branch: "Mumbai", delegations: [], watchers: [] },
    c2: { status: "engaged", ownerId: "p-riya", ownerName: "Riya Patel", branch: "Mumbai", delegations: [], watchers: [] },
    c3: { status: "invited", ownerId: "p-aman", ownerName: "Aman Verma", branch: "Delhi", delegations: [], watchers: [] },
    c4: { status: "cooldown", ownerId: null, ownerName: "Riya Patel", branch: "Mumbai", cooldownUntil: day(26), cooldownScope: "brief", cooldownRef: "B-1", delegations: [], watchers: [] },
    c5: { status: "available", ownerId: null, lastOwner: "Riya Patel", lastBranch: "Mumbai", delegations: [], watchers: [] },
    c6: { status: "available", ownerId: null, delegations: [], watchers: [] },
    c7: { status: "engaged", ownerId: "p-aman", ownerName: "Aman Verma", branch: "Delhi", delegations: [], watchers: [] },
  };
  const threads = [
    { id: "T-c1", creatorId: "c1", branch: "Mumbai", contactId: "p-riya", source: { kind: "brief", refId: "B-3", title: "Monsoon Reels" }, participants: [{ name: "Riya Patel", label: "Brand contact, Mumbai" }, { name: "Meera Iyer", label: "Branch Manager, Mumbai" }], messages: [
      msg("m1", "brand", "Riya Patel", "Lumen, Mumbai", "Thanks for accepting. Sharing the brief and the three reel ideas.", day(-20)),
      msg("m2", "creator", "Zoya Mehta", "Creator", "Great. I can do the reels by the 14th and the stories by the 22nd.", day(-20)),
      msg("m3", "system", "CollaboNet", "", "Deal D-1001 is now active. The protected payment hold is in place.", day(-12)),
      msg("m4", "creator", "Zoya Mehta", "Creator", "First reel set is submitted for review.", day(-1)),
    ], notesBrand: [{ id: "n1", by: "Riya Patel", text: "Likes early briefs. Prefers Tuesdays for shoots.", t: day(-15) }], notesCreator: [] },
    { id: "T-c2", creatorId: "c2", branch: "Mumbai", contactId: "p-riya", source: { kind: "brief", refId: "B-1", title: "Winter Citrus Launch" }, participants: [{ name: "Riya Patel", label: "Brand contact, Mumbai" }], messages: [
      msg("m1", "brand", "Riya Patel", "Lumen, Mumbai", "Glad you are in. Contract coming in the next hour.", day(-4)),
      msg("m2", "creator", "Arjun Kapoor", "Creator", "Looks good. I will sign once I have read the revision clause.", day(-3)),
      msg("m3", "system", "CollaboNet", "", "Both parties signed deal D-1002. Waiting for the protected payment hold.", day(-1)),
    ], notesBrand: [], notesCreator: [] },
    { id: "T-c7", creatorId: "c7", branch: "Delhi", contactId: "p-aman", source: { kind: "brief", refId: "B-2", title: "Delhi Street Food Series" }, participants: [{ name: "Aman Verma", label: "Brand contact, Delhi" }], messages: [
      msg("m1", "brand", "Aman Verma", "Lumen, Delhi", "Episode one is due on the 5th. Let me know if you need anything.", day(-12)),
      msg("m2", "creator", "Tara Bose", "Creator", "Edit is taking longer than planned. I will update you.", day(-6)),
    ], notesBrand: [], notesCreator: [] },
  ];
  const mkDeliv = (id, title, due, status, extra = {}) => ({ id, title, due, status, criteria: "Matches the brief, brand tag and link present, no competing brand shown.", submissions: [], comments: [], revisionsUsed: 0, ...extra });
  const mkVersion = (v, by, total, delivs, miles, rounds, note) => ({ v, by, at: day(-10), total, deliverables: delivs.map((d) => ({ id: d.id, title: d.title, due: d.due })), milestones: miles, rounds, payee: "Creator's verified payout account", note });
  const deals = [
    {
      id: "D-1001", creatorId: "c1", title: "Monsoon Reels", branch: "Mumbai", ownerId: "p-riya", ownerName: "Riya Patel", backupName: "Meera Iyer", participants: ["p-riya", "p-mm"], source: { kind: "brief", refId: "B-3", title: "Monsoon Reels" }, status: "active", fundMode: "full", managerOnDeal: ["manager_negotiator", "manager_operator"],
      contract: {
        versions: [mkVersion(1, "brand", 110000, [{ id: "DL-1", title: "3 Instagram Reels", due: day(4) }, { id: "DL-2", title: "Story set, 5 frames", due: day(12) }], [{ id: "M1", label: "Reels approved", amount: 55000, deliverableId: "DL-1", funded: true }, { id: "M2", label: "Stories approved", amount: 55000, deliverableId: "DL-2", funded: true }], 2, "First version."), mkVersion(2, "creator", 120000, [{ id: "DL-1", title: "3 Instagram Reels", due: day(4) }, { id: "DL-2", title: "Story set, 5 frames", due: day(12) }], [{ id: "M1", label: "Reels approved", amount: 60000, deliverableId: "DL-1", funded: true }, { id: "M2", label: "Stories approved", amount: 60000, deliverableId: "DL-2", funded: true }], 2, "Counter: total raised, same scope.")],
        turn: null, pendingApproval: false, accepted: true, locked: true,
        signatures: { creator: { by: "Zoya Mehta", capacity: "Creator", at: day(-13) }, brand: [{ by: "Meera Iyer", capacity: "Authorized signatory, Mumbai", at: day(-13) }] }, changeRequests: [],
      },
      deliverables: [
        mkDeliv("DL-1", "3 Instagram Reels", day(4), "submitted", { milestoneId: "M1", submissions: [{ id: "S1", link: "https://drive.example/zoya-reels-v1", note: "Three reels, captions included.", at: day(-1), by: "Zoya Mehta" }] }),
        mkDeliv("DL-2", "Story set, 5 frames", day(12), "not_started", { milestoneId: "M2" }),
      ],
      releases: [], dispute: null, reviews: { brand: null, creator: null }, completedAt: null,
    },
    {
      id: "D-1002", creatorId: "c2", title: "Winter Citrus Launch: review and shorts", branch: "Mumbai", ownerId: "p-riya", ownerName: "Riya Patel", backupName: "Meera Iyer", participants: ["p-riya", "p-mm"], source: { kind: "brief", refId: "B-1", title: "Winter Citrus Launch" }, status: "pending_funding", fundMode: "full", managerOnDeal: [],
      contract: {
        versions: [mkVersion(1, "brand", 240000, [{ id: "DL-1", title: "Long-form review video", due: day(26) }, { id: "DL-2", title: "3 shorts", due: day(33) }], [{ id: "M1", label: "Review approved", amount: 120000, deliverableId: "DL-1", funded: false }, { id: "M2", label: "Shorts approved", amount: 120000, deliverableId: "DL-2", funded: false }], 2, "Drafted by Riya, approved by Meera.")],
        turn: null, pendingApproval: false, accepted: true, locked: true,
        signatures: { creator: { by: "Arjun Kapoor", capacity: "Creator", at: day(-2) }, brand: [{ by: "Meera Iyer", capacity: "Authorized signatory, Mumbai", at: day(-1) }, { by: "Kabir Shah", capacity: "Second signatory, above signing limit", at: day(-1) }] }, changeRequests: [],
      },
      deliverables: [mkDeliv("DL-1", "Long-form review video", day(26), "not_started", { milestoneId: "M1" }), mkDeliv("DL-2", "3 shorts", day(33), "not_started", { milestoneId: "M2" })],
      releases: [], dispute: null, reviews: { brand: null, creator: null }, completedAt: null,
    },
    {
      id: "D-1003", creatorId: "c7", title: "Delhi Street Food Series: Episode 1", branch: "Delhi", ownerId: "p-aman", ownerName: "Aman Verma", backupName: "Kabir Shah", participants: ["p-aman"], source: { kind: "brief", refId: "B-2", title: "Delhi Street Food Series" }, status: "active", fundMode: "full", managerOnDeal: [],
      contract: {
        versions: [mkVersion(1, "brand", 90000, [{ id: "DL-1", title: "Episode 1 video", due: day(-5) }], [{ id: "M1", label: "Episode approved", amount: 90000, deliverableId: "DL-1", funded: true }], 2, "Single episode pilot.")],
        turn: null, pendingApproval: false, accepted: true, locked: true,
        signatures: { creator: { by: "Tara Bose", capacity: "Creator", at: day(-24) }, brand: [{ by: "Kabir Shah", capacity: "Authorized signatory", at: day(-23) }] }, changeRequests: [],
      },
      deliverables: [mkDeliv("DL-1", "Episode 1 video", day(-5), "in_progress", { milestoneId: "M1" })],
      releases: [], dispute: null, reviews: { brand: null, creator: null }, completedAt: null,
    },
  ];
  const approvals = [
    { id: "AP-1", type: "publish", status: "pending", refId: "B-4", title: "Publish brief: Diwali Gifting Series", detail: "Budget ₹3,20,000 is above the drafter's cap of ₹1,50,000.", amount: 320000, branch: "Mumbai", requesterId: "p-riya", requesterName: "Riya Patel", at: day(-1) },
    { id: "AP-2", type: "handoff", status: "pending", refId: "c1", creatorId: "c1", mode: "delegation", briefId: "B-2", title: "Delegation request: Zoya Mehta for Delhi Street Food Series", detail: "Zoya applied to Delhi's brief. Aman asks to handle outreach for this brief only. Riya keeps the relationship.", branch: "Delhi", requesterId: "p-aman", requesterName: "Aman Verma", ownerId: "p-riya", at: day(-2) },
  ];
  const customRoles = [{ id: "cr-1", name: "Social Lead", perms: ["discover", "draftBrief", "chat"] }];
  const members = PEOPLE_LIST.map((p) => ({ id: p.id, name: p.name, role: p.role, branch: p.branch || "All branches", customRole: null, status: "active" }));
  const creatorSettings = {
    routing: "either",
    payout: { account: "HDFC Bank •• 4821", cooldownUntil: null },
    managers: [
      { key: "manager_scheduler", name: "Tanvi Rao", preset: "scheduler", status: "active", toggles: { amounts: false, earnings: false, disputes: false, delegatedSigning: false, signCap: 100000, askFirst: false } },
      { key: "manager_negotiator", name: "Pranav Kulkarni", preset: "negotiator", status: "active", toggles: { amounts: true, earnings: false, disputes: false, delegatedSigning: false, signCap: 100000, askFirst: false } },
      { key: "manager_operator", name: "Ishaan Gill", preset: "operator", status: "active", toggles: { amounts: false, earnings: false, disputes: false, delegatedSigning: false, signCap: 100000, askFirst: true } },
    ],
    profile: { bio: CREATORS[0].bio, floor: CREATORS[0].floor, rates: CREATORS[0].rates, portfolio: ["Monsoon street food reel", "Bandra chai trail", "Winter soups series"] },
  };
  const audit = [
    { id: "a1", t: day(-13), dealId: "D-1001", actor: "Zoya Mehta", role: "Creator", onBehalfOf: null, text: "Signed the contract" },
    { id: "a2", t: day(-13), dealId: "D-1001", actor: "Meera Iyer", role: "Branch Manager", onBehalfOf: "Lumen Beverages", text: "Signed the contract as authorized signatory" },
    { id: "a3", t: day(-12), dealId: "D-1001", actor: "Dev Malhotra", role: "Finance", onBehalfOf: "Lumen Beverages", text: "Placed a protected payment hold of ₹1,20,000" },
    { id: "a4", t: day(-1), dealId: "D-1001", actor: "Ishaan Gill", role: "Manager (Operator)", onBehalfOf: "Zoya Mehta", text: "Submitted deliverable: 3 Instagram Reels" },
  ];
  return {
    briefs, events, invites, applications, claims, threads, deals, approvals, customRoles, members, creatorSettings, audit,
    collab: { requests: [{ id: "CR-1", fromId: "c5", toId: "c1", text: "Doing a winter Mumbai guide. Want to co-shoot a rooftop day?", status: "pending", at: day(-1) }], connections: ["c3"], collabs: [] },
    confirmations: [], accessRequests: [], toast: null, seq: 100,
  };
}

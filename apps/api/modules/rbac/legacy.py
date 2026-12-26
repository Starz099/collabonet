"""Old grants that still satisfy a new key, until roles hold the new keys (collabonet-flow-v3 section 24.1).

The seeded system roles, the demo custom role and the custom-role endpoint grant the old three-part keys
(brand.x.y, creator.x.y). Code checks only new keys. Each new key lists the old keys whose grants count for it,
with the grant's own scope, condition, flag and limit, optionally capped to `own`.

A cap reproduces a rule the old code wrote as a role-name check. Example: Marketing holds brand.briefs.draft at
branch scope, but only Owner, Brand Manager and Branch Manager could edit someone else's brief. Those three are
exactly the roles holding brand.briefs.publish without a condition, so draft.edit counts brand.briefs.draft only
for the member's own briefs and brand.briefs.publish for any brief in scope.

Delete this file when migration "custom roles only" replaces the system roles.
"""
from . import keys as k

OWN = "own"

# new key -> ((old key, scope cap or None), ...)
LEGACY: dict[str, tuple[tuple[str, str | None], ...]] = {}


def _map(old: str, *new: str, cap: str | None = None) -> None:
    for key in new:
        LEGACY[key] = LEGACY.get(key, ()) + ((old, cap),)


# ---- company side ------------------------------------------------------------------------------------
_map("brand.creators.discover", k.ORG_DISCOVER_SEARCH_RUN, k.ORG_DISCOVER_MEDIAKIT_VIEW, k.ORG_OUTREACH_STATUS_VIEW,
     k.ORG_DISCOVER_MEDIAKIT_VIEW_RATES, k.ORG_BRIEFS_LIST_VIEW, k.ORG_BRIEFS_APPLICANTS_VIEW, k.ORG_EVENTS_LIST_VIEW)
_map("brand.outreach.claim_invite", k.ORG_OUTREACH_CLAIM_TAKE, k.ORG_OUTREACH_CLAIM_RELEASE,
     k.ORG_OUTREACH_INVITE_SEND, k.ORG_OUTREACH_INVITE_WITHDRAW, k.ORG_BRIEFS_INVITEES_VIEW,
     k.ORG_OUTREACH_HANDOFF_REQUEST, k.ORG_OUTREACH_HANDOFF_RESPOND,
     # Private rates of an engaged creator: the relationship owner, or anyone holding outreach beyond own scope.
     k.ORG_DISCOVER_MEDIAKIT_VIEW_HISTORY)
_map("brand.outreach.reassign", k.ORG_OUTREACH_OWNER_REASSIGN)

_map("brand.briefs.draft", k.ORG_BRIEFS_LIST_VIEW, k.ORG_BRIEFS_APPLICANTS_VIEW, k.ORG_BRIEFS_DRAFT_CREATE)
_map("brand.briefs.draft", k.ORG_BRIEFS_DRAFT_EDIT, cap=OWN)
_map("brand.briefs.publish", k.ORG_BRIEFS_DRAFT_EDIT, k.ORG_BRIEFS_BRIEF_PUBLISH, k.ORG_BRIEFS_BRIEF_CLOSE)
_map("brand.applications.decide", k.ORG_BRIEFS_APPLICANTS_ACCEPT, k.ORG_BRIEFS_APPLICANTS_REJECT,
     k.ORG_EVENTS_WALKINS_DECIDE)

_map("brand.events.draft", k.ORG_EVENTS_LIST_VIEW, k.ORG_EVENTS_DRAFT_CREATE)
_map("brand.events.draft", k.ORG_EVENTS_DRAFT_EDIT, cap=OWN)
_map("brand.events.publish", k.ORG_EVENTS_DRAFT_EDIT, k.ORG_EVENTS_EVENT_PUBLISH, k.ORG_EVENTS_EVENT_CANCEL)

_map("brand.chat.view", k.ORG_INBOX_THREADS_VIEW, k.ORG_INBOX_MESSAGES_READ, k.ORG_INBOX_FILES_DOWNLOAD,
     k.ORG_INBOX_NOTES_READ, k.ORG_INBOX_SEARCH_USE)
_map("brand.chat.participate", k.ORG_INBOX_MESSAGES_SEND_TEXT, k.ORG_INBOX_MESSAGES_SEND_LINK,
     k.ORG_INBOX_MESSAGES_SEND_DOCUMENT, k.ORG_INBOX_MESSAGES_SEND_MEDIA, k.ORG_INBOX_MESSAGES_SEND_VOICE,
     k.ORG_INBOX_MESSAGES_REACT, k.ORG_INBOX_MESSAGES_PIN, k.ORG_INBOX_MESSAGES_EDIT_OWN,
     k.ORG_INBOX_MESSAGES_DELETE_OWN, k.ORG_INBOX_NOTES_WRITE)
_map("brand.chat.export", k.ORG_INBOX_CHAT_EXPORT)
# Company-side additions: whoever could do the parent action before can do its sub-actions, never wider.
_map("brand.creators.discover", k.ORG_DISCOVER_COMPARE_USE, k.ORG_DISCOVER_SEARCHES_SAVE, k.ORG_DISCOVER_SEARCHES_ALERTS,
     k.ORG_DISCOVER_SEARCH_ADVANCED)
_map("brand.briefs.draft", k.ORG_BRIEFS_DRAFT_DUPLICATE, k.ORG_BRIEFS_DRAFT_DELETE, k.ORG_BRIEFS_DRAFT_ATTACH_FILES,
     k.ORG_BRIEFS_DRAFT_EDIT_BUDGET, k.ORG_BRIEFS_BUDGET_VIEW, k.ORG_BRIEFS_APPLICANTS_SHORTLIST,
     k.ORG_BRIEFS_APPLICANTS_VIEW_QUOTES, cap=OWN)
_map("brand.briefs.publish", k.ORG_BRIEFS_BUDGET_VIEW, k.ORG_BRIEFS_APPLICANTS_VIEW_QUOTES)
_map("brand.events.draft", k.ORG_EVENTS_INVITEES_EDIT, k.ORG_EVENTS_ATTENDANCE_MARK, k.ORG_EVENTS_DEAL_ATTACH, cap=OWN)
_map("brand.events.publish", k.ORG_EVENTS_INVITEES_EDIT, k.ORG_EVENTS_ATTENDANCE_MARK, k.ORG_EVENTS_DEAL_ATTACH)
_map("brand.contracts.draft_send", k.ORG_INBOX_CONTRACT_PROPOSE)
_map("brand.chat.participate", k.ORG_INBOX_PARTICIPANTS_ADD, k.ORG_INBOX_PARTICIPANTS_REMOVE, k.ORG_INBOX_AI_SUMMARIZE,
     cap=OWN)
_map("brand.outreach.reassign", k.ORG_INBOX_PARTICIPANTS_SET_PRIMARY)

_map("brand.deals.view", k.ORG_DEALS_LIST_VIEW, k.ORG_DEALS_OVERVIEW_VIEW, k.ORG_DISPUTES_STATUS_VIEW,
     k.ORG_CONTRACTS_TERMS_VIEW, k.ORG_DELIVERABLES_LIST_VIEW, k.ORG_DELIVERABLES_FILES_VIEW,
     # Evidence and statements: members who work the deal (the call site does not accept view_only).
     k.ORG_DISPUTES_EVIDENCE_UPLOAD, k.ORG_DISPUTES_STATEMENT_WRITE, k.ORG_DISPUTES_DETAILS_VIEW)
_map("brand.contracts.draft_send", k.ORG_DEALS_DEAL_CREATE, k.ORG_CONTRACTS_DRAFT_CREATE,
     k.ORG_CONTRACTS_VERSION_SEND, k.ORG_CONTRACTS_VERSION_WITHDRAW, k.ORG_CONTRACTS_CHANGES_REQUEST)
_map("brand.contracts.sign", k.ORG_CONTRACTS_SIGNATURE_SIGN)
_map("brand.deliverables.approve", k.ORG_DELIVERABLES_REVIEW_APPROVE, k.ORG_DELIVERABLES_REVIEW_REQUEST_CHANGES,
     k.ORG_DEALS_DEAL_COMPLETE)

_map("brand.payments.hold", k.ORG_PAYMENTS_HOLD_PLACE)
_map("brand.payments.release", k.ORG_PAYMENTS_RELEASE_EXECUTE)
# Second release approvals went to Owner, Brand Manager and Finance: exactly the holders of brand.payments.refund.
_map("brand.payments.refund", k.ORG_APPROVALS_RELEASE_DECIDE)

_map("brand.approvals.view_queue", k.ORG_APPROVALS_QUEUE_VIEW)
_map("brand.approvals.decide", k.ORG_APPROVALS_BRIEF_PUBLISH_DECIDE, k.ORG_APPROVALS_EVENT_PUBLISH_DECIDE,
     k.ORG_APPROVALS_CONTRACT_SEND_DECIDE)

_map("brand.disputes.request", k.ORG_DISPUTES_DISPUTE_REQUEST)
_map("brand.disputes.raise", k.ORG_DISPUTES_DISPUTE_RAISE)
_map("brand.disputes.decide_outcome", k.ORG_DISPUTES_OUTCOME_DECIDE)
_map("brand.reviews.write", k.ORG_REVIEWS_REVIEW_SUBMIT, k.ORG_REVIEWS_REVIEW_DRAFT)

_map("brand.team.view", k.ORG_TEAM_MEMBERS_VIEW)
_map("brand.members.manage", k.ORG_TEAM_STAFF_CREATE, k.ORG_TEAM_MEMBERS_ASSIGN_ROLE, k.ORG_TEAM_MEMBERS_OFFBOARD,
     k.ORG_TEAM_ROLES_CREATE)
_map("brand.portfolio.edit", k.ORG_PORTFOLIO_BASICS_EDIT)
_map("brand.audit.view", k.ORG_AUDIT_ACTIVITY_VIEW)

# ---- creator side ------------------------------------------------------------------------------------
_map("creator.calendar.view", k.CREATOR_DEALS_LIST_VIEW, k.CREATOR_DEALS_OVERVIEW_VIEW,
     k.CREATOR_DELIVERABLES_LIST_VIEW, k.CREATOR_CALENDAR_ENTRIES_VIEW, k.CREATOR_TEAM_LIST_VIEW)
_map("creator.calendar.add_manual", k.CREATOR_CALENDAR_ENTRIES_CREATE, k.CREATOR_CALENDAR_ENTRIES_EDIT)
_map("creator.activity.view_own", k.CREATOR_ACTIVITY_OWN_VIEW)
_map("creator.invites.view", k.CREATOR_INVITES_LIST_VIEW, k.CREATOR_INVITES_APPLICATIONS_VIEW,
     k.CREATOR_FINDWORK_EVENTS_VIEW)
_map("creator.invites.respond", k.CREATOR_INVITES_DETAILS_VIEW, k.CREATOR_INVITES_INVITE_ACCEPT,
     k.CREATOR_INVITES_INVITE_DECLINE)
_map("creator.briefs.apply", k.CREATOR_FINDWORK_BRIEFS_VIEW, k.CREATOR_FINDWORK_BRIEFS_APPLY,
     k.CREATOR_FINDWORK_APPLICATIONS_WITHDRAW)
_map("creator.events.join", k.CREATOR_FINDWORK_EVENTS_JOIN)
_map("creator.chat.read", k.CREATOR_INBOX_THREADS_VIEW, k.CREATOR_INBOX_MESSAGES_READ,
     k.CREATOR_INBOX_FILES_DOWNLOAD, k.CREATOR_INBOX_SIDE_CHANNEL_READ, k.CREATOR_INBOX_SEARCH_USE)
_map("creator.chat.send", k.CREATOR_INBOX_MESSAGES_SEND_TEXT, k.CREATOR_INBOX_MESSAGES_SEND_LINK,
     k.CREATOR_INBOX_MESSAGES_SEND_DOCUMENT, k.CREATOR_INBOX_MESSAGES_SEND_MEDIA,
     k.CREATOR_INBOX_MESSAGES_SEND_VOICE, k.CREATOR_INBOX_MESSAGES_REACT, k.CREATOR_INBOX_MESSAGES_PIN,
     k.CREATOR_INBOX_MESSAGES_DELETE_OWN, k.CREATOR_INBOX_SIDE_CHANNEL_WRITE)
_map("creator.contracts.view_terms", k.CREATOR_CONTRACTS_TERMS_VIEW, k.CREATOR_CONTRACTS_AMOUNTS_VIEW)
_map("creator.contracts.propose", k.CREATOR_CONTRACTS_VERSION_PROPOSE, k.CREATOR_CONTRACTS_CHANGES_REQUEST,
     k.CREATOR_CONTRACTS_VERSION_ACCEPT)
_map("creator.contracts.sign_delegated", k.CREATOR_CONTRACTS_SIGNATURE_SIGN_DELEGATED)
_map("creator.deliverables.submit", k.CREATOR_DELIVERABLES_WORK_SUBMIT, k.CREATOR_DELIVERABLES_WORK_RESUBMIT)
_map("creator.mediakit.edit", k.CREATOR_PROFILE_MEDIAKIT_VIEW, k.CREATOR_PROFILE_MEDIAKIT_EDIT_BIO)
_map("creator.payments.view_status", k.CREATOR_MONEY_STATUS_VIEW)
_map("creator.payments.view_amounts", k.CREATOR_MONEY_AMOUNTS_VIEW)
_map("creator.earnings.view", k.CREATOR_MONEY_EARNINGS_VIEW)
_map("creator.disputes.view_details", k.CREATOR_DISPUTES_DETAILS_VIEW)
_map("creator.disputes.prepare", k.CREATOR_DISPUTES_EVIDENCE_PREPARE)
_map("creator.collab.draft", k.CREATOR_NETWORK_DIRECTORY_VIEW, k.CREATOR_NETWORK_CONNECTIONS_VIEW,
     k.CREATOR_NETWORK_REQUESTS_DRAFT)
_map("creator.reviews.draft", k.CREATOR_REVIEWS_REVIEW_DRAFT)

# Old key granted by a new-key toggle or access request: the reverse direction, for writes of overrides.
OLD_FOR = {new: olds[0][0] for new, olds in LEGACY.items()}

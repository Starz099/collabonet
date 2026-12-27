import hashlib
import json
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import AwareDatetime, Field, JsonValue, model_validator
from psycopg.types.json import Jsonb

from modules.rbac import keys as k

from .agency import notice
from .approval_policy import waived
from .access import Context, conflict, creator_grant, missing
from .contract_access import can_view_confidential_contract, require_contract_access
from .dates import day_not_past, not_past
from .deals import deal_access, load_deal, org_deal_grant
from .room_access import org_action
from .schemas import Input, Name, Note, Platform, ShortText

router = APIRouter(prefix="/api/v1/deals/{deal_id}/contracts", tags=["contracts"])
VERSION = """id,deal_id,version_no,status,authored_by_party,total_amount,currency,revision_rounds_included,
    response_window_hours,ai_mediation_clause,dispute_clause_text,usage_rights_text,starts_on,ends_on,
    payee_payout_account_id,supersedes_version_id,sent_at,accepted_at,signed_at,exclusivity_text,exclusivity_days,
    disclosure_required,disclosure_text,cancellation_fee_percent,cancellation_terms_text,is_confidential"""
NO_PAYOUT_ACCOUNT = "The creator needs a usable primary payout account before a contract can be drafted or sent"
DRAFT_CONDITION = ("up_to_approval_limit_else_internal_approval", "within_approval_limit")
ORG_KEYS = {"draft": k.ORG_CONTRACTS_DRAFT_CREATE, "send": k.ORG_CONTRACTS_VERSION_SEND,
            "withdraw": k.ORG_CONTRACTS_VERSION_WITHDRAW, "changes": k.ORG_CONTRACTS_CHANGES_REQUEST}
CREATOR_KEYS = {"draft": k.CREATOR_CONTRACTS_VERSION_PROPOSE, "send": k.CREATOR_CONTRACTS_VERSION_PROPOSE,
                "withdraw": k.CREATOR_CONTRACTS_VERSION_PROPOSE, "changes": k.CREATOR_CONTRACTS_CHANGES_REQUEST,
                "accept": k.CREATOR_CONTRACTS_VERSION_ACCEPT, "sign": k.CREATOR_CONTRACTS_SIGNATURE_SIGN_DELEGATED}


class Milestone(Input):
    title: Name
    amount: Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]
    due_at: AwareDatetime | None = None


class DeliverableTerm(Input):
    title: Name
    description: Note | None = None
    acceptance_criteria: Note
    milestone: int = Field(ge=1, le=50)
    quantity: int = Field(1, ge=1, le=10000)
    platform: Platform | None = None
    due_at: AwareDatetime | None = None


class Clause(Input):
    key: Name
    title: Name
    body: Note


class Terms(Input):
    party: Literal["brand", "creator"]
    total_amount: Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]
    milestones: list[Milestone] = Field(min_length=1, max_length=50)
    deliverables: list[DeliverableTerm] = Field(min_length=1, max_length=100)
    clauses: list[Clause] = Field(default_factory=list, max_length=50)
    revision_rounds_included: int = Field(2, ge=0, le=100)
    response_window_hours: int = Field(72, ge=1, le=8760)
    ai_mediation_clause: bool = True
    dispute_clause_text: Note | None = None
    usage_rights_text: Note | None = None
    starts_on: date | None = None
    ends_on: date | None = None
    exclusivity_text: Note | None = None
    exclusivity_days: int | None = Field(None, ge=1)
    disclosure_required: bool | None = None
    disclosure_text: Note | None = None
    cancellation_fee_percent: Annotated[Decimal, Field(ge=0, le=100, max_digits=5, decimal_places=2)] | None = None
    cancellation_terms_text: Note | None = None
    is_confidential: bool = False

    @model_validator(mode="after")
    def valid_terms(self):
        if sum(m.amount for m in self.milestones) != self.total_amount:
            raise ValueError("Milestone amounts must add up to the contract total")
        if {d.milestone for d in self.deliverables} != set(range(1, len(self.milestones) + 1)):
            raise ValueError("Each deliverable must reference a milestone and each milestone needs a deliverable")
        if len({clause.key for clause in self.clauses}) != len(self.clauses):
            raise ValueError("Each clause needs a unique key")
        if self.starts_on and self.ends_on and self.ends_on < self.starts_on:
            raise ValueError("End date must follow start date")
        dues = [m.due_at for m in self.milestones] + [d.due_at for d in self.deliverables]
        for due in filter(None, dues):
            if self.starts_on and due.date() < self.starts_on:
                raise ValueError("A due date cannot fall before the contract starts")
            if self.ends_on and due.date() > self.ends_on:
                raise ValueError("A due date cannot fall after the contract ends")
        return self


class ChangeItem(Input):
    field_path: ShortText
    old_value: JsonValue = None
    proposed_value: JsonValue = None
    comment: Note | None = None


class ChangeRequest(Input):
    summary: Note
    items: list[ChangeItem] = Field(default_factory=list, max_length=50)


class Proof(Input):
    step_up_event_id: UUID
    content_hash: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    party: Literal["brand", "creator"]


class Approval(Input):
    decision: Literal["approved", "rejected"]
    note: Note | None = None


def party_grant(conn, uid, deal, party, action):
    if party == "brand":
        if action in ("accept", "sign"):
            grant = org_deal_grant(conn, uid, deal, k.ORG_CONTRACTS_SIGNATURE_SIGN,
                conditions=("within_signing_limit",), flag="authorized_signatory", limit="signing", step_up=True)
            if grant and grant["requires_flag"] == "authorized_signatory" and not grant["is_authorized_signatory"]:
                grant = None
        else:
            grant = org_deal_grant(conn, uid, deal, ORG_KEYS[action], conditions=DRAFT_CONDITION, limit="approval")
    else:
        # accept and sign verify a step-up proof (check_proof) before anything is recorded.
        grant = creator_grant(conn, uid, deal["creator_id"], CREATOR_KEYS[action], deal_id=deal["id"],
                              step_up=action in ("accept", "sign"))
        if grant and grant["manager_id"]:
            if action == "accept" or (action == "sign" and grant["ask_me_first"]):
                grant = None
    # A confidential contract's terms and amounts are only for the people named in contract_access.
    if grant is not None and party == "brand" and not can_view_confidential_contract(conn, uid, deal):
        grant = None
    if grant is None:
        raise missing()
    return grant


def check_term_limits(conn, data):
    day_not_past(data.starts_on, "The start date cannot be in the past.")
    day_not_past(data.ends_on, "The end date cannot be in the past.")
    for milestone in data.milestones:
        not_past(milestone.due_at, "A milestone due date cannot be in the past.", all_day=True)  # the form picks a day
    for item in data.deliverables:
        not_past(item.due_at, "A deliverable due date cannot be in the past.", all_day=True)
    # Limits and the disclosure default come from deal_room_settings, not from code.
    limits = conn.execute("SELECT * FROM deal_room_settings WHERE singleton").fetchone()
    if data.exclusivity_days and data.exclusivity_days > limits["max_exclusivity_days"]:
        raise HTTPException(422, f"Exclusivity can run at most {limits['max_exclusivity_days']} days")
    if data.cancellation_fee_percent and data.cancellation_fee_percent > limits["max_cancellation_fee_percent"]:
        raise HTTPException(422, f"The cancellation fee can be at most {limits['max_cancellation_fee_percent']}%")
    if data.disclosure_text and data.disclosure_required is False:
        raise HTTPException(422, "Remove the disclosure wording or require disclosure")
    if data.disclosure_required is None:
        return limits["default_disclosure_required"]
    return data.disclosure_required


def load_version(conn, deal, version_id, *, current=False):
    if current and deal["current_version_id"] != version_id:
        raise conflict("This is no longer the current contract version")
    row = conn.execute("SELECT * FROM contract_versions WHERE id=%s AND deal_id=%s",
                       (version_id, deal["id"])).fetchone()
    if row is None:
        raise missing()
    return row


def terms_content(conn, version_id):
    # Columns and the ordering define the version's signature payload.
    content = conn.execute("""
        SELECT jsonb_build_object('version_id',v.id,'deal_id',v.deal_id,'version_no',v.version_no,
            'creator_id',v.creator_id,'org_id',d.org_id,'title',d.title,
            'total_amount',v.total_amount::text,'currency',v.currency,
            'revision_rounds_included',v.revision_rounds_included,'response_window_hours',v.response_window_hours,
            'ai_mediation_clause',v.ai_mediation_clause,'dispute_clause_text',v.dispute_clause_text,
            'usage_rights_text',v.usage_rights_text,'starts_on',v.starts_on,'ends_on',v.ends_on,
            'payee_payout_account_id',v.payee_payout_account_id,
            'exclusivity_text',v.exclusivity_text,'exclusivity_days',v.exclusivity_days,
            'disclosure_required',v.disclosure_required,'disclosure_text',v.disclosure_text,
            'cancellation_fee_percent',v.cancellation_fee_percent::text,
            'cancellation_terms_text',v.cancellation_terms_text,'is_confidential',v.is_confidential,
            'milestones',COALESCE((SELECT jsonb_agg(to_jsonb(m) - 'version_id' ORDER BY m.position)
                                    FROM contract_milestones m WHERE m.version_id=v.id),'[]'),
            'deliverables',COALESCE((SELECT jsonb_agg(to_jsonb(x) - 'version_id' ORDER BY x.position)
                                    FROM contract_deliverables x WHERE x.version_id=v.id),'[]'),
            'clauses',COALESCE((SELECT jsonb_agg(to_jsonb(c) - 'version_id' ORDER BY c.position)
                                FROM contract_clauses c WHERE c.version_id=v.id),'[]'))
        AS content FROM contract_versions v JOIN deals d ON d.id=v.deal_id WHERE v.id=%s
        """, (version_id,)).fetchone()["content"]
    digest = hashlib.sha256(json.dumps(content, sort_keys=True, separators=(",", ":")).encode()).digest()
    return content, digest


def render_version(conn, version_id):
    row = conn.execute("SELECT " + VERSION + " FROM contract_versions WHERE id=%s", (version_id,)).fetchone()
    content, digest = terms_content(conn, version_id)
    row["content_hash"] = digest.hex()
    if row["status"] == "signed":
        stored = conn.execute("""
            SELECT COALESCE(
                (SELECT content_hash FROM contract_snapshots WHERE version_id=%s),
                (SELECT content_hash FROM contract_signatures WHERE version_id=%s ORDER BY signed_at,id LIMIT 1)
            ) AS digest
            """, (version_id, version_id)).fetchone()["digest"]
        if stored:
            row["content_hash"] = bytes(stored).hex()
    for key in ("milestones", "deliverables", "clauses"):
        row[key] = content[key]
    row["second_signature_required"] = second_signature_needed(conn, version_id, row["total_amount"])
    row["signatures"] = conn.execute("""
        SELECT party,capacity,signer_user_id,signed_at FROM contract_signatures
        WHERE version_id=%s ORDER BY signed_at,id
        """, (version_id,)).fetchall()
    row["change_requests"] = conn.execute("""
        SELECT r.id,r.requested_by_party,r.summary,r.status,r.resolved_in_version_id,r.created_at,
            COALESCE((SELECT jsonb_agg(jsonb_build_object('field_path',i.field_path,'old_value',i.old_value,
              'proposed_value',i.proposed_value,'comment',i.comment) ORDER BY i.field_path,i.id)
              FROM contract_change_request_items i WHERE i.change_request_id=r.id),'[]') AS items
        FROM contract_change_requests r WHERE r.version_id=%s ORDER BY r.created_at,r.id
        """, (version_id,)).fetchall()
    return row


@router.get("")
def contracts(deal_id: UUID, ctx: Context, limit: int = Query(30, ge=1, le=100),
              offset: int = Query(0, ge=0)):
    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    party, _ = deal_access(conn, uid, deal, k.CREATOR_CONTRACTS_TERMS_VIEW, k.ORG_CONTRACTS_TERMS_VIEW)
    if party == "brand":
        require_contract_access(conn, uid, deal)
    return {"contracts": conn.execute("SELECT " + VERSION + """
        FROM contract_versions WHERE deal_id=%s AND (authored_by_party=%s OR sent_at IS NOT NULL)
        ORDER BY version_no DESC LIMIT %s OFFSET %s
        """, (deal_id, party, limit, offset)).fetchall()}


@router.get("/{version_id}")
def contract(deal_id: UUID, version_id: UUID, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id)
    party, _ = deal_access(conn, uid, deal, k.CREATOR_CONTRACTS_TERMS_VIEW, k.ORG_CONTRACTS_TERMS_VIEW)
    if party == "brand":
        require_contract_access(conn, uid, deal)
    version = load_version(conn, deal, version_id)
    if version["authored_by_party"] != party and not version["sent_at"]:
        raise missing()
    return render_version(conn, version_id)


@router.post("", status_code=201)
def draft_contract(deal_id: UUID, data: Terms, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    grant = party_grant(conn, uid, deal, data.party, "draft")
    if deal["status"] not in ("draft", "negotiating", "pending_signature"):
        raise conflict("The deal is no longer in contract negotiation")
    disclosure_required = check_term_limits(conn, data)
    brief = conn.execute("""SELECT b.budget_amount FROM deals d JOIN briefs b ON b.id=d.source_brief_id
                            WHERE d.id=%s AND b.currency=%s""", (deal_id, deal["currency"])).fetchone()
    if brief and data.total_amount > brief["budget_amount"]:
        raise HTTPException(422, "The contract total cannot be above the brief's budget")
    # Checked before anything changes: a draft without a payee can never be sent, and each failed attempt would
    # otherwise withdraw the last draft and leave a new one behind.
    primary_payee = conn.execute("""
        SELECT id FROM creator_payout_accounts WHERE creator_id=%s AND is_primary
        AND status IN ('active','cooling_off') AND disabled_at IS NULL AND usable_from<=now()
        AND (currency IS NULL OR currency=%s)
        """, (deal["creator_id"], deal["currency"])).fetchone()
    if primary_payee is None:
        raise conflict(NO_PAYOUT_ACCOUNT)
    previous = deal["current_version_id"]
    if previous:
        version = load_version(conn, deal, previous)
        state = version["status"]
        if state in ("draft", "internal_rejected") and version["authored_by_party"] != data.party:
            raise conflict("Another draft is in progress")
        if state == "internal_rejected":
            conn.execute("UPDATE contract_versions SET status='draft' WHERE id=%s", (previous,))
            state = "draft"
        if state in ("draft", "sent", "changes_requested"):
            conn.execute("UPDATE contract_versions SET status=%s WHERE id=%s",
                         ("withdrawn" if state == "draft" else "superseded", previous))
        elif state not in ("withdrawn", "superseded"):
            raise conflict("Resolve the current contract version before drafting another")
    version_id = conn.execute("""
        INSERT INTO contract_versions(deal_id,creator_id,version_no,authored_by_user_id,authored_by_party,
          authored_via_manager_id,supersedes_version_id,total_amount,currency,revision_rounds_included,
          response_window_hours,ai_mediation_clause,dispute_clause_text,usage_rights_text,starts_on,ends_on,
          payee_payout_account_id,exclusivity_text,exclusivity_days,disclosure_required,disclosure_text,
          cancellation_fee_percent,cancellation_terms_text,is_confidential)
        SELECT %s,%s,COALESCE(max(version_no),0)+1,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s
        FROM contract_versions WHERE deal_id=%s RETURNING id
        """, (deal_id, deal["creator_id"], uid, data.party, grant.get("manager_id"), previous,
              data.total_amount, deal["currency"], data.revision_rounds_included, data.response_window_hours,
              data.ai_mediation_clause, data.dispute_clause_text, data.usage_rights_text, data.starts_on,
              data.ends_on, primary_payee["id"], data.exclusivity_text,
              data.exclusivity_days, disclosure_required, data.disclosure_text, data.cancellation_fee_percent,
              data.cancellation_terms_text, data.is_confidential, deal_id)).fetchone()["id"]
    milestones = {}
    for position, milestone in enumerate(data.milestones, 1):
        milestones[position] = conn.execute("""
            INSERT INTO contract_milestones(version_id,position,title,amount,due_at)
            VALUES (%s,%s,%s,%s,%s) RETURNING id
            """, (version_id, position, milestone.title, milestone.amount, milestone.due_at)).fetchone()["id"]
    for position, item in enumerate(data.deliverables, 1):
        conn.execute("""
            INSERT INTO contract_deliverables(version_id,position,title,description,platform,quantity,due_at,
                acceptance_criteria,milestone_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """, (version_id, position, item.title, item.description, item.platform, item.quantity, item.due_at,
                  item.acceptance_criteria, milestones[item.milestone]))
    for position, clause in enumerate(data.clauses, 1):
        conn.execute("INSERT INTO contract_clauses(version_id,position,clause_key,title,body) VALUES (%s,%s,%s,%s,%s)",
                     (version_id, position, clause.key, clause.title, clause.body))
    if previous and version["status"] == "changes_requested":
        conn.execute("""
            UPDATE contract_change_requests SET status='resolved',resolved_in_version_id=%s,
                resolved_by_user_id=%s,resolved_at=now() WHERE version_id=%s AND status='open'
            """, (version_id, uid, previous))
    conn.execute("UPDATE deals SET current_version_id=%s,status='negotiating',updated_at=now() WHERE id=%s",
                 (version_id, deal_id))
    return render_version(conn, version_id)


@router.post("/{version_id}/send")
def send_contract(deal_id: UUID, version_id: UUID, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    version = load_version(conn, deal, version_id, current=True)
    party = version["authored_by_party"]
    grant = party_grant(conn, uid, deal, party, "send")
    if version["authored_by_user_id"] != uid:
        raise missing()
    if deal["status"] != "negotiating" or version["status"] not in ("draft", "pending_internal_approval"):
        raise conflict("This contract version cannot be sent")
    if version["payee_payout_account_id"] is None:
        raise conflict(NO_PAYOUT_ACCOUNT)
    if version["status"] == "draft" and party == "brand":
        settings = conn.execute("SELECT approvals_enabled FROM org_settings WHERE org_id=%s",
                                (deal["org_id"],)).fetchone()
        cap = grant["approval_limit"]
        if settings and settings["approvals_enabled"] and grant["limit_kind"] == "approval" and (
                cap is None and not grant["authority_member_id"] or cap is not None and version["total_amount"] > cap
                ) and not waived(conn, deal["org_id"], "contract_send", version["total_amount"]):
            request = conn.execute("""
                INSERT INTO approval_requests(org_id,branch_id,approval_type,subject_type,subject_id,
                    requested_by_member_id,amount,currency,reason,required_permission)
                VALUES (%s,%s,'contract_send','contract_version',%s,%s,%s,%s,'Exceeds approval limit',
                        %s) RETURNING id
                """, (deal["org_id"], deal["branch_id"], version_id, grant["member_id"],
                      version["total_amount"], version["currency"], k.ORG_APPROVALS_CONTRACT_SEND_DECIDE)).fetchone()
            conn.execute("""
                UPDATE contract_versions SET status='pending_internal_approval',requires_internal_approval=true,
                    approval_request_id=%s WHERE id=%s
                """, (request["id"], version_id))
            return render_version(conn, version_id)
    conn.execute("UPDATE contract_versions SET status='sent' WHERE id=%s", (version_id,))
    return render_version(conn, version_id)


@router.post("/{version_id}/withdraw")
def withdraw_contract(deal_id: UUID, version_id: UUID, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    version = load_version(conn, deal, version_id, current=True)
    party_grant(conn, uid, deal, version["authored_by_party"], "withdraw")
    if version["authored_by_user_id"] != uid:
        raise missing()
    if version["status"] == "withdrawn":
        return render_version(conn, version_id)
    if deal["status"] not in ("negotiating", "pending_signature") or version["status"] not in (
            "draft", "sent", "changes_requested", "accepted", "internal_rejected"):
        raise conflict("This version cannot be withdrawn")
    if signatures(conn, version_id):
        raise conflict("This version already has a signature")
    if version["status"] == "internal_rejected":
        conn.execute("UPDATE contract_versions SET status='draft' WHERE id=%s", (version_id,))
    conn.execute("UPDATE contract_versions SET status='withdrawn' WHERE id=%s", (version_id,))
    conn.execute("""
        UPDATE contract_change_requests SET status='withdrawn'
        WHERE version_id=%s AND status='open'
        """, (version_id,))
    if deal["status"] == "pending_signature":
        conn.execute("UPDATE deals SET status='negotiating',updated_at=now() WHERE id=%s", (deal_id,))
    return render_version(conn, version_id)


@router.post("/{version_id}/internal-approval")
def decide_approval(deal_id: UUID, version_id: UUID, data: Approval, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    grant = org_deal_grant(conn, uid, deal, k.ORG_APPROVALS_CONTRACT_SEND_DECIDE)
    if grant:
        require_contract_access(conn, uid, deal)
    if not grant:
        raise missing()
    version = load_version(conn, deal, version_id, current=True)
    if deal["status"] != "negotiating" or version["status"] != "pending_internal_approval":
        raise conflict("There is no pending approval on this version")
    updated = conn.execute("""
        UPDATE approval_requests SET status=%s,decided_by_member_id=%s,decided_at=now(),decision_note=%s
        WHERE id=%s AND org_id=%s AND subject_type='contract_version' AND subject_id=%s
          AND status='pending' AND requested_by_member_id<>%s
          AND (expires_at IS NULL OR expires_at>now())
        RETURNING id
        """, (data.decision, grant["member_id"], data.note, version["approval_request_id"], deal["org_id"],
              version_id, grant["member_id"])).fetchone()
    if not updated:
        raise conflict("A different authorized member must decide this pending request")
    status = "sent" if data.decision == "approved" else "internal_rejected"
    conn.execute("UPDATE contract_versions SET status=%s WHERE id=%s", (status, version_id))
    return render_version(conn, version_id)


@router.post("/{version_id}/request-changes")
def request_changes(deal_id: UUID, version_id: UUID, data: ChangeRequest, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    version = load_version(conn, deal, version_id, current=True)
    party = "creator" if version["authored_by_party"] == "brand" else "brand"
    grant = party_grant(conn, uid, deal, party, "changes")
    if deal["status"] != "negotiating" or version["status"] != "sent":
        raise conflict("Changes can only be requested on a sent version")
    change = conn.execute("""
        INSERT INTO contract_change_requests(version_id,requested_by_user_id,requested_by_party,requested_via_manager_id,summary)
        VALUES (%s,%s,%s,%s,%s) RETURNING id
        """, (version_id, uid, party, grant.get("manager_id"), data.summary)).fetchone()
    for item in data.items:
        conn.execute("""
            INSERT INTO contract_change_request_items(change_request_id,field_path,old_value,proposed_value,comment)
            VALUES (%s,%s,%s,%s,%s)
            """, (change["id"], item.field_path, Jsonb(item.old_value), Jsonb(item.proposed_value), item.comment))
    conn.execute("UPDATE contract_versions SET status='changes_requested' WHERE id=%s", (version_id,))
    return render_version(conn, version_id)


def check_proof(conn, uid, version_id, data, purpose):
    content, digest = terms_content(conn, version_id)
    if data.content_hash != digest.hex():
        raise conflict("Reload the current contract terms before confirming them")
    proof = conn.execute("""
        SELECT id,method FROM step_up_events WHERE id=%s AND user_id=%s AND purpose=%s
          AND entity_type='contract_version' AND entity_id=%s AND succeeded AND consumed_at IS NULL
          AND created_at BETWEEN now()-interval '10 minutes' AND now() AND expires_at>now()
        FOR UPDATE
        """, (data.step_up_event_id, uid, purpose, version_id)).fetchone()
    if not proof:
        raise HTTPException(403, "A fresh verification for this contract and action is required")
    return content, digest, proof


@router.post("/{version_id}/accept")
def accept(deal_id: UUID, version_id: UUID, data: Proof, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    party_grant(conn, uid, deal, data.party, "accept")
    version = load_version(conn, deal, version_id, current=True)
    if deal["status"] != "negotiating" or version["status"] != "sent" or version["authored_by_party"] == data.party:
        raise conflict("Only the receiving party can accept a sent contract")
    check_proof(conn, uid, version_id, data, "contract_acceptance")
    conn.execute("UPDATE step_up_events SET consumed_at=now() WHERE id=%s", (data.step_up_event_id,))
    conn.execute("UPDATE contract_versions SET status='accepted' WHERE id=%s", (version_id,))
    conn.execute("UPDATE deals SET status='pending_signature',updated_at=now() WHERE id=%s", (deal_id,))
    return render_version(conn, version_id)


def signatures(conn, version_id):
    return conn.execute("""
        SELECT party,capacity,signer_user_id,authority_snapshot,content_hash,signed_at::text
        FROM contract_signatures WHERE version_id=%s ORDER BY signed_at,capacity
        """, (version_id,)).fetchall()


def second_signature_needed(conn, version_id, amount):
    primary = conn.execute("""
        SELECT authority_snapshot FROM contract_signatures WHERE version_id=%s AND capacity='authorized_signatory'
        """, (version_id,)).fetchone()
    return bool(primary) and second_required(primary, amount)


def second_required(primary, amount):
    limit = primary["authority_snapshot"].get("signing_limit")
    return limit is not None and amount > Decimal(str(limit))


@router.post("/{version_id}/sign")
def sign(deal_id: UUID, version_id: UUID, data: Proof, ctx: Context):
    conn, uid = ctx
    deal = load_deal(conn, deal_id, lock=True)
    grant = party_grant(conn, uid, deal, data.party, "sign")
    version = load_version(conn, deal, version_id, current=True)
    if deal["status"] != "pending_signature" or version["status"] != "accepted":
        raise conflict("Only the accepted contract version can be signed")
    previous_signatures = signatures(conn, version_id)
    primary = next((row for row in previous_signatures if row["capacity"] == "authorized_signatory"), None)
    manager_id = grant.get("manager_id")
    if data.party == "brand":
        if deal["currency"] != deal["base_currency"]:
            raise conflict("Brand authority limits require the organization's base currency")
        capacity = "authorized_signatory"
        if primary:
            if not second_required(primary, version["total_amount"]) or any(
                    row["capacity"] == "second_signatory" for row in previous_signatures):
                raise conflict("The brand has already signed")
            capacity = "second_signatory"
            if org_action(conn, uid, deal, "countersign") is None:
                raise missing()
    else:
        capacity = "manager_delegated" if manager_id else "creator"
        if manager_id and deal["source_mandate_id"]:  # an agency sourced this deal: only the creator signs
            raise HTTPException(403, notice(conn, "delegated_signing_off"))
        if manager_id and (not grant["delegated_signing_enabled"] or
                grant["delegated_signing_currency"] != version["currency"] or
                grant["delegated_signing_cap"] < version["total_amount"]):
            raise HTTPException(403, "Manager signing authority does not cover these terms")
        if any(row["party"] == "creator" for row in previous_signatures):
            raise conflict("The creator has already signed")
    if any(row["signer_user_id"] == uid for row in previous_signatures):
        raise conflict("A different signer is required")
    content, digest, proof = check_proof(conn, uid, version_id, data, "contract_signature")
    if any(bytes(row["content_hash"]) != digest for row in previous_signatures):
        raise conflict("The signed terms no longer match this version")
    # The brand signer's authority: "owner" or the name of the role that allowed it (section 24.2).
    role = ("owner" if grant["owner"] else grant.get("role_name")) if data.party == "brand" else None
    authority = {"role": role or capacity}
    conn.execute("""
        INSERT INTO contract_signatures(deal_id,version_id,signer_user_id,party,capacity,org_id,org_member_id,
          creator_id,creator_manager_id,delegated_cap_amount,authority_snapshot,content_hash,step_up_event_id,auth_method)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, (deal_id, version_id, uid, data.party, capacity, deal["org_id"] if data.party == "brand" else None,
              grant.get("member_id"), deal["creator_id"] if data.party == "creator" else None, manager_id,
              grant.get("delegated_signing_cap") if manager_id else None, Jsonb(authority), digest,
              proof["id"], proof["method"]))
    signed = signatures(conn, version_id)
    by_capacity = {row["capacity"]: row for row in signed}
    primary = by_capacity.get("authorized_signatory")
    if primary and any(row["party"] == "creator" for row in signed) and (
            not second_required(primary, version["total_amount"]) or "second_signatory" in by_capacity):
        snapshot_signers = [{**row, "signer_user_id": str(row["signer_user_id"]), "content_hash": digest.hex()}
                            for row in signed]
        conn.execute("UPDATE contract_versions SET status='signed' WHERE id=%s", (version_id,))
        conn.execute("""
            INSERT INTO contract_snapshots(deal_id,version_id,snapshot,content_hash) VALUES (%s,%s,%s,%s)
            """, (deal_id, version_id, Jsonb({"terms": content, "signatures": snapshot_signers}), digest))
        conn.execute("""
            UPDATE deals SET signed_version_id=%s,status='pending_funding',updated_at=now() WHERE id=%s
            """, (version_id, deal_id))
    return render_version(conn, version_id)



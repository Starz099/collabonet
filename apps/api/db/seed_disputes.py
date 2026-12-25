"""Demo disputes and reviews, loaded with the extras by db.seed (python -m db.seed).

Four new creators and their Lumen Beverages deals, built through the real tables, triggers and state machines:

    isha   Mumbai, owner Riya: completed, both reviews revealed
    zoya   Mumbai, owner Riya: completed, only the creator has reviewed (the brand side can review and see the reveal)
    tara   Delhi, owner Aman: disputed. The video deadline passed with no submission, Aman asked for a dispute,
           Bela confirmed it and the evidence window is open with a statement from each side
    rohan  Mumbai, owner Riya: active. The reel's only revision round is used, so either side can raise a dispute
"""
import hashlib
from datetime import timedelta

from modules.rbac import keys as k

from .seed import insert, lookup, sid, update

KEYS: tuple[str, ...] = ("tara", "rohan", "isha", "zoya")  # demo sign-in keys of the users this module creates

CREATORS = {
    # key: email, name, handle, headline, city, genres, (platform, followers, avg views, engagement), rate, account
    "tara": ("tara@creators.example", "Tara Bose", "tarabose", "Food walks and slow travel across North India",
             "New Delhi", ["food", "travel"], ("youtube", 148000, 41000, 5.1), ("video", 24000), "6120"),
    "rohan": ("rohan@creators.example", "Rohan Das", "rohandas", "Home workouts and honest nutrition", "Pune",
              ["fitness"], ("instagram", 86000, 21000, 4.6), ("reel", 9000), "3307"),
    "isha": ("isha@creators.example", "Isha Nair", "ishanair", "Weekend getaways and everyday style", "Mumbai",
             ["lifestyle", "travel"], ("instagram", 64000, 17500, 5.4), ("reel", 5000), "7745"),
    "zoya": ("zoya@creators.example", "Zoya Mehta", "zoya.eats", "Mumbai street food, one bite at a time", "Mumbai",
             ["food"], ("instagram", 39000, 12800, 6.3), ("reel", 4500), "2093"),
}
OWNERS = {"riya": ("Riya", "mum", "Mumbai"), "aman": ("Aman", "del", "Delhi")}
REEL = "45 to 60 second reel, Lumen visible in the first 5 seconds, link in the caption"
STORIES = "Three story frames with the link sticker"
TARA_OPENING = ("The food walk video was due three days ago and nothing has been submitted. The launch post depends "
                "on it, so we are asking for the held amount back.")
TARA_REPLY = ("I was ill for most of last week and told Aman before the due date. Half of the footage is shot and I "
              "can deliver within seven days.")


def seeded(conn) -> bool:
    return conn.execute("SELECT EXISTS (SELECT 1 FROM deals WHERE id = %s)", (sid("deal:dispute:rohan"),)).fetchone()[0]


def seed(conn, now) -> None:
    seed_creators(conn, now)
    seed_isha(conn, now)
    seed_zoya(conn, now)
    seed_tara(conn, now)
    seed_rohan(conn, now)


def ago(now, days, hours=0):
    return now - timedelta(days=days, hours=hours)


def seed_creators(conn, now):
    joined = ago(now, 120)
    for key, (email, name, handle, headline, city, genres, platform, rate, last4) in CREATORS.items():
        user, creator = sid(f"user:{key}"), sid(f"creator:{key}")
        insert(conn, "users", id=user, email=email, email_verified_at=joined, full_name=name, timezone="Asia/Kolkata",
               locale="en", status="active", signup_persona="creator", onboarding_completed_at=joined,
               mfa_required=False, created_at=joined)
        insert(conn, "creators", id=creator, owner_user_id=user, display_name=name, handle=handle, headline=headline,
               bio=f"{headline}. Demo profile.", city=city, country="IN", languages=["en", "hi"],
               verification_status="verified", created_at=joined)
        for slug in genres:
            conn.execute("INSERT INTO creator_genres(creator_id, genre_id) SELECT %s, id FROM genres WHERE slug = %s",
                         (creator, slug))
        insert(conn, "verification_records", subject_type="creator", subject_id=creator, kind="identity",
               status="verified", provider="demo", badge_label="Verified creator", verified_at=joined)
        insert(conn, "creator_private_settings", creator_id=creator, min_rate_floor=3000, min_rate_currency="INR")
        plat, followers, views, engagement = platform
        insert(conn, "creator_platforms", id=sid(f"platform:{key}:{plat}"), creator_id=creator, platform=plat,
               handle=handle, profile_url=f"https://{plat}.example/{handle}", follower_count=followers,
               avg_views=views, engagement_rate=engagement, is_verified=True, last_synced_at=now)
        insert(conn, "creator_rates", creator_id=creator, platform=plat, deliverable_type=rate[0], amount=rate[1],
               currency="INR")
        # Past the 48 hour cooling-off, so contracts can name it as the payee.
        insert(conn, "creator_payout_accounts", id=sid(f"payout:{key}"), creator_id=creator, provider="demo_psp",
               provider_ref=f"acct_demo_{key}", holder_name=name, account_mask=f"****{last4}", country="IN",
               currency="INR", status="active", is_primary=True, created_by_user_id=user, created_at=joined,
               usable_from=joined + timedelta(hours=48))


def log(conn, when, who, action, entity_type, entity_id, deal, *, creator=None):
    """Activity entry for a brand member, or for the creator when `creator` is given."""
    insert(conn, "audit_log", occurred_at=when, actor_user_id=sid(f"user:{who}"),
           actor_capacity="self" if creator else "brand_member", on_behalf_of_party="creator" if creator else "brand",
           on_behalf_of_org_id=None if creator else sid("org"),
           on_behalf_of_creator_id=sid(f"creator:{creator}") if creator else None,
           action=action, entity_type=entity_type, entity_id=entity_id, deal_id=deal)


def engage(conn, key, owner, *, title, description, budget, genres, items, published, message, chat, active_at):
    """Brief published, the owner claims and invites the creator, the creator accepts and the chat opens."""
    org, creator, brief, invitation = sid("org"), sid(f"creator:{key}"), sid(f"brief:dispute:{key}"), sid(f"invitation:dispute:{key}")
    first, branch_key, branch_name = OWNERS[owner]
    member, branch = sid(f"member:{owner}"), sid(f"branch:{branch_key}")
    insert(conn, "briefs", id=brief, org_id=org, branch_id=branch, owner_member_id=member, title=title,
           description=description, budget_amount=budget, budget_cap=50000, currency="INR",
           deadline=published + timedelta(days=21), required_creator_count=1, status="open", published_at=published,
           created_at=published - timedelta(days=1))
    for position, (item, platform, criteria) in enumerate(items, 1):
        insert(conn, "brief_deliverables", brief_id=brief, position=position, title=item, platform=platform,
               quantity=1, acceptance_criteria=criteria)
    for platform in dict.fromkeys(platform for _item, platform, _criteria in items):
        insert(conn, "brief_platforms", brief_id=brief, platform=platform)
    for slug in genres:
        conn.execute("INSERT INTO brief_genres(brief_id, genre_id) SELECT %s, id FROM genres WHERE slug = %s", (brief, slug))

    granted = conn.execute("SELECT granted FROM fn_claim_creator(%s, %s, %s, %s, %s)",
                           (org, creator, member, branch, brief)).fetchone()[0]
    if not granted:
        raise RuntimeError(f"seed claim for {key} was refused")
    claim = lookup(conn, "SELECT id FROM outreach_claims WHERE org_id=%s AND creator_id=%s AND released_at IS NULL",
                   org, creator)
    sent, accepted = published + timedelta(days=1), published + timedelta(days=2)
    insert(conn, "invitations", id=invitation, org_id=org, creator_id=creator, target="brief", brief_id=brief,
           claim_id=claim, sent_by_member_id=member, status="invited", message=message, sent_at=sent,
           expires_at=sent + timedelta(days=7), created_at=sent)
    update(conn, "invitations", invitation, status="accepted", responded_at=accepted,
           responded_by_user_id=sid(f"user:{key}"))
    update(conn, "outreach_claims", claim, claimed_at=sent, invited_at=sent, engaged_at=accepted,
           last_owner_activity_at=active_at)
    conn.execute("UPDATE brand_creator_relationships SET first_engaged_at=%s,last_engaged_at=%s "
                 "WHERE org_id=%s AND creator_id=%s", (accepted, accepted, org, creator))

    thread = sid(f"thread:dispute:{key}")
    insert(conn, "chat_threads", id=thread, thread_type="brand_creator", org_id=org, creator_id=creator,
           created_at=accepted)
    insert(conn, "chat_thread_origins", thread_id=thread, origin_type="invitation", invitation_id=invitation,
           created_at=accepted)
    insert(conn, "chat_participants", id=sid(f"participant:dispute:{key}:brand"), thread_id=thread,
           user_id=sid(f"user:{owner}"), side="brand", label=f"Lumen Beverages, contact {first}", org_member_id=member,
           branch_id=branch, is_primary_contact=True, role_label=f"Marketing, {branch_name}", added_at=accepted)
    insert(conn, "chat_participants", id=sid(f"participant:dispute:{key}:creator"), thread_id=thread,
           user_id=sid(f"user:{key}"), side="creator", label="Creator", added_at=accepted)
    for index, (side, body, when) in enumerate(chat):
        insert(conn, "chat_messages", id=sid(f"message:dispute:{key}:{index}"), thread_id=thread,
               sender_participant_id=sid(f"participant:dispute:{key}:{side}"),
               sender_user_id=sid(f"user:{owner if side == 'brand' else key}"),
               capacity="brand_member" if side == "brand" else "self", body=body, created_at=when)


def sign_and_fund(conn, key, owner, *, title, created, rounds, milestones):
    """Deal, one contract version accepted and signed by both sides (Bela signs), then Finance's hold activates it."""
    org, creator, deal, version = sid("org"), sid(f"creator:{key}"), sid(f"deal:dispute:{key}"), sid(f"contract:dispute:{key}:v1")
    owner_user, member = sid(f"user:{owner}"), sid(f"member:{owner}")
    total = sum(amount for _title, amount, *_rest in milestones)
    insert(conn, "deals", id=deal, org_id=org, branch_id=sid(f"branch:{OWNERS[owner][1]}"), creator_id=creator,
           thread_id=sid(f"thread:dispute:{key}"), title=title, source="brief", source_brief_id=sid(f"brief:dispute:{key}"),
           source_invitation_id=sid(f"invitation:dispute:{key}"), owner_member_id=member, currency="INR",
           created_by_user_id=owner_user, created_at=created)
    insert(conn, "deal_participants", deal_id=deal, user_id=owner_user, party="brand", participant_role="owner",
           org_member_id=member, added_by_user_id=owner_user, added_at=created)
    insert(conn, "deal_participants", deal_id=deal, user_id=sid(f"user:{key}"), party="creator",
           participant_role="creator", added_by_user_id=owner_user, added_at=created)
    insert(conn, "contract_versions", id=version, deal_id=deal, creator_id=creator, version_no=1,
           authored_by_user_id=owner_user, authored_by_party="brand", total_amount=total, currency="INR",
           payee_payout_account_id=sid(f"payout:{key}"), revision_rounds_included=rounds, created_at=created)
    for position, (name, amount, item, platform, criteria, due) in enumerate(milestones, 1):
        milestone = sid(f"cms:dispute:{key}:{position}")
        insert(conn, "contract_milestones", id=milestone, version_id=version, position=position, title=name,
               amount=amount, due_at=due)
        insert(conn, "contract_deliverables", version_id=version, position=position, title=item, platform=platform,
               acceptance_criteria=criteria, due_at=due, milestone_id=milestone)
    log(conn, created, owner, "deal.created", "deal", deal, deal)
    update(conn, "deals", deal, current_version_id=version, status="negotiating")
    sent, accepted, signed = created + timedelta(hours=2), created + timedelta(days=1), created + timedelta(days=1, hours=3)
    update(conn, "contract_versions", version, status="sent", sent_at=sent)
    log(conn, sent, owner, "contract.sent", "contract_version", version, deal)
    update(conn, "contract_versions", version, status="accepted", accepted_at=accepted)
    update(conn, "deals", deal, status="pending_signature")

    # Each signature consumes a fresh step-up proof of its signer.
    digest = hashlib.sha256(f"dispute-demo-contract:{key}:v1".encode()).digest()
    for signer, party in ((key, "creator"), ("bela", "brand")):
        proof = sid(f"stepup:dispute:{key}:{signer}")
        insert(conn, "step_up_events", id=proof, user_id=sid(f"user:{signer}"), purpose="contract_signature",
               method="totp", entity_type="contract_version", entity_id=version, succeeded=True,
               created_at=signed - timedelta(minutes=2))
        brand = party == "brand"
        insert(conn, "contract_signatures", deal_id=deal, version_id=version, signer_user_id=sid(f"user:{signer}"),
               party=party, capacity="authorized_signatory" if brand else "creator", org_id=org if brand else None,
               org_member_id=sid("member:bela") if brand else None, creator_id=None if brand else creator,
               authority_snapshot="{}", content_hash=digest, step_up_event_id=proof, auth_method="totp",
               signed_at=signed)
    update(conn, "contract_versions", version, status="signed", signed_at=signed)
    update(conn, "deals", deal, signed_version_id=version, status="pending_funding")

    funded, hold = created + timedelta(days=2), sid(f"hold:dispute:{key}")
    insert(conn, "payment_holds", id=hold, deal_id=deal, amount=total, currency="INR", status="held",
           funder_member_id=sid("member:fiona"), provider="demo_psp", authorized_at=funded, created_at=funded)
    insert(conn, "payment_ledger", deal_id=deal, hold_id=hold, entry_type="hold_authorized", direction="in",
           amount=total, currency="INR", created_at=funded)
    log(conn, funded, "fiona", "payment.hold_placed", "payment_hold", hold, deal)
    update(conn, "deals", deal, funding_status="pending_authorization")
    update(conn, "deals", deal, funding_status="held")
    update(conn, "deals", deal, status="active", activated_at=funded)
    items = [row[0] for row in conn.execute("SELECT id FROM deliverables WHERE deal_id=%s ORDER BY position",
                                            (deal,)).fetchall()]
    return deal, hold, total, items


def submit(conn, key, position, item, when, link):
    submission = sid(f"submission:dispute:{key}:{position}")
    update(conn, "deliverables", item, status="in_progress")
    insert(conn, "deliverable_submissions", id=submission, deliverable_id=item, submission_no=1,
           submitted_by_user_id=sid(f"user:{key}"), link_url=link, submitted_at=when)
    update(conn, "deliverables", item, status="submitted")
    update(conn, "deliverables", item, status="under_review", submitted_at=when)
    log(conn, when, key, "deliverable.submitted", "deliverable", item, sid(f"deal:dispute:{key}"), creator=key)
    return submission


def approve_and_release(conn, key, position, item, submission, hold, total, when):
    """Riya approves the work and releases its milestone (inside her 5,000 release limit)."""
    deal, riya = sid(f"deal:dispute:{key}"), sid("member:riya")
    insert(conn, "deliverable_reviews", submission_id=submission, reviewer_member_id=riya, decision="approved",
           created_at=when)
    update(conn, "deliverables", item, status="approved", approved_by_member_id=riya, approved_at=when)
    milestone, amount = conn.execute("SELECT m.id, m.amount FROM deliverables d JOIN milestones m ON m.id = d.milestone_id "
                                     "WHERE d.id = %s", (item,)).fetchone()
    release = sid(f"release:dispute:{key}:{position}")
    insert(conn, "payment_releases", id=release, deal_id=deal, hold_id=hold, milestone_id=milestone, deliverable_id=item,
           amount=amount, currency="INR", status="paid", requested_by_member_id=riya,
           approved_deliverable_by_member_id=riya, payee_payout_account_id=sid(f"payout:{key}"), paid_at=when,
           created_at=when)
    insert(conn, "payment_ledger", deal_id=deal, hold_id=hold, release_id=release, entry_type="release",
           direction="out", amount=amount, currency="INR", created_at=when)
    update(conn, "milestones", milestone, status="released", released_at=when)
    paid = lookup(conn, "SELECT sum(amount) FROM payment_releases WHERE deal_id=%s AND status='paid'", deal)
    funding = "released" if paid >= total else "partially_released"
    update(conn, "payment_holds", hold, status=funding)
    update(conn, "deals", deal, funding_status=funding)
    log(conn, when, "riya", "release.paid", "payment_release", release, deal)


def complete(conn, key, when):
    """Riya completes the deal and closes the brief. The finished deal releases the outreach claim."""
    org, creator, deal = sid("org"), sid(f"creator:{key}"), sid(f"deal:dispute:{key}")
    update(conn, "deals", deal, status="completed", completed_at=when)
    log(conn, when, "riya", "deal.completed", "deal", deal, deal)
    update(conn, "briefs", sid(f"brief:dispute:{key}"), status="closed", closed_at=when,
           closed_by_member_id=sid("member:riya"))
    conn.execute("UPDATE outreach_claims SET released_at=%s WHERE org_id=%s AND creator_id=%s "
                 "AND release_reason='deal_completed'", (when, org, creator))
    conn.execute("UPDATE brand_creator_relationships SET last_engaged_at=%s,preferred_contact_until=%s "
                 "WHERE org_id=%s AND creator_id=%s", (when, when + timedelta(days=90), org, creator))


def review(conn, key, direction, rating, body, when):
    """A submitted review. Brand reviews are written by the deal owner (Riya) and signed by the brand and branch."""
    brand = direction == "brand_to_creator"
    review_id = sid(f"review:dispute:{key}:{direction}")
    insert(conn, "reviews", id=review_id, cycle_id=sid(f"cycle:dispute:{key}"), creator_id=sid(f"creator:{key}"),
           org_id=sid("org"), branch_id=sid("branch:mum"), direction=direction, status="submitted",
           author_user_id=sid("user:riya") if brand else sid(f"user:{key}"),
           author_member_id=sid("member:riya") if brand else None, overall_rating=rating, body=body,
           submitted_at=when, created_at=when, updated_at=when)
    deal = sid(f"deal:dispute:{key}")
    if brand:
        log(conn, when, "riya", "review.submitted", "review", review_id, deal)
    else:
        log(conn, when, key, "review.submitted", "review", review_id, deal, creator=key)


def open_cycle(conn, key, when):
    """The first submitted review opens a 14 day cycle. Both reviews are revealed together."""
    insert(conn, "review_cycles", id=sid(f"cycle:dispute:{key}"), deal_id=sid(f"deal:dispute:{key}"),
           creator_id=sid(f"creator:{key}"), org_id=sid("org"), branch_id=sid("branch:mum"), opens_at=when,
           closes_at=when + timedelta(days=14), created_at=when)


def seed_isha(conn, now):
    engage(conn, "isha", "riya", title="Monsoon Getaway Reels",
           description="A travel reel and a story set from a monsoon weekend trip, with Lumen sparkling water in "
                       "the cooler bag.",
           budget=9000, genres=["lifestyle", "travel"], published=ago(now, 40),
           items=[("Travel reel", "instagram", REEL), ("Story set", "instagram", STORIES)],
           message="Your Lonavala weekend posts are lovely. Would you take Lumen along on the next trip?",
           active_at=ago(now, 14), chat=[
               ("brand", "Thanks for accepting, Isha! We would love a travel reel and a story set from your monsoon "
                         "weekend.", ago(now, 38, 2)),
               ("creator", "Lovely. I will keep the bottle in natural shots, nothing staged.", ago(now, 38, 1)),
               ("brand", "Both pieces are approved and the payments are released. Thank you!", ago(now, 14, 2)),
               ("creator", "Thank you, that was quick. Happy to work together again.", ago(now, 14, 1)),
           ])
    deal, hold, total, items = sign_and_fund(conn, "isha", "riya", title="Monsoon Getaway Reels: Isha",
                                             created=ago(now, 37), rounds=2, milestones=[
        ("Travel reel approved", 5000, "Travel reel", "instagram", REEL, ago(now, 16)),
        ("Story set approved", 4000, "Story set", "instagram", STORIES, ago(now, 14)),
    ])
    first = submit(conn, "isha", 1, items[0], ago(now, 18), "https://instagram.example/reel/isha-monsoon")
    approve_and_release(conn, "isha", 1, items[0], first, hold, total, ago(now, 17))
    second = submit(conn, "isha", 2, items[1], ago(now, 15), "https://instagram.example/stories/isha-monsoon")
    approve_and_release(conn, "isha", 2, items[1], second, hold, total, ago(now, 14))
    complete(conn, "isha", ago(now, 12))
    open_cycle(conn, "isha", ago(now, 11))
    review(conn, "isha", "brand_to_creator", 5,
           "Isha planned the shoot around the weather and delivered both pieces ahead of schedule. Natural product "
           "shots and clear updates throughout.", ago(now, 11))
    review(conn, "isha", "creator_to_brand", 4,
           "Clear brief and quick approvals, and each payment arrived the day the work was approved. The usage terms "
           "could have been explained earlier.", ago(now, 9))
    conn.execute("SELECT fn_reveal_due_reviews()")
    conn.execute("UPDATE review_cycles SET revealed_at=%s WHERE id=%s AND revealed_at IS NOT NULL",
                 (ago(now, 9), sid("cycle:dispute:isha")))


def seed_zoya(conn, now):
    engage(conn, "zoya", "riya", title="Street Snack Pairings",
           description="One reel and a story set pairing a Mumbai street snack with Lumen citrus soda.",
           budget=7500, genres=["food"], published=ago(now, 30),
           items=[("Pairing reel", "instagram", REEL), ("Story set", "instagram", STORIES)],
           message="Vada pav and citrus soda? We think you would make it look great.",
           active_at=ago(now, 7), chat=[
               ("brand", "Hi Zoya, welcome! We are thinking vada pav with the citrus soda: one reel and a story set.",
                ago(now, 28, 2)),
               ("creator", "Love it. I know the perfect stall in Dadar.", ago(now, 28, 1)),
               ("brand", "Both approved and paid. Thanks Zoya!", ago(now, 7, 2)),
               ("creator", "Thank you! The reel is doing really well.", ago(now, 7, 1)),
           ])
    deal, hold, total, items = sign_and_fund(conn, "zoya", "riya", title="Street Snack Pairings: Zoya",
                                             created=ago(now, 27), rounds=2, milestones=[
        ("Pairing reel approved", 4500, "Pairing reel", "instagram", REEL, ago(now, 9)),
        ("Story set approved", 3000, "Story set", "instagram", STORIES, ago(now, 7)),
    ])
    first = submit(conn, "zoya", 1, items[0], ago(now, 11), "https://instagram.example/reel/zoya-vadapav")
    approve_and_release(conn, "zoya", 1, items[0], first, hold, total, ago(now, 10))
    second = submit(conn, "zoya", 2, items[1], ago(now, 8), "https://instagram.example/stories/zoya-vadapav")
    approve_and_release(conn, "zoya", 2, items[1], second, hold, total, ago(now, 7))
    complete(conn, "zoya", ago(now, 5))
    open_cycle(conn, "zoya", ago(now, 3))
    review(conn, "zoya", "creator_to_brand", 5,
           "A fun brief and a team that answered within the hour. Approvals were quick and the payment was on time.",
           ago(now, 3))


def seed_tara(conn, now):
    engage(conn, "tara", "aman", title="Old Delhi Food Walk",
           description="A long-form food walk through Old Delhi with Lumen sparkling water between tastings.",
           budget=24000, genres=["food", "travel"], published=ago(now, 25),
           items=[("Food walk video", "youtube", "8 to 12 minute video, Lumen shown at two tasting stops, link in "
                                                 "the description")],
           message="Your Lucknow food walk was brilliant. Would you film one in Old Delhi with us?",
           active_at=ago(now, 3, 2), chat=[
               ("brand", "Welcome aboard, Tara! The launch post is built around the food walk, so the due date in the "
                         "contract matters.", ago(now, 23, 2)),
               ("creator", "Thanks Aman. I will film around Chandni Chowk over the next two weekends.", ago(now, 23, 1)),
               ("brand", "Hi Tara, checking in. Is the video on track for this week's deadline?", ago(now, 5)),
               ("creator", "Sorry, I was unwell and lost a week of shooting. Can we move the date by seven days?",
                ago(now, 4)),
               ("brand", "The launch post is fixed for this week, so I cannot move it on my own. I have to raise it "
                         "with the team.", ago(now, 3, 2)),
           ])
    update(conn, "briefs", sid("brief:dispute:tara"), status="filled", filled_at=ago(now, 23))
    deal, hold, total, items = sign_and_fund(conn, "tara", "aman", title="Old Delhi Food Walk: Tara",
                                             created=ago(now, 22), rounds=2, milestones=[
        ("Food walk video approved", 24000, "Food walk video", "youtube",
         "8 to 12 minute video, Lumen shown at two tasting stops, link in the description", ago(now, 3)),
    ])
    update(conn, "deliverables", items[0], status="in_progress")

    # Aman (Marketing) can only request a dispute. Bela confirms it in the Approvals queue, which freezes the hold.
    dispute, request = sid("dispute:tara"), sid("approval:dispute:tara")
    requested, confirmed = ago(now, 1, 2), ago(now, 0, 20)
    insert(conn, "disputes", id=dispute, deal_id=deal, org_id=sid("org"), creator_id=sid("creator:tara"),
           deliverable_id=items[0], reason="deadline_missed", raised_by_party="brand",
           requested_by_user_id=sid("user:aman"), requested_at=requested, created_at=requested)
    insert(conn, "approval_requests", id=request, org_id=sid("org"), branch_id=sid("branch:del"), approval_type="other",
           subject_type="dispute", subject_id=dispute, requested_by_member_id=sid("member:aman"), amount=total,
           currency="INR", reason=TARA_OPENING, required_permission=k.ORG_DISPUTES_DISPUTE_RAISE,
           created_at=requested)
    log(conn, requested, "aman", "dispute.requested", "dispute", dispute, deal)
    proof = sid("stepup:dispute:tara:confirm")
    insert(conn, "step_up_events", id=proof, user_id=sid("user:bela"), purpose="dispute_action", method="totp",
           entity_type="deal", entity_id=deal, succeeded=True, created_at=confirmed - timedelta(minutes=1),
           expires_at=confirmed + timedelta(minutes=9), consumed_at=confirmed)
    update(conn, "approval_requests", request, status="approved", decided_by_member_id=sid("member:bela"),
           decided_at=confirmed, decision_note="Confirmed. The deadline passed with no submission.")
    log(conn, confirmed, "bela", "approval.approved", "approval_request", request, deal)
    update(conn, "disputes", dispute, status="evidence_open", confirmed_by_user_id=sid("user:bela"),
           confirm_step_up_event_id=proof, confirmed_at=confirmed, evidence_opens_at=confirmed,
           evidence_closes_at=confirmed + timedelta(hours=72), amount_in_dispute=total)
    log(conn, confirmed, "bela", "dispute.raised", "dispute", dispute, deal)
    insert(conn, "dispute_evidence", id=sid("evidence:dispute:tara:1"), dispute_id=dispute, party="brand",
           kind="statement", submitted_by_user_id=sid("user:aman"), statement=TARA_OPENING, created_at=confirmed)
    reply = ago(now, 0, 10)
    insert(conn, "dispute_evidence", id=sid("evidence:dispute:tara:2"), dispute_id=dispute, party="creator",
           kind="statement", submitted_by_user_id=sid("user:tara"), statement=TARA_REPLY, created_at=reply)
    log(conn, reply, "tara", "dispute.evidence_added", "dispute", dispute, deal, creator="tara")


def seed_rohan(conn, now):
    engage(conn, "rohan", "riya", title="Morning Workout Hydration",
           description="A workout reel and a story set showing Lumen as the post-workout drink.",
           budget=16000, genres=["fitness"], published=ago(now, 20),
           items=[("Workout reel", "instagram", "30 to 45 second reel, the bottle on screen in the first 5 seconds"),
                  ("Story set", "instagram", STORIES)],
           message="Your home workout series fits our new range. Would you feature Lumen after a session?",
           active_at=ago(now, 5, 2), chat=[
               ("brand", "Hi Rohan, thanks for accepting! One workout reel and a story set. The bottle needs to be on "
                         "screen in the first five seconds of the reel.", ago(now, 18, 2)),
               ("creator", "Sounds good. I will film the stories this week and the reel after.", ago(now, 18, 1)),
               ("brand", "Stories are approved and paid. For the reel, please check my notes: the bottle has to be on "
                         "screen in the first five seconds.", ago(now, 5, 2)),
               ("creator", "The cold open is part of my format. The bottle is on screen from 0:07, as we agreed on the "
                           "call. I would rather not reshoot.", ago(now, 4)),
           ])
    update(conn, "briefs", sid("brief:dispute:rohan"), status="filled", filled_at=ago(now, 18))
    deal, hold, total, items = sign_and_fund(conn, "rohan", "riya", title="Morning Workout Hydration: Rohan",
                                             created=ago(now, 17), rounds=1, milestones=[
        ("Workout reel approved", 12000, "Workout reel", "instagram",
         "30 to 45 second reel, the bottle on screen in the first 5 seconds", ago(now, -6)),
        ("Story set approved", 4000, "Story set", "instagram", STORIES, ago(now, 7)),
    ])
    stories = submit(conn, "rohan", 2, items[1], ago(now, 9), "https://instagram.example/stories/rohan-workout")
    approve_and_release(conn, "rohan", 2, items[1], stories, hold, total, ago(now, 8))
    reel = submit(conn, "rohan", 1, items[0], ago(now, 6), "https://instagram.example/reel/rohan-workout")
    # The only included revision round: the database counts it (revisions_used 1 of 1).
    insert(conn, "deliverable_reviews", submission_id=reel, reviewer_member_id=sid("member:riya"),
           decision="changes_requested", created_at=ago(now, 5, 2),
           comments="The bottle needs to be on screen in the first five seconds, as the acceptance criteria say. "
                    "Please reshoot the opening.")
    update(conn, "deliverables", items[0], status="changes_requested")

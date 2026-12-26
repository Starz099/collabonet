from fastapi import HTTPException
from .permissions import allowed, message_actions, require
from .repository import event, throttle

def conversations(conn, uid):
    rows = conn.execute("""SELECT t.id,t.thread_type,t.last_message_at,
        COALESCE(o.name,c.display_name) AS brand_name,c.display_name AS creator_name,ao.name AS agency_name,t.org_id,t.agency_org_id,t.creator_id,
        oc.display_name AS other_name,c.owner_user_id AS creator_owner,
        COALESCE(r.pinned,false) pinned,COALESCE(r.muted,false) muted,COALESCE(r.archived,false) archived,
        (SELECT count(*) FROM chat_messages m LEFT JOIN chat_messages lr ON lr.id=r.last_read_message_id
          WHERE m.thread_id=t.id AND m.deleted_at IS NULL AND m.sender_user_id IS DISTINCT FROM %s
          AND (lr.id IS NULL OR (m.created_at,m.id)>(lr.created_at,lr.id))) AS unread,
        (SELECT CASE WHEN m.deleted_at IS NOT NULL THEN 'Deleted message' ELSE COALESCE(m.body,'Attachment') END
          FROM chat_messages m WHERE m.thread_id=t.id ORDER BY m.created_at DESC,m.id DESC LIMIT 1) AS preview
        ,(SELECT m.sender_user_id FROM chat_messages m WHERE m.thread_id=t.id ORDER BY m.created_at DESC,m.id DESC LIMIT 1) last_sender,
        (SELECT origin_type FROM chat_thread_origins WHERE thread_id=t.id ORDER BY id LIMIT 1) origin_type
        FROM chat_threads t JOIN chat_participants p ON p.thread_id=t.id AND p.user_id=%s AND p.removed_at IS NULL
        LEFT JOIN creators c ON c.id=t.creator_id LEFT JOIN creators oc ON oc.id=t.other_creator_id
        LEFT JOIN organizations o ON o.id=t.org_id LEFT JOIN organizations ao ON ao.id=t.agency_org_id LEFT JOIN chat_read_state r ON r.thread_id=t.id AND r.user_id=%s
        ORDER BY pinned DESC,t.last_message_at DESC NULLS LAST,t.id""",(uid,uid,uid)).fetchall()
    result=[]
    for row in rows:
        p=allowed(conn,row["id"],uid)
        if not p: continue
        if row["thread_type"]=="brand_agency":
            row["name"] = row["brand_name"] if p["side"]=="agency" else row["agency_name"]
        else:
            row["name"] = (row["creator_name"] if p["side"]=="brand" else row["brand_name"]) if row["thread_type"]=="brand_creator" else (
                row["other_name"] if row["creator_owner"]==uid else row["creator_name"])
        row["workspace_id"] = row["agency_org_id"] if p["side"]=="agency" else row["org_id"] if p["side"]=="brand" else row["creator_id"]
        row["preview_mine"]=row.pop("last_sender")==uid
        row["can_write"]=bool(allowed(conn,row["id"],uid,True))
        # The private side channel (creator.inbox.side_channel.*) and brand notes have their own keys.
        row["can_notes"]=row["thread_type"]=="brand_creator" and bool(allowed(conn,row["id"],uid,"notes_read"))
        row["can_notes_write"]=row["thread_type"]=="brand_creator" and bool(allowed(conn,row["id"],uid,"notes_write"))
        row["side"]=p["side"]
        for k in ("creator_owner","brand_name","creator_name","other_name","agency_name","creator_id","org_id","agency_org_id"): row.pop(k,None)
        result.append(row)
    return result

def message_rows(conn, thread_id, uid, before=None, limit=50, q=None, pinned=False):
    require(conn,thread_id,uid)
    if before and not conn.execute("SELECT 1 FROM chat_messages WHERE id=%s AND thread_id=%s",(before,thread_id)).fetchone():
        raise HTTPException(400,"Invalid cursor")
    rows=conn.execute("""SELECT m.id,m.thread_id,m.sender_user_id,m.kind,
      CASE WHEN m.deleted_at IS NULL THEN m.body END AS body,m.created_at,m.edited_at,m.deleted_at,
      m.reply_to_message_id,m.pinned_at,m.client_id,COALESCE(p.label,'System') AS sender_label,p.role_label,u.full_name AS sender_name,
      COALESCE((SELECT jsonb_agg(jsonb_build_object('id',f.id,'name',f.original_name,'mime_type',f.mime_type,'size_bytes',f.size_bytes))
          FROM chat_message_attachments a JOIN files f ON f.id=a.file_id
          WHERE a.message_id=m.id AND f.scan_status='clean' AND m.deleted_at IS NULL),'[]') attachments,
      COALESCE((SELECT jsonb_agg(jsonb_build_object('emoji',x.emoji,'count',x.n,'mine',x.mine))
         FROM (SELECT emoji,count(*) n,bool_or(user_id=%s) mine FROM chat_reactions WHERE message_id=m.id GROUP BY emoji) x
         WHERE m.deleted_at IS NULL),'[]') reactions
      FROM chat_messages m LEFT JOIN chat_participants p ON p.id=m.sender_participant_id LEFT JOIN users u ON u.id=m.sender_user_id
      WHERE m.thread_id=%s AND (%s::uuid IS NULL OR (m.created_at,m.id) < (SELECT created_at,id FROM chat_messages WHERE id=%s))
      AND (NOT %s OR m.pinned_at IS NOT NULL)
      AND (%s::text IS NULL OR (m.deleted_at IS NULL AND (strpos(lower(COALESCE(m.body,'')),lower(%s))>0
        OR EXISTS(SELECT 1 FROM chat_message_attachments ma JOIN files f ON f.id=ma.file_id
          WHERE ma.message_id=m.id AND f.scan_status='clean' AND strpos(lower(f.original_name),lower(%s))>0))))
      ORDER BY m.created_at DESC,m.id DESC LIMIT %s""",(uid,thread_id,before,before,pinned,q,q,q,limit+1)).fetchall()
    more=len(rows)>limit
    rows=rows[:limit]
    for m in rows:
        m["mine"]=m.pop("sender_user_id")==uid
    return {"messages":list(reversed(rows)),"next_cursor":rows[-1]["id"] if rows and more else None}

def send(conn, thread_id, uid, data):
    # Serialize writes per thread: ordered commits, retries, attachment consumption and pin limit.
    conn.execute("SELECT id FROM chat_threads WHERE id=%s FOR UPDATE",(thread_id,))
    p=require(conn,thread_id,uid,"read")
    existing=conn.execute("SELECT id FROM chat_messages WHERE thread_id=%s AND sender_user_id=%s AND client_id=%s",(thread_id,uid,data.client_id)).fetchone()
    if existing: return existing
    throttle(conn,uid)
    if not data.body.strip() and not data.file_ids: raise HTTPException(422,"Empty message")
    if len(set(data.file_ids))!=len(data.file_ids): raise HTTPException(422,"Duplicate attachments")
    if data.reply_to and not conn.execute("SELECT 1 FROM chat_messages WHERE id=%s AND thread_id=%s AND deleted_at IS NULL",(data.reply_to,thread_id)).fetchone():
        raise HTTPException(422,"Invalid reply")
    files=[]
    for fid in data.file_ids:
        f=conn.execute("""SELECT f.id,f.mime_type FROM files f JOIN chat_uploads up ON up.file_id=f.id
          WHERE f.id=%s AND f.uploaded_by=%s AND up.thread_id=%s AND up.completed_at IS NOT NULL
          AND up.consumed_at IS NULL AND up.expires_at>now() AND f.scan_status='clean' FOR UPDATE OF up""",(fid,uid,thread_id)).fetchone()
        if not f: raise HTTPException(422,"Attachment unavailable or awaiting scan")
        files.append(f)
    # One key per part of the message: text, links, documents, media and voice notes (section 10.7).
    for action in sorted(message_actions(data.body,[f["mime_type"] for f in files])):
        require(conn,thread_id,uid,action)
    kind="voice_note" if len(files)==1 and files[0]["mime_type"].startswith("audio/") else "attachment" if files else "text"
    capacity="brand_member" if p["side"] in ("brand","agency") else "manager_on_behalf" if p["creator_manager_id"] else "self"
    row=conn.execute("""INSERT INTO chat_messages(thread_id,sender_participant_id,sender_user_id,capacity,kind,body,reply_to_message_id,client_id,created_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,clock_timestamp()) RETURNING id""",
        (thread_id,p["id"],uid,capacity,kind,data.body.strip() or None,data.reply_to,data.client_id)).fetchone()
    for f in files:
        conn.execute("INSERT INTO chat_message_attachments(message_id,file_id) VALUES (%s,%s)",(row["id"],f["id"]))
        conn.execute("UPDATE chat_uploads SET consumed_at=now() WHERE file_id=%s",(f["id"],))
    for recipient in conn.execute("SELECT user_id FROM chat_participants WHERE thread_id=%s AND removed_at IS NULL AND user_id<>%s",(thread_id,uid)).fetchall():
        rid=recipient["user_id"]
        if allowed(conn,thread_id,rid) and not conn.execute("SELECT 1 FROM chat_read_state WHERE thread_id=%s AND user_id=%s AND muted",(thread_id,rid)).fetchone():
            conn.execute("""INSERT INTO notifications(recipient_user_id,type,title,thread_id,entity_type,entity_id,deep_link)
                           VALUES (%s,'message.created','New message',%s,'chat_message',%s,%s)""",(rid,thread_id,row["id"],f"/messages/{thread_id}"))
    conn.execute("DELETE FROM chat_typing WHERE thread_id=%s AND user_id=%s",(thread_id,uid))
    event(conn,thread_id,"message.created")
    return row

def note_access(conn, tid, uid, write=False):
    p=require(conn,tid,uid,"notes_write" if write else "notes_read")
    # Both parties have side=creator in creator-creator chats; no private notes there.
    if p["thread_type"]!="brand_creator": raise HTTPException(403,"Private notes unavailable")
    return p

def message_access(conn, mid, uid, write=False):
    """write: False to read, or the action key (react, pin, edit_own, delete_own)."""
    m=conn.execute("SELECT * FROM chat_messages WHERE id=%s",(mid,)).fetchone()
    if not m: raise HTTPException(404,"Message unavailable")
    require(conn,m["thread_id"],uid,write)
    return m

def open_conversation(conn, uid, data):
    """Create/reuse only an accepted origin, resolving parties and contacts from the DB."""
    queries={
      "invitation": """SELECT i.org_id,i.creator_id,i.sent_by_member_id member_id,
        COALESCE(b.branch_id,e.branch_id) branch_id FROM invitations i
        LEFT JOIN briefs b ON b.id=i.brief_id LEFT JOIN events e ON e.id=i.event_id WHERE i.id=%s AND i.status='accepted'""",
      "application": """SELECT a.org_id,a.creator_id,b.owner_member_id member_id,b.branch_id
        FROM applications a JOIN briefs b ON b.id=a.brief_id WHERE a.id=%s AND a.status='accepted'""",
      "event_registration": """SELECT r.org_id,r.creator_id,e.owner_member_id member_id,e.branch_id
        FROM event_registrations r JOIN events e ON e.id=r.event_id WHERE r.id=%s AND r.status IN ('confirmed','attended')""",
      "collab_request": """SELECT from_creator_id creator_id,to_creator_id other_creator_id,NULL::uuid org_id
        FROM collab_requests WHERE id=%s AND status='accepted'"""
    }
    origin=conn.execute(queries[data.origin_type],(data.origin_id,)).fetchone()
    if not origin: raise HTTPException(404,"Accepted collaboration unavailable")
    creator=conn.execute("SELECT owner_user_id,display_name FROM creators WHERE id=%s AND status='active'",(origin["creator_id"],)).fetchone()
    if not creator: raise HTTPException(404,"Collaboration unavailable")
    org=origin["org_id"]; other=origin.get("other_creator_id")
    contact=(conn.execute("SELECT m.user_id,o.name FROM org_members m JOIN organizations o ON o.id=m.org_id WHERE m.id=%s AND m.org_id=%s AND m.status='active' AND o.status='active'",(origin["member_id"],org)).fetchone() if org else conn.execute("SELECT owner_user_id user_id,display_name name FROM creators WHERE id=%s AND status='active'",(other,)).fetchone())
    if not contact or uid not in (creator["owner_user_id"],contact["user_id"]): raise HTTPException(404,"Collaboration unavailable")
    throttle(conn,uid)
    # Lock per pair, not merely per origin, to avoid duplicate threads under concurrent acceptance.
    key=":".join(sorted([str(org or other),str(origin["creator_id"])]))
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",(key,))
    if org:
        row=conn.execute("SELECT id FROM chat_threads WHERE org_id=%s AND creator_id=%s",(org,origin["creator_id"])).fetchone()
    else:
        row=conn.execute("SELECT id FROM chat_threads WHERE thread_type='creator_creator' AND LEAST(creator_id,other_creator_id)=LEAST(%s::uuid,%s::uuid) AND GREATEST(creator_id,other_creator_id)=GREATEST(%s::uuid,%s::uuid)",(origin["creator_id"],other,origin["creator_id"],other)).fetchone()
    created=not row
    if created:
        row=conn.execute("INSERT INTO chat_threads(thread_type,org_id,creator_id,other_creator_id) VALUES (%s,%s,%s,%s) RETURNING id",("brand_creator" if org else "creator_creator",org,origin["creator_id"],other)).fetchone()
    tid=row["id"]
    column={"invitation":"invitation_id","application":"application_id","event_registration":"registration_id","collab_request":"collab_request_id"}[data.origin_type]
    conn.execute(f"INSERT INTO chat_thread_origins(thread_id,origin_type,{column}) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",(tid,data.origin_type,data.origin_id))
    if created:
        conn.execute("INSERT INTO chat_participants(thread_id,user_id,side,label) VALUES (%s,%s,'creator',%s)",(tid,creator["owner_user_id"],creator["display_name"]))
        conn.execute("""INSERT INTO chat_participants(thread_id,user_id,side,label,org_member_id,branch_id,is_primary_contact)
             VALUES (%s,%s,%s,%s,%s,%s,%s)""",(tid,contact["user_id"],"brand" if org else "creator",contact["name"],origin.get("member_id"),origin.get("branch_id"),bool(org)))
    require(conn,tid,uid,True)
    event(conn,tid,"conversation.updated")
    return row



import asyncio
import os
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool
from core.security import subject, verify_token
from . import schemas as s, service, attachments
from .permissions import allowed, require
from .repository import connection, user, event, throttle

router=APIRouter(prefix="/api/v1",tags=["messaging"])

@router.get("/conversations")
def list_conversations(sub=Depends(subject)):
    with connection() as c:
        u=user(c,sub)
        return {"user":u,"conversations":service.conversations(c,u["id"])}

@router.post("/conversations",status_code=201)
def open_thread(data:s.OpenConversation,sub=Depends(subject)):
    with connection() as c:
        return service.open_conversation(c,user(c,sub)["id"],data)

@router.get("/conversations/{tid}/messages")
def messages(tid:UUID,before:UUID|None=None,limit:int=Query(50,ge=1,le=100),q:str|None=Query(None,max_length=200),sub=Depends(subject)):
    with connection() as c:
        return service.message_rows(c,tid,user(c,sub)["id"],before,limit,q)

@router.post("/conversations/{tid}/messages",status_code=201)
def send(tid:UUID,data:s.MessageIn,sub=Depends(subject)):
    with connection() as c:
        return service.send(c,tid,user(c,sub)["id"],data)

@router.get("/conversations/{tid}/participants")
def participants(tid:UUID,sub=Depends(subject)):
    with connection() as c:
        uid=user(c,sub)["id"]; require(c,tid,uid)
        rows=c.execute("""SELECT p.user_id,p.label,p.role_label,r.last_read_message_id,r.delivered_message_id
        FROM chat_participants p LEFT JOIN chat_read_state r ON r.user_id=p.user_id AND r.thread_id=p.thread_id
        WHERE p.thread_id=%s AND p.removed_at IS NULL""",(tid,)).fetchall()
        return [r for r in rows if allowed(c,tid,r["user_id"])]

@router.patch("/conversations/{tid}/preferences")
def preferences(tid:UUID,data:s.Preferences,sub=Depends(subject)):
    with connection() as c:
        uid=user(c,sub)["id"]; require(c,tid,uid); throttle(c,uid)
        c.execute("""INSERT INTO chat_read_state(thread_id,user_id,pinned,muted,archived)
        VALUES (%s,%s,COALESCE(%s,false),COALESCE(%s,false),COALESCE(%s,false))
        ON CONFLICT(thread_id,user_id) DO UPDATE SET pinned=COALESCE(%s,chat_read_state.pinned),
        muted=COALESCE(%s,chat_read_state.muted),archived=COALESCE(%s,chat_read_state.archived)""",
        (tid,uid,data.pinned,data.muted,data.archived,data.pinned,data.muted,data.archived))
        return {"ok":True}

@router.post("/conversations/{tid}/read")
def receipt(tid:UUID,data:s.Receipt,sub=Depends(subject)):
    with connection() as c:
        uid=user(c,sub)["id"]; require(c,tid,uid)
        if not c.execute("SELECT 1 FROM chat_messages WHERE id=%s AND thread_id=%s",(data.message_id,tid)).fetchone():
            raise HTTPException(422,"Invalid receipt")
        # Fixed column names selected only from validated enum.
        cols=["delivered_message_id","last_read_message_id"] if data.kind=="read" else ["delivered_message_id"]
        c.execute("INSERT INTO chat_read_state(thread_id,user_id) VALUES (%s,%s) ON CONFLICT DO NOTHING",(tid,uid))
        for col in cols:
            c.execute(f"""UPDATE chat_read_state SET {col}=%s,last_read_at=now() WHERE thread_id=%s AND user_id=%s
                AND ({col} IS NULL OR EXISTS(SELECT 1 FROM chat_messages old_m,chat_messages new_m
                WHERE old_m.id=chat_read_state.{col} AND new_m.id=%s AND (old_m.created_at,old_m.id)<(new_m.created_at,new_m.id)))""",(data.message_id,tid,uid,data.message_id))
        return {"ok":True}

@router.get("/conversations/{tid}/notes")
def notes(tid:UUID,sub=Depends(subject)):
    with connection() as c:
        uid=user(c,sub)["id"]; p=service.note_access(c,tid,uid)
        return c.execute("""SELECT n.id,n.body,n.created_at,u.full_name FROM chat_internal_notes n JOIN users u ON u.id=n.author_user_id
            WHERE n.thread_id=%s AND n.side=%s AND n.deleted_at IS NULL ORDER BY n.created_at DESC LIMIT 100""",(tid,p["side"])).fetchall()

@router.post("/conversations/{tid}/notes")
def note(tid:UUID,data:s.Body,sub=Depends(subject)):
    with connection() as c:
        uid=user(c,sub)["id"]; p=service.note_access(c,tid,uid,True); throttle(c,uid)
        return c.execute("INSERT INTO chat_internal_notes(thread_id,side,author_user_id,body) VALUES (%s,%s,%s,%s) RETURNING id",
                         (tid,p["side"],uid,data.body)).fetchone()

@router.patch("/messages/{mid}")
def edit(mid:UUID,data:s.Body,sub=Depends(subject)):
    with connection() as c:
        uid=user(c,sub)["id"]; m=service.message_access(c,mid,uid,True)
        if m["sender_user_id"]!=uid or m["kind"]!="text" or m["deleted_at"]: raise HTTPException(403,"Cannot edit message")
        throttle(c,uid)
        c.execute("SELECT id FROM chat_messages WHERE id=%s FOR UPDATE",(mid,))
        c.execute("INSERT INTO chat_message_revisions(message_id,previous_body,changed_by) SELECT id,body,%s FROM chat_messages WHERE id=%s",(uid,mid))
        c.execute("UPDATE chat_messages SET body=%s,edited_at=now() WHERE id=%s AND deleted_at IS NULL",(data.body,mid))
        event(c,m["thread_id"],"message.updated")
        return {"ok":True}

@router.delete("/messages/{mid}")
def delete(mid:UUID,sub=Depends(subject)):
    with connection() as c:
        uid=user(c,sub)["id"]; m=service.message_access(c,mid,uid,True)
        if m["sender_user_id"]!=uid or m["kind"]=="system": raise HTTPException(403,"Cannot delete message")
        throttle(c,uid)
        c.execute("UPDATE chat_messages SET deleted_at=COALESCE(deleted_at,now()),pinned_at=NULL WHERE id=%s",(mid,))
        event(c,m["thread_id"],"message.deleted")
        return {"ok":True}

@router.post("/messages/{mid}/reactions")
def react(mid:UUID,data:s.Reaction,sub=Depends(subject)):
    with connection() as c:
        uid=user(c,sub)["id"]; m=service.message_access(c,mid,uid,True); throttle(c,uid)
        if m["deleted_at"]: raise HTTPException(422,"Deleted message")
        if data.active: c.execute("INSERT INTO chat_reactions VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",(mid,uid,data.emoji))
        else: c.execute("DELETE FROM chat_reactions WHERE message_id=%s AND user_id=%s AND emoji=%s",(mid,uid,data.emoji))
        event(c,m["thread_id"],"message.reaction")
        return {"ok":True}

@router.post("/messages/{mid}/pin")
def pin(mid:UUID,data:s.Typing,sub=Depends(subject)):
    with connection() as c:
        uid=user(c,sub)["id"]; m=service.message_access(c,mid,uid,True); throttle(c,uid)
        c.execute("SELECT id FROM chat_threads WHERE id=%s FOR UPDATE",(m["thread_id"],))
        if m["deleted_at"]: raise HTTPException(422,"Deleted message")
        if data.active and not m["pinned_at"] and c.execute("SELECT count(*) n FROM chat_messages WHERE thread_id=%s AND pinned_at IS NOT NULL",(m["thread_id"],)).fetchone()["n"]>=3:
            raise HTTPException(409,"Maximum three pinned messages")
        c.execute("UPDATE chat_messages SET pinned_at=CASE WHEN %s THEN now() ELSE NULL END WHERE id=%s",(data.active,mid))
        event(c,m["thread_id"],"message.updated")
        return {"ok":True}

@router.post("/conversations/{tid}/typing")
def typing(tid:UUID,data:s.Typing,sub=Depends(subject)):
    with connection() as c:
        uid=user(c,sub)["id"]; require(c,tid,uid,True); throttle(c,uid)
        if data.active: c.execute("""INSERT INTO chat_typing VALUES (%s,%s,now()+interval '5 seconds') ON CONFLICT(thread_id,user_id)
            DO UPDATE SET expires_at=excluded.expires_at""",(tid,uid))
        else: c.execute("DELETE FROM chat_typing WHERE thread_id=%s AND user_id=%s",(tid,uid))
        return {"ok":True}

@router.get("/conversations/{tid}/typing")
def typing_state(tid:UUID,sub=Depends(subject)):
    with connection() as c:
        uid=user(c,sub)["id"]; require(c,tid,uid)
        rows=c.execute("""SELECT user_id FROM chat_typing WHERE thread_id=%s AND user_id<>%s AND expires_at>now()""",(tid,uid)).fetchall()
        return {"typing":any(allowed(c,tid,r["user_id"],True) for r in rows)}

@router.post("/conversations/{tid}/attachments/upload-url")
def upload(tid:UUID,data:s.UploadIn,sub=Depends(subject)):
    with connection() as c: return attachments.prepare(c,tid,user(c,sub)["id"],data)

@router.post("/attachments/{fid}/complete")
def complete(fid:UUID,sub=Depends(subject)):
    with connection() as c: return attachments.complete(c,fid,user(c,sub)["id"])

@router.get("/attachments/{fid}/download-url")
def download(fid:UUID,sub=Depends(subject)):
    with connection() as c: return attachments.download(c,fid,user(c,sub)["id"])

def socket_state(token):
    sub=verify_token(token)
    with connection() as c:
        uid=user(c,sub)["id"]
        tids=[r["id"] for r in service.conversations(c,uid)]
        # Only invalidation, never private content. All REST reads reauthorize.
        return c.execute("SELECT COALESCE(max(id),0) n FROM chat_outbox WHERE thread_id=ANY(%s::uuid[])",(tids,)).fetchone()["n"],tuple(sorted(str(x) for x in tids))

@router.websocket("/ws/messaging")
async def websocket(ws:WebSocket):
    origins=[o.strip() for o in os.getenv("CORS_ORIGINS","").split(",") if o.strip()]
    if ws.headers.get("origin") not in origins:
        await ws.close(code=1008); return
    await ws.accept()
    try:
        data=await asyncio.wait_for(ws.receive_json(),timeout=5)
        if not isinstance(data,dict): raise ValueError()
        token=data.get("token","")
        if not isinstance(token,str) or len(token)>16000: raise ValueError()
        previous=None
        while True:
            current=await run_in_threadpool(socket_state,token)
            if previous!=current:
                await ws.send_json({"type":"sync"})
                previous=current
            try:
                msg=await asyncio.wait_for(ws.receive_json(),timeout=2)
                if isinstance(msg,dict) and msg.get("type")=="ping": await ws.send_json({"type":"pong"})
            except asyncio.TimeoutError: pass
    except HTTPException: await ws.close(code=1008)
    except (ValueError, asyncio.TimeoutError): await ws.close(code=1008)
    except WebSocketDisconnect: pass

@router.get("/attachments/{fid}/status")
def upload_status(fid:UUID,sub=Depends(subject)):
    with connection() as c:
        uid=user(c,sub)["id"]
        f=c.execute("""SELECT f.scan_status,u.thread_id FROM files f JOIN chat_uploads u ON u.file_id=f.id
            WHERE f.id=%s AND f.uploaded_by=%s AND u.expires_at>now()""",(fid,uid)).fetchone()
        if not f: raise HTTPException(404,"Upload unavailable")
        require(c,f["thread_id"],uid,True)
        return {"status":f["scan_status"]}

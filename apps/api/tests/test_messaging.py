import uuid
import psycopg
import pytest
from fastapi.testclient import TestClient
from db import seed
from db.seed import sid
from core.security import subject
from main import app

TID=sid("thread:cara")
@pytest.fixture
def client(db_url,monkeypatch):
    seed.run(db_url)
    monkeypatch.setenv("DATABASE_URL",db_url)
    with psycopg.connect(db_url) as c:
        for key in ("riya","cara","max","aman","nia","kabir","maya"):
            c.execute("UPDATE users SET neon_auth_subject=%s WHERE id=%s",(key,sid("user:"+key)))
    who={"sub":"riya"}
    app.dependency_overrides[subject]=lambda:who["sub"]
    try: yield TestClient(app),who,db_url
    finally: app.dependency_overrides.clear()

def test_unauthenticated():
    assert TestClient(app).get("/api/v1/conversations").status_code==401

def test_real_send_retry_and_two_accounts(client):
    http,who,_=client
    data={"client_id":str(uuid.uuid4()),"body":"Hello from brand"}
    endpoint=f"/api/v1/conversations/{TID}/messages"
    r=http.post(endpoint,json=data)
    assert r.status_code==201,r.text
    assert http.post(endpoint,json=data).json()==r.json()
    who["sub"]="cara"
    history=http.get(endpoint).json()["messages"]
    assert sum(m["body"]=="Hello from brand" for m in history)==1
    assert history[-1]["mine"] is False
    assert http.post(f"/api/v1/conversations/{TID}/read",json={"message_id":r.json()["id"]}).status_code==200

def test_creator_friend_chat_is_visible_only_to_its_participants(client):
    http,who,_=client
    tid=sid("thread:network:nia-kabir")
    who["sub"]="nia"
    nia=http.get(f"/api/v1/conversations/{tid}/messages")
    assert nia.status_code==200
    assert any("trail film" in message["body"] for message in nia.json()["messages"])
    assert any(message["mine"] for message in nia.json()["messages"])
    who["sub"]="kabir"
    kabir=http.get(f"/api/v1/conversations/{tid}/messages")
    assert kabir.status_code==200
    assert any(message["mine"] for message in kabir.json()["messages"])
    who["sub"]="maya"
    assert http.get(f"/api/v1/conversations/{tid}/messages").status_code==404

def test_note_isolation_and_permission_revocation(client):
    http,who,url=client
    notes=f"/api/v1/conversations/{TID}/notes"
    assert http.post(notes,json={"body":"Private budget"}).status_code==200
    who["sub"]="cara"
    assert http.get(notes).json()==[]
    who["sub"]="max"
    with psycopg.connect(url) as c:
        c.execute("UPDATE creator_managers SET status='revoked',revoked_at=now() WHERE id=%s",(sid("manager:cara:max"),))
    assert http.get(f"/api/v1/conversations/{TID}/messages").status_code==404
    who["sub"]="nonexistent"
    assert http.get("/api/v1/conversations").status_code==403

def test_search_pagination_and_reply_validation(client):
    http,_,_=client
    endpoint=f"/api/v1/conversations/{TID}/messages"
    page=http.get(endpoint+"?limit=1").json()
    assert len(page["messages"])==1 and page["next_cursor"]
    older=http.get(endpoint+"?before="+page["next_cursor"]).json()
    assert page["messages"][0]["id"] not in [m["id"] for m in older["messages"]]
    assert http.get(endpoint+"?q=deliverables").status_code==200
    assert http.post(endpoint,json={"client_id":str(uuid.uuid4()),"body":"no","reply_to":str(uuid.uuid4())}).status_code==422

def test_unaccepted_origin_rejected(client):
    http,_,_=client
    assert http.post("/api/v1/conversations",json={"origin_type":"invitation","origin_id":str(uuid.uuid4())}).status_code==404

def test_cross_branch_and_read_only(client):
    http,who,_=client
    who["sub"]="aman"
    assert http.get("/api/v1/conversations").json()["conversations"]==[]
    assert http.get(f"/api/v1/conversations/{TID}/messages").status_code==404
    assert http.post(f"/api/v1/conversations/{TID}/messages",json={"client_id":str(uuid.uuid4()),"body":"blocked"}).status_code==404

def test_edit_delete_reaction_and_preference(client):
    http,who,_=client
    endpoint=f"/api/v1/conversations/{TID}/messages"
    mid=http.post(endpoint,json={"client_id":str(uuid.uuid4()),"body":"original"}).json()["id"]
    assert http.patch(f"/api/v1/messages/{mid}",json={"body":"edited"}).status_code==200
    who["sub"]="cara"
    assert http.patch(f"/api/v1/messages/{mid}",json={"body":"not mine"}).status_code==403
    assert http.post(f"/api/v1/messages/{mid}/reactions",json={"emoji":"👍"}).status_code==200
    assert http.patch(f"/api/v1/conversations/{TID}/preferences",json={"pinned":True}).status_code==200
    assert http.get("/api/v1/conversations").json()["conversations"][0]["pinned"] is True
    who["sub"]="riya"
    assert http.delete(f"/api/v1/messages/{mid}").status_code==200
    assert http.get(endpoint).json()["messages"][-1]["body"] is None

def test_concurrent_retry(client):
    from concurrent.futures import ThreadPoolExecutor
    http,_,_=client
    data={"client_id":str(uuid.uuid4()),"body":"concurrent retry"}
    endpoint=f"/api/v1/conversations/{TID}/messages"
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:http.post(endpoint,json=data),range(2)))
    assert all(r.status_code==201 for r in results)
    assert results[0].json()==results[1].json()

def test_verified_jwt(monkeypatch):
    from types import SimpleNamespace
    from datetime import datetime,timezone,timedelta
    from cryptography.hazmat.primitives.asymmetric import rsa
    import jwt
    from core import security
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    monkeypatch.setenv("NEON_AUTH_ISSUER","https://auth.example")
    monkeypatch.setenv("NEON_AUTH_AUDIENCE","collabonet")
    monkeypatch.setenv("NEON_AUTH_JWKS_URL","https://auth.example/jwks")
    monkeypatch.setattr(security,"jwks",lambda _:SimpleNamespace(get_signing_key_from_jwt=lambda _:SimpleNamespace(key=key.public_key())))
    claims={"sub":"test-user","iss":"https://auth.example","aud":"collabonet","exp":datetime.now(timezone.utc)+timedelta(minutes=2)}
    assert security.verify_token(jwt.encode(claims,key,algorithm="RS256"))=="test-user"
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as err:
        security.verify_token(jwt.encode({**claims,"aud":"wrong"},key,algorithm="RS256"))
    assert err.value.status_code==401

def test_inbox_account_sides_and_pinned_search(client):
    http,who,url=client
    d=http.get("/api/v1/conversations").json()
    assert d["user"]["sides"]==["brand"]
    assert d["conversations"][0]["origin_type"]
    path=f"/api/v1/conversations/{TID}/messages"
    mid=http.post(path,json={"client_id":str(uuid.uuid4()),"body":"inbox integration pinned"}).json()["id"]
    assert http.post(f"/api/v1/messages/{mid}/pin",json={"active":True}).status_code==200
    assert mid in [m["id"] for m in http.get(path+"?pinned=true&q=integration").json()["messages"]]
    assert http.get("/api/v1/conversations").json()["conversations"][0]["preview_mine"] is True
    who["sub"]="cara"
    d=http.get("/api/v1/conversations").json()
    assert d["user"]["sides"]==["creator"] and not d["conversations"][0]["preview_mine"]
    assert any(p["full_name"] for p in http.get(f"/api/v1/conversations/{TID}/participants").json())
    who["sub"]="aman"
    assert http.get(path+"?pinned=true").status_code==404

def test_attachment_requires_clean_scan_and_authorized_preview(client,monkeypatch):
    from modules.messaging import attachments
    http,who,url=client
    class Storage:
        def generate_presigned_url(self,operation,Params,ExpiresIn):
            return "https://storage.example/"+operation+"/"+Params.get("ResponseContentDisposition","upload")
        def head_object(self,**kwargs):
            return {"ContentLength":3,"ContentType":"image/png","ETag":"test"}
        def copy_object(self,**kwargs):
            return {}
    monkeypatch.setattr(attachments,"storage",lambda:(Storage(),"test-bucket"))
    path=f"/api/v1/conversations/{TID}"
    r=http.post(path+"/attachments/upload-url",json={"filename":"private-photo.png","mime_type":"image/png","size_bytes":3})
    assert r.status_code==200,r.text
    fid=r.json()["id"]
    completed=http.post(f"/api/v1/attachments/{fid}/complete",json={})
    assert completed.json()["status"]=="pending"
    data={"client_id":str(uuid.uuid4()),"body":"photo","file_ids":[fid]}
    assert http.post(path+"/messages",json=data).status_code==422
    assert http.get(f"/api/v1/attachments/{fid}/download-url?inline=true").status_code==404
    # Emulate the trusted worker in this disposable DB; never an application API.
    with psycopg.connect(url) as c:
        c.execute("UPDATE files SET scan_status='clean' WHERE id=%s",(fid,))
    r=http.post(path+"/messages",json=data)
    assert r.status_code==201,r.text
    mid=r.json()["id"]
    who["sub"]="cara"
    assert http.get(f"/api/v1/attachments/{fid}/download-url?inline=true").json()["url"].endswith("/inline")
    assert http.get(f"/api/v1/attachments/{fid}/download-url").json()["url"].endswith("/attachment")
    assert mid in [m["id"] for m in http.get(path+"/messages?q=private-photo").json()["messages"]]
    who["sub"]="aman"
    assert http.get(f"/api/v1/attachments/{fid}/download-url?inline=true").status_code==404
    who["sub"]="riya"
    assert http.delete(f"/api/v1/messages/{mid}").status_code==200
    assert http.get(f"/api/v1/attachments/{fid}/download-url?inline=true").status_code==404


def test_http_sync_changes_receipts_and_revocation(client):
    http,who,url=client
    path=f"/api/v1/conversations/{TID}"
    first=http.get(path+"/sync").json()
    assert first["history"]["messages"]
    unchanged=http.get(path+"/sync",params={"after":first["revision"]}).json()
    assert unchanged["history"] is None and unchanged["pinned"] is None
    mid=http.post(path+"/messages",json={"client_id":str(uuid.uuid4()),"body":"HTTP polling message"}).json()["id"]
    who["sub"]="cara"
    updated=http.get(path+"/sync",params={"after":first["revision"]}).json()
    assert updated["history"]["messages"][-1]["id"]==mid
    assert updated["history"]["messages"][-1]["mine"] is False
    assert http.post(path+"/read",json={"message_id":mid,"kind":"read"}).status_code==200
    assert http.post(path+"/typing",json={"active":True}).status_code==200
    who["sub"]="riya"
    receipt=http.get(path+"/sync",params={"after":updated["revision"]}).json()
    assert receipt["history"] is None
    assert receipt["typing"]
    assert any(p["last_read_message_id"]==mid for p in receipt["participants"])
    assert http.patch(f"/api/v1/messages/{mid}",json={"body":"Edited over HTTP"}).status_code==200
    edited=http.get(path+"/sync",params={"after":updated["revision"]}).json()
    assert edited["history"]["messages"][-1]["body"]=="Edited over HTTP"
    assert http.post(f"/api/v1/messages/{mid}/pin",json={"active":True}).status_code==200
    pinned=http.get(path+"/sync",params={"after":edited["revision"]}).json()
    assert any(m["id"]==mid for m in pinned["pinned"])
    assert http.delete(f"/api/v1/messages/{mid}").status_code==200
    deleted=http.get(path+"/sync",params={"after":pinned["revision"]}).json()
    assert deleted["history"]["messages"][-1]["deleted_at"]
    assert all(m["id"]!=mid for m in deleted["pinned"])
    who["sub"]="aman"
    assert http.get(path+"/sync",params={"after":deleted["revision"]}).status_code==404
    who["sub"]="max"
    with psycopg.connect(url) as c:
        c.execute("UPDATE creator_managers SET status='revoked',revoked_at=now() WHERE id=%s",(sid("manager:cara:max"),))
    assert http.get(path+"/sync",params={"after":deleted["revision"]}).status_code==404


def test_http_sync_requires_auth_and_no_websocket_route():
    assert TestClient(app).get(f"/api/v1/conversations/{TID}/sync").status_code==401
    assert not any(getattr(route,"path","")=="/api/v1/ws/messaging" for route in app.routes)

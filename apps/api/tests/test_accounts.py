import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import jwt
import psycopg
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from core import security
from db import seed
from db.seed import sid
from main import app


@pytest.fixture
def auth(db_url,monkeypatch):
    seed.run(db_url)
    monkeypatch.setenv("DATABASE_URL",db_url)
    monkeypatch.setenv("NEON_AUTH_ISSUER","https://auth.example")
    monkeypatch.setenv("NEON_AUTH_AUDIENCE","collabonet")
    monkeypatch.setenv("NEON_AUTH_JWKS_URL","https://auth.example/jwks")
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    monkeypatch.setattr(security,"jwks",lambda _:SimpleNamespace(get_signing_key_from_jwt=lambda _:SimpleNamespace(key=key.public_key())))
    def headers(sub, **claims):
        return {"Authorization":"Bearer "+jwt.encode({"sub":sub,"iss":"https://auth.example","aud":"collabonet","exp":datetime.now(timezone.utc)+timedelta(minutes=5),**claims},key,algorithm="RS256")}
    with psycopg.connect(db_url) as c:
        for k in ("olivia","bela","riya","aman","fiona","cara","max"):
            c.execute("UPDATE users SET neon_auth_subject=%s WHERE id=%s",(k,sid("user:"+k)))
        c.execute('CREATE SCHEMA neon_auth')
        c.execute('CREATE TABLE neon_auth."user"(id text PRIMARY KEY,email text,name text,"emailVerified" boolean)')
        c.execute('INSERT INTO neon_auth."user" VALUES (%s,%s,%s,true),(%s,%s,%s,true),(%s,%s,%s,false),(%s,%s,%s,true)',
                  ("new-creator","new@example.test","New Creator","new-brand","brand@example.test","New Brand","unverified","bad@example.test","Unverified","collision","riya@lumen.example","Collision"))
    return TestClient(app),headers,db_url


def test_auth_missing_invalid_and_expired(auth,monkeypatch):
    http,h,_=auth
    assert http.get("/api/v1/account").status_code==401
    for claims in ({"aud":"wrong"},{"iss":"https://wrong.example"},{"exp":datetime.now(timezone.utc)-timedelta(seconds=1)},{"sub":""}):
        headers=h("riya",**{k:v for k,v in claims.items() if k!="sub"}) if "sub" not in claims else h("")
        assert http.get("/api/v1/account",headers=headers).status_code==401
    for name in ("NEON_AUTH_BASE_URL","NEON_AUTH_ISSUER","NEON_AUTH_AUDIENCE","NEON_AUTH_JWKS_URL"):
        monkeypatch.delenv(name)
    assert http.get("/api/v1/account",headers=h("riya")).status_code==503


@pytest.mark.parametrize("who,side,role,inbox",[
    ("olivia","brand","Owner",True),("bela","brand","Brand Manager",True),
    ("riya","brand","Marketing Employee",True),("fiona","brand","Finance",False),
    ("cara","creator","Creator (owner)",True),("max","creator","Operator",True)])
def test_assigned_roles(auth,who,side,role,inbox):
    http,h,_=auth
    r=http.get("/api/v1/account",headers=h(who));assert r.status_code==200,r.text
    a=r.json()["user"]
    assert side in a["sides"]
    workspace=next(w for w in a["workspaces"] if w["side"]==side)
    assert workspace["role"]==role
    assert (side in a["inbox_sides"])==inbox
    assert workspace["permissions"]
    assert all(p["key"] for p in workspace["effective"])


@pytest.mark.parametrize("role,allowed",[("branch_manager",True),("viewer",True),("finance",False)])
def test_brand_role_changes_and_revocation(auth,role,allowed):
    http,h,url=auth
    role_name={"branch_manager":"Branch Manager","viewer":"Viewer","finance":"Finance"}[role]
    with psycopg.connect(url) as c:
        c.execute("UPDATE org_member_roles SET revoked_at=now() WHERE member_id=%s",(sid("member:riya"),))
        c.execute("""INSERT INTO org_member_roles(org_id,member_id,role_id,branch_id)
                     SELECT %s,%s,id,%s FROM org_roles WHERE org_id=%s AND name=%s""",
                  (sid("org"),sid("member:riya"),sid("branch:mum"),sid("org"),role_name))
    a=http.get("/api/v1/account",headers=h("riya")).json()["user"]
    assert ("brand" in a["inbox_sides"])==allowed
    path=f"/api/v1/conversations/{sid('thread:cara')}"
    assert http.get(path+"/sync",headers=h("riya")).status_code==(200 if allowed else 404)
    r=http.post(path+"/messages",headers=h("riya"),json={"client_id":str(uuid.uuid4()),"body":"test"})
    assert r.status_code==(201 if role=="branch_manager" else 404)
    with psycopg.connect(url) as c:c.execute("UPDATE org_member_roles SET revoked_at=now() WHERE member_id=%s",(sid("member:riya"),))
    a=http.get("/api/v1/account",headers=h("riya")).json()["user"]
    workspace=next(w for w in a["workspaces"] if w["side"]=="brand")
    assert workspace["role"]=="No access yet" and workspace["effective"]==[]
    assert "brand" not in a["inbox_sides"]


@pytest.mark.parametrize("preset,allowed",[("Scheduler",False),("Negotiator",True),("Operator",True)])
def test_manager_scopes(auth,preset,allowed):
    http,h,url=auth
    with psycopg.connect(url) as c:
        c.execute("""UPDATE creator_managers SET role_id=(SELECT id FROM creator_roles WHERE creator_id=%s AND name=%s)
                     WHERE id=%s""",(sid("creator:cara"),preset,sid("manager:cara:max")))
    a=http.get("/api/v1/account",headers=h("max")).json()["user"]
    assert ("creator" in a["inbox_sides"])==allowed
    workspace=next(w for w in a["workspaces"] if w["side"]=="creator")
    assert not any(g["permission_key"]=="creator.payout.change" for g in workspace["permissions"])
    assert http.get(f"/api/v1/conversations/{sid('thread:cara')}/sync",headers=h("max")).status_code==(200 if allowed else 404)


@pytest.mark.parametrize("who,side",[("new-creator","creator"),("new-brand","brand")])
def test_first_login_onboarding_then_inbox(auth,who,side):
    http,h,_=auth
    assert http.get("/api/v1/account",headers=h(who)).json()["state"]=="onboarding"
    r=http.post("/api/v1/account/onboard",headers=h(who),json={"persona":side,"name":"New workspace"})
    assert r.status_code==201,r.text
    a=r.json()["user"];assert a["inbox_sides"]==[side]
    assert http.get("/api/v1/conversations",headers=h(who)).json()["conversations"]==[]
    other="creator" if side=="brand" else "brand"
    assert http.post("/api/v1/account/onboard",headers=h(who),json={"persona":other,"name":"Retry"}).json()["user"]["id"]==a["id"]
    assert http.get("/api/v1/account",headers=h(who)).json()["user"]["sides"]==[side]
    assert http.post("/api/v1/account/onboard",headers=h(who),json={"persona":side,"name":"Bad","role":"owner"}).status_code==422


def test_unverified_and_email_collision_no_role_escalation(auth):
    http,h,url=auth
    with psycopg.connect(url) as c:
        c.execute('UPDATE neon_auth."user" SET email=(SELECT email FROM users WHERE id=%s) WHERE id=%s',(sid("user:riya"),"collision"))
    for who,status in (("unverified",403),("collision",409)):
        assert http.post("/api/v1/account/onboard",headers=h(who),json={"persona":"brand","name":"New brand"}).status_code==status
        assert http.get("/api/v1/account",headers=h(who)).json()["state"]=="onboarding"
    assert http.get(f"/api/v1/conversations/{sid('thread:cara')}/sync",headers=h("collision")).status_code==403

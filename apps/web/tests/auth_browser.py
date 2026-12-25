"""Run against disposable local API/Vite with fixture JWTs. No real provider calls."""
import json
import os
from playwright.sync_api import sync_playwright,expect
tokens=json.load(open(os.environ["COLLABONET_LOCAL_TEST_TOKENS"]))
base=os.environ.get("COLLABONET_TEST_WEB_URL","http://127.0.0.1:5173")
api_base=os.environ.get("COLLABONET_TEST_API_URL","http://127.0.0.1:8000")
tid="30ca501d-05d6-5021-a215-3569ea7cad9f"
errors=[]
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ.get("COLLABONET_TEST_CHROMIUM"),headless=True,args=["--no-sandbox","--no-zygote","--disable-dev-shm-usage","--no-proxy-server"])
    def page(who,signed=False,broken=False,fail=False,viewport=None,token_mode=None):
        c=browser.new_context(viewport=viewport or {"width":1440,"height":900})
        state={"signed":signed,"verified":signed,"tokens":0,"signins":0,"verification_calls":0,"session_error":False,"verifier":False,"token_mode":token_mode}
        def intercept(route):
            url=route.request.url
            headers={"access-control-allow-origin":base,"access-control-allow-credentials":"true","access-control-allow-methods":"GET,POST,OPTIONS","access-control-allow-headers":"*"}
            user={"id":who,"name":who,"email":who+"@example.test","emailVerified":state["verified"]}
            session={"id":"test","userId":who,"token":tokens[who],"expiresAt":"2099-12-31T00:00:00Z"}
            if "/sign-in/email" in url and fail:
                route.fulfill(status=401,json={"message":"Invalid email or password"},headers=headers)
                return
            if "/sign-up/email" in url:
                state["signed"]=True;state["verified"]=False;state["signins"]+=1
                user["emailVerified"]=False
                data={"user":user}
            elif "/sign-in/email" in url:state["signed"]=True;state["signins"]+=1;data={"user":user,"session":session,"token":tokens[who]}
            elif "/sign-in/social" in url:
                state["signed"]=True;state["signins"]+=1
                body=route.request.post_data_json
                assert body["provider"]=="google"
                assert body["callbackURL"]==base+"/start?next=%2Fbrand%2Finbox%2F"+tid
                data={"url":body["callbackURL"]+"&neon_auth_session_verifier=test-only-verifier","redirect":True}
            elif "/email-otp/verify-email" in url:
                state["signed"]=True;state["verified"]=True;state["verification_calls"]+=1
                data={"user":user,"session":session,"token":tokens[who]}
            elif "/email-otp/send-verification-otp" in url:
                state["verification_calls"]+=1;data={"success":True}
            elif "/sign-out" in url:state["signed"]=False;data={"success":True}
            elif "/get-session" in url:
                if "neon_auth_session_verifier=test-only-verifier" in url:state["verifier"]=True
                if state["session_error"]:
                    route.fulfill(status=503,json={"message":"Provider unavailable"},headers=headers)
                    return
                # Return an opaque provider session credential; only /token is JWT.
                data={"user":user,"session":{**session,"token":"opaque-session-cookie"}} if state["signed"] else None
            elif "/token" in url:
                state["tokens"]+=1
                key="bad_audience" if state["token_mode"]=="invalid" else "expired" if state["token_mode"]=="renew" and state["tokens"]==1 else who
                data={"token":tokens[key]} if state["signed"] else {}
            else:data={}
            route.fulfill(status=200,body=json.dumps(data),content_type="application/json",headers=headers)
        c.route("https://auth.invalid/**",intercept)
        if broken:
            c.route(api_base+"/api/v1/account",lambda r:r.fulfill(status=503,json={"detail":"API authentication is not configured"},headers={"access-control-allow-origin":base,"access-control-allow-headers":"*","access-control-allow-methods":"*"}))
        pg=c.new_page();pg.on("pageerror",lambda e:errors.append(str(e)))
        pg.fixture=state
        return pg
    no_demo=page("riya")
    no_demo.goto(base+"/demo")
    expect(no_demo.get_by_test_id("auth-01")).to_be_visible(timeout=20000)
    expect(no_demo.get_by_text("Pick who you are")).to_have_count(0)
    print("PASS old demo entry redirects to real sign-in")
    brand=page("riya")
    brand.goto(base+"/brand/inbox/"+tid)
    expect(brand.get_by_role("button",name="Sign in",exact=True)).to_be_visible(timeout=20000)
    expect(brand.get_by_test_id("auth-01")).to_be_visible()
    expect(brand.get_by_role("button",name="Continue with Google")).to_be_visible()
    expect(brand.get_by_test_id("github-signin")).to_have_count(0)
    expect(brand.get_by_test_id("microsoft-signin")).to_have_count(0)
    brand.get_by_role("button",name="Create an account").click()
    expect(brand.get_by_placeholder("Name")).to_be_visible()
    brand.get_by_role("button",name="Sign in",exact=True).click()
    expect(brand.get_by_placeholder("Name")).to_have_count(0)
    brand.get_by_placeholder("Email").fill("riya@example.test")
    password=brand.get_by_placeholder("Password")
    password.fill("password123")
    brand.get_by_role("button",name="Show password").click()
    expect(password).to_have_attribute("type","text")
    brand.get_by_role("button",name="Hide password").click()
    expect(password).to_have_attribute("type","password")
    brand.get_by_role("button",name="Sign in",exact=True).click()
    expect(brand.get_by_test_id("inbox")).to_be_visible(timeout=20000)
    assert brand.url.endswith("/brand/inbox/"+tid),brand.url
    brand.get_by_role("link",name="Back to workspaces").click()
    expect(brand.get_by_role("link",name="Open brand inbox")).to_be_visible()
    brand.get_by_role("link",name="Open brand inbox").click()
    expect(brand.get_by_test_id("inbox")).to_be_visible()
    brand.get_by_role("button",name="Sign out").click()
    expect(brand.get_by_role("button",name="Sign in",exact=True)).to_be_visible()
    print("PASS signed-out deep link -> email sign-in -> same inbox -> workspace -> inbox -> sign-out")
    oauth=page("riya");oauth.goto(base+"/brand/inbox/"+tid)
    expect(oauth.get_by_test_id("google-signin")).to_be_visible(timeout=20000)
    oauth.get_by_test_id("google-signin").click()
    expect(oauth.get_by_test_id("inbox")).to_be_visible(timeout=20000)
    assert oauth.url.endswith("/brand/inbox/"+tid),oauth.url
    assert oauth.fixture["verifier"]
    assert "neon_auth_session_verifier" not in oauth.url
    print("PASS simulated Google OAuth verifier callback returns to requested inbox")
    already=page("cara",True);already.goto(base+"/creator/inbox/"+tid)
    expect(already.get_by_test_id("inbox")).to_be_visible(timeout=20000)
    already.reload()
    expect(already.get_by_test_id("inbox")).to_be_visible(timeout=20000)
    assert already.fixture["signins"]==0
    print("PASS existing session opens inbox directly and survives reload")
    already.goto(base+"/workspace")
    already.get_by_role("link",name="Edit media kit").click()
    expect(already.get_by_role("heading",name="Creator profile")).to_be_visible(timeout=20000)
    bio=already.get_by_role("textbox",name="Bio",exact=True)
    expect(bio).to_be_visible(timeout=20000)
    bio.fill("Local browser test: coffee campaign")
    already.get_by_role("button",name="Save profile").click()
    expect(already.get_by_text("Profile saved.",exact=True)).to_be_visible(timeout=20000)
    already.reload()
    expect(bio).to_have_value("Local browser test: coffee campaign",timeout=20000)
    discovery=page("riya",True,viewport={"width":390,"height":844})
    discovery.goto(base+"/workspace")
    discovery.get_by_role("link",name="Discover creators").click()
    discovery.get_by_label("Search by name, handle, or keyword").fill("coffee campaign")
    discovery.get_by_role("button",name="Search",exact=True).click()
    expect(discovery.get_by_role("heading",name="Cara Sharma")).to_be_visible(timeout=20000)
    discovery.get_by_role("button",name="Open media kit").click()
    expect(discovery.get_by_text("Local browser test: coffee campaign",exact=True)).to_be_visible(timeout=20000)
    assert discovery.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    print("PASS creator profile persists through reload and is searchable by a brand")
    finance=page("fiona",True);finance.goto(base+"/brand/inbox")
    expect(finance.get_by_text("Inbox access denied")).to_be_visible(timeout=20000)
    finance.goto(base+"/brand/team");expect(finance.get_by_text("Access denied",exact=True)).to_be_visible(timeout=20000)
    finance.goto(base+"/brand/discover");expect(finance.get_by_text("Access denied",exact=True)).to_be_visible(timeout=20000)
    print("PASS finance inbox and team access denied")
    first=page("new");first.goto(base+"/creator/inbox")
    expect(first.get_by_role("button",name="Create an account")).to_be_visible(timeout=20000)
    first.get_by_role("button",name="Create an account").click()
    first.get_by_placeholder("Name").fill("New User")
    first.get_by_placeholder("Email").fill("new@example.test")
    first.get_by_placeholder("Password").fill("password123")
    first.get_by_role("button",name="Create account",exact=True).click()
    expect(first.get_by_role("heading",name="Verify your email")).to_be_visible(timeout=20000)
    first.get_by_label("Verification code").fill("123456")
    first.get_by_role("button",name="Verify email").click()
    expect(first.get_by_text("Set up your workspace")).to_be_visible(timeout=20000)
    assert first.fixture["verification_calls"]==1
    first.get_by_role("textbox",name="Workspace name").fill("New creator")
    first.get_by_role("button",name="Create workspace").click()
    expect(first.get_by_test_id("inbox")).to_be_visible(timeout=20000)
    print("PASS sign-up -> verify email by OTP -> new creator workspace -> inbox")
    broken=page("riya",True,True);broken.goto(base+"/brand/inbox")
    expect(broken.get_by_text("Signed in, but the API needs configuration")).to_be_visible(timeout=20000)
    expect(broken.get_by_text("Signed in",exact=True)).to_be_visible()
    print("PASS signed-in configuration failure explained, not a login loop")
    failed=page("riya",fail=True,viewport={"width":375,"height":812})
    failed.goto(base+"/brand/inbox")
    expect(failed.get_by_test_id("auth-01")).to_be_visible(timeout=20000)
    assert failed.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    failed.get_by_placeholder("Email").fill("riya@example.test")
    failed.get_by_placeholder("Password").fill("wrongpassword")
    failed.get_by_role("button",name="Sign in",exact=True).click()
    expect(failed.get_by_role("alert").filter(has_text="Invalid email or password")).to_be_visible(timeout=20000)
    expect(failed.get_by_test_id("inbox")).to_have_count(0)
    expect(failed.get_by_role("button",name="Sign in",exact=True)).to_be_enabled()
    print("PASS mobile Auth1 layout and failed sign-in remain on form")
    renewed=page("riya",True,token_mode="renew")
    renewed.goto(base+"/brand/inbox/"+tid)
    expect(renewed.get_by_test_id("inbox")).to_be_visible(timeout=20000)
    assert renewed.fixture["tokens"]==2,renewed.fixture
    print("PASS expired JWT renews once; real API accepts replacement")
    rejected=page("riya",True,token_mode="invalid")
    rejected.goto(base+"/brand/inbox/"+tid)
    expect(rejected.get_by_text("Signed in, but the API rejected your token")).to_be_visible(timeout=20000)
    expect(rejected.get_by_text("Diagnostic: token_audience_mismatch")).to_be_visible()
    expect(rejected.get_by_test_id("auth-01")).to_have_count(0)
    assert rejected.fixture["tokens"]==2,rejected.fixture
    rejected.evaluate("window.dispatchEvent(new Event('focus')); document.dispatchEvent(new Event('visibilitychange'))")
    rejected.wait_for_timeout(300)
    assert rejected.fixture["tokens"]==2 and rejected.fixture["signins"]==0
    rejected.fixture["token_mode"]=None
    rejected.get_by_role("button",name="Retry account access").click()
    expect(rejected.get_by_test_id("inbox")).to_be_visible(timeout=20000)
    assert rejected.fixture["signins"]==0
    print("PASS persistent JWT audience error retains session; explicit retry recovers without OAuth")
    expired=page("riya",True,token_mode="invalid")
    expired.goto(base+"/brand/inbox")
    expect(expired.get_by_text("Signed in, but the API rejected your token")).to_be_visible(timeout=20000)
    expired.fixture["signed"]=False
    expired.get_by_role("button",name="Retry account access").click()
    expect(expired.get_by_test_id("auth-01")).to_be_visible(timeout=20000)
    print("PASS confirmed missing provider session shows login")
    outage=page("riya",True)
    outage.fixture["session_error"]=True
    outage.goto(base+"/brand/inbox")
    expect(outage.get_by_text("Unable to verify your Neon session")).to_be_visible(timeout=20000)
    expect(outage.get_by_test_id("auth-01")).to_have_count(0)
    outage.fixture["session_error"]=False
    outage.get_by_role("button",name="Retry account access").click()
    expect(outage.get_by_test_id("inbox")).to_be_visible(timeout=20000)
    print("PASS provider outage does not present false login; retry restores account")
    assert not errors,errors
    browser.close()

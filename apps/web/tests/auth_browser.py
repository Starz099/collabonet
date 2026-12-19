"""Run against disposable local API/Vite with fixture JWTs. No real provider calls."""
import json
import os
from playwright.sync_api import sync_playwright,expect
tokens=json.load(open(os.environ["COLLABONET_LOCAL_TEST_TOKENS"]))
base="http://127.0.0.1:5173"
tid="30ca501d-05d6-5021-a215-3569ea7cad9f"
errors=[]
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.environ.get("COLLABONET_TEST_CHROMIUM"),headless=True,args=["--no-sandbox","--no-zygote","--disable-dev-shm-usage","--no-proxy-server"])
    def page(who,signed=False,broken=False,fail=False,viewport=None):
        c=browser.new_context(viewport=viewport or {"width":1440,"height":900})
        state={"signed":signed}
        def intercept(route):
            url=route.request.url
            headers={"access-control-allow-origin":base,"access-control-allow-credentials":"true","access-control-allow-methods":"GET,POST,OPTIONS","access-control-allow-headers":"*"}
            user={"id":who,"name":who,"email":who+"@example.test","emailVerified":True}
            session={"id":"test","userId":who,"token":tokens[who],"expiresAt":"2099-12-31T00:00:00Z"}
            if "/sign-in/email" in url and fail:
                route.fulfill(status=401,json={"message":"Invalid email or password"},headers=headers)
                return
            if "/sign-in/email" in url or "/sign-up/email" in url:state["signed"]=True;data={"user":user,"session":session,"token":tokens[who]}
            elif "/sign-in/social" in url:
                state["signed"]=True
                body=route.request.post_data_json
                assert body["provider"]=="google"
                assert body["callbackURL"]==base+"/start?next=%2Fbrand%2Finbox%2F"+tid
                data={"url":body["callbackURL"],"redirect":True}
            elif "/sign-out" in url:state["signed"]=False;data={"success":True}
            elif "/get-session" in url:data={"user":user,"session":session} if state["signed"] else None
            elif "/token" in url:data={"token":tokens[who]} if state["signed"] else {}
            else:data={}
            route.fulfill(status=200,body=json.dumps(data),content_type="application/json",headers=headers)
        c.route("https://auth.invalid/**",intercept)
        if broken:
            c.route("http://127.0.0.1:8000/api/v1/account",lambda r:r.fulfill(status=503,json={"detail":"API authentication is not configured"},headers={"access-control-allow-origin":base,"access-control-allow-headers":"*","access-control-allow-methods":"*"}))
        pg=c.new_page();pg.on("pageerror",lambda e:errors.append(str(e)))
        return pg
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
    print("PASS simulated Google OAuth callback returns to requested inbox")
    already=page("cara",True);already.goto(base+"/creator/inbox/"+tid)
    expect(already.get_by_test_id("inbox")).to_be_visible(timeout=20000)
    print("PASS existing session opens inbox directly")
    finance=page("fiona",True);finance.goto(base+"/brand/inbox")
    expect(finance.get_by_text("Inbox access denied")).to_be_visible(timeout=20000)
    finance.goto(base+"/brand/team");expect(finance.get_by_text("Access denied",exact=True)).to_be_visible(timeout=20000)
    print("PASS finance inbox and team access denied")
    first=page("new");first.goto(base+"/creator/inbox")
    expect(first.get_by_role("button",name="Create an account")).to_be_visible(timeout=20000)
    first.get_by_role("button",name="Create an account").click()
    first.get_by_placeholder("Name").fill("New User")
    first.get_by_placeholder("Email").fill("new@example.test")
    first.get_by_placeholder("Password").fill("password123")
    first.get_by_role("button",name="Create account",exact=True).click()
    expect(first.get_by_text("Set up your workspace")).to_be_visible(timeout=20000)
    first.get_by_role("textbox",name="Workspace name").fill("New creator")
    first.get_by_role("button",name="Create workspace").click()
    expect(first.get_by_test_id("inbox")).to_be_visible(timeout=20000)
    print("PASS sign-up with new identity -> new creator workspace -> inbox")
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
    assert not errors,errors
    browser.close()

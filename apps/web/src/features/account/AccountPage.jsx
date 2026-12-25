import {useState,useEffect} from "react";
import {Link,useNavigate,useSearchParams} from "react-router-dom";
import AuthPanel from "../../AuthPanel.jsx";
import {authClient,demoMode} from "../../auth.js";
import {useAuth} from "./AuthContext.jsx";
import {routeDecision,safeReturn} from "./access.js";
import {api} from "../messaging/api.js";
import {useApp} from "../../store.jsx";
import {CREATOR_ME,MANAGER_PEOPLE,PEOPLE_LIST,ROLE_LABEL,creatorById} from "../../lib/data.js";

const demoHome=key=>key==="creator"||key.startsWith("manager")?"/creator/dashboard":"/brand/dashboard";

export default function AccountPage({workspace=false}){
  const auth=useAuth(), app=useApp(), nav=useNavigate(), [params]=useSearchParams();
  const next=safeReturn(params.get("next"));
  const [persona,setPersona]=useState("creator"),[name,setName]=useState(""),[error,setError]=useState(""),[busy,setBusy]=useState(false);
  const [demoKey,setDemoKey]=useState(app.session?.key||"creator");
  useEffect(()=>{
    if(!demoMode&&auth.status==="ready"&&!workspace&&params.has("next"))nav(next,{replace:true});
  },[auth.status,workspace,next,params,nav]);
  const onboard=async e=>{
    e.preventDefault();setBusy(true);setError("");
    try{await api("/account/onboard","POST",{persona,name:name.trim()});await auth.refresh();}
    catch(e){setError(e.message);}finally{setBusy(false);}
  };
  if(demoMode){
    const continueAsDemo=()=>{
      app.signIn(demoKey);
      nav(params.has("next")&&next!=="/workspace"?next:demoHome(demoKey),{replace:true});
    };
    return <section className="mx-auto max-w-3xl p-6 sm:p-10">
      <Link to="/" className="text-sm text-accent">← CollaboNet</Link>
      <h1 className="mt-5 text-2xl font-semibold">Local demo workspaces</h1>
      <p className="mt-2 text-sm text-muted">Authentication is bypassed only in the local Vite development server. Choose a seeded demo role to explore the UI; live messaging and protected API requests still require a real sign-in.</p>
      <label className="mt-6 block text-sm font-medium">Demo account
        <select className="mt-2 h-11 w-full rounded-lg border border-line bg-white px-3" value={demoKey} onChange={e=>setDemoKey(e.target.value)}>
          <optgroup label="Company · Lumen Beverages">
            {PEOPLE_LIST.map(person=><option key={person.key} value={person.key}>{person.name} · {ROLE_LABEL[person.role]}{person.branch?` (${person.branch})`:""}</option>)}
          </optgroup>
          <optgroup label={`Creator · ${creatorById(CREATOR_ME).name}`}>
            <option value="creator">{creatorById(CREATOR_ME).name} · Creator</option>
            {Object.values(MANAGER_PEOPLE).map(manager=><option key={manager.key} value={manager.key}>{manager.name} · Manager ({manager.preset})</option>)}
          </optgroup>
        </select>
      </label>
      <button onClick={continueAsDemo} className="mt-4 rounded-lg bg-ink px-4 py-2.5 text-white">Continue to demo workspace</button>
      {app.session&&<p className="mt-3 text-sm text-muted">Current demo role: {app.actor.name} · {app.actor.roleLabel}</p>}
    </section>;
  }
  const a=auth.account;
  return <section className="mx-auto max-w-3xl p-6 sm:p-10">
    <Link to="/" className="text-sm text-accent">← CollaboNet</Link>
    {(auth.identity||auth.status==="unconfigured")&&<h1 className="mt-5 text-2xl font-semibold">{auth.status==="ready"?"Your workspaces":auth.status==="onboarding"?"Set up your workspace":"Your account"}</h1>}
    <AuthPanel returnTo={next}/>
    {auth.status==="onboarding"&&<form onSubmit={onboard} className="mt-5 grid gap-3 rounded-xl border border-line bg-white p-5">
      <p>Choose a new workspace. To join an existing brand or manage a creator, ask their administrator to assign your account.</p>
      <label>Workspace type<select className="ml-2 rounded border p-2" value={persona} onChange={e=>setPersona(e.target.value)}><option value="creator">Creator profile</option><option value="brand">New brand (owner)</option></select></label>
      <label>Workspace name<input className="ml-2 rounded border p-2" required minLength={2} maxLength={120} value={name} onChange={e=>setName(e.target.value)}/></label>
      <button disabled={busy} className="rounded-lg bg-ink p-2 text-white">{busy?"Creating…":"Create workspace"}</button>
    </form>}
    {error&&<p role="alert" className="text-red-700">{error}</p>}
    {["configuration","unavailable","denied","api_rejected","session_unavailable","unconfigured"].includes(auth.status)&&<div role="alert" className="mt-4 rounded-lg border border-line p-4">
      <h2 className="font-semibold">{auth.status==="configuration"?"Signed in, but the API needs configuration":auth.status==="denied"?"Account access denied":auth.status==="api_rejected"?"Signed in, but the API rejected your token":auth.status==="session_unavailable"?"Unable to verify your Neon session":auth.status==="unconfigured"?"Authentication is not configured":"Unable to connect to your account"}</h2>
      <p className="mt-2 text-sm text-muted">{auth.error||(auth.status==="unconfigured"&&!authClient?"Set VITE_NEON_AUTH_URL for the web app, then rebuild it.":"Check the authentication configuration.")}</p>
      {auth.code&&<p className="mt-1 text-xs text-muted">Diagnostic: {auth.code}</p>}
      {auth.status==="api_rejected"&&<p className="mt-2 text-sm text-muted">Your provider session is still present. Retry account access without signing in again.</p>}
      {auth.status!=="unconfigured"&&<button onClick={auth.refresh} className="mt-3 rounded bg-ink px-3 py-2 text-white">Retry account access</button>}
    </div>}
    {auth.status==="ready"&&<div className="mt-6 grid gap-3">
      {!a.workspaces?.length&&<p>No active role assignments. Ask an administrator for access.</p>}
      {a.workspaces?.map((w,i)=><article key={w.id+":"+i} className="rounded-xl border border-line bg-white p-4">
        <p className="font-semibold">{w.name}</p><p className="text-sm text-muted">{w.side} · {w.role}{w.branch?" · "+w.branch:""}</p>
        {w.can_inbox&&<Link className="mt-3 inline-block rounded bg-ink px-3 py-2 text-white" to={"/"+w.side+"/inbox"}>Open {w.side} inbox</Link>}
        {w.side==="brand"&&routeDecision({sides:["brand"],workspaces:[w]},"brand","discover")==="allowed"&&
          <Link className="ml-3 inline-block text-accent" to={"/brand/discover?workspace="+encodeURIComponent(w.id)}>Discover creators</Link>}
        {w.side==="creator"&&routeDecision({sides:["creator"],workspaces:[w]},"creator","profile")==="allowed"&&
          <Link className="ml-3 inline-block text-accent" to={"/creator/profile?workspace="+encodeURIComponent(w.id)}>Edit media kit</Link>}
        <details className="mt-3 text-sm"><summary>Assigned permission scopes</summary><ul className="mt-2 list-disc pl-5 text-muted">{w.permissions.map((g,j)=><li key={j}>{g.permission_key}{g.scope?" · "+g.scope:""}{g.condition_key?" · "+g.condition_key:""}{g.requires_step_up?" · requires step-up":""}{g.requires_flag?" · "+g.requires_flag:""}{g.limit_kind?" · limit "+g.limit_kind:""}</li>)}</ul></details>
      </article>)}

    </div>}
  </section>;
}

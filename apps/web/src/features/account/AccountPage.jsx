import {useState,useEffect} from "react";
import { Select } from "../../components/ui.jsx";
import {Link,useNavigate,useSearchParams} from "react-router-dom";
import AuthPanel from "../../AuthPanel.jsx";
import {authClient,demoMode} from "../../auth.js";
import {useAuth} from "./AuthContext.jsx";
import {routeDecision,safeReturn,personaOf} from "./access.js";
import {api} from "../messaging/api.js";
import ManagerInvites from "../creator-team/ManagerInvites.jsx";
import {useOpenManagedWorkspace} from "../creator-team/InviteNotice.jsx";
import {demoPersona,fetchPersonas,createDemoWorkspace} from "./demo-session.js";

const homeOf=persona=>`/${personaOf(persona.workspaces[0])||"brand"}/dashboard`;

// Seeded personas from GET /api/v1/demo/personas. Signing in asks the API for a token for that
// persona; every page then loads the persona's seeded data from Postgres through the API.
function DemoSignIn({next,hasNext}){
  const auth=useAuth(), nav=useNavigate(); const open=useOpenManagedWorkspace();
  const [personas,setPersonas]=useState(null),[key,setKey]=useState(demoPersona()),[error,setError]=useState(""),[busy,setBusy]=useState(false);
  const [draft,setDraft]=useState({key:"",kind:"brand",name:""}),[creating,setCreating]=useState(false),[created,setCreated]=useState("");
  useEffect(()=>{fetchPersonas().then(list=>{setPersonas(list);setKey(k=>k&&list.some(p=>p.key===k)?k:list[0]?.key||"");}).catch(e=>setError(e.message));},[]);
  const groups={};
  for(const p of personas||[]){const w=p.workspaces[0];const kind=w.side==="creator"?"Creator":w.kind==="agency"?"Agency":"Brand";const label=`${kind} · ${w.name}`;(groups[label]||=[]).push(p);}
  const go=async()=>{
    const persona=personas.find(p=>p.key===key);
    if(!persona)return;
    setBusy(true);setError("");
    await auth.signInDemo(key);
    setBusy(false);
    nav(hasNext&&next!=="/workspace"&&next.startsWith(`/${personaOf(persona.workspaces[0])}`)?next:homeOf(persona),{replace:true});
  };
  const create=async e=>{
    e.preventDefault();setCreating(true);setError("");setCreated("");
    try{
      const body={key:draft.key.trim()||key,kind:draft.kind,name:draft.name.trim()};
      await createDemoWorkspace(body);
      const list=await fetchPersonas();setPersonas(list);setKey(body.key);
      setCreated(`Created ${body.name}. Sign in as ${body.key} to open it.`);
      setDraft({key:"",kind:"brand",name:""});
    }catch(e){setError(e.message);}finally{setCreating(false);}
  };
  return <section className="mx-auto max-w-3xl p-6 sm:p-10">
    <Link to="/" className="text-sm text-accent">← CollaboNet</Link>
    <h1 className="mt-5 text-2xl font-semibold">Local demo workspaces</h1>
    <p className="mt-2 text-sm text-muted">Sign in as a seeded persona. The API issues a short-lived demo token, and every page loads that persona's data from the database through the API with the same permission checks as a real account. Demo sign-in only works when the API runs with DEMO_AUTH=true.</p>
    {error&&<p role="alert" className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-bad">{error}</p>}
    {!personas&&!error&&<p className="mt-6 text-sm text-muted">Loading personas…</p>}
    {personas&&<>
      <label className="mt-6 block text-sm font-medium">Demo persona
        <Select className="mt-2 h-11 w-full rounded-lg border border-line bg-white px-3" value={key} onChange={e=>setKey(e.target.value)}>
          {Object.entries(groups).map(([label,list])=><optgroup key={label} label={label}>
            {list.map(p=>{const w=p.workspaces[0];return <option key={p.key} value={p.key}>{p.full_name}{p.account_kind==="company_staff"&&p.username?` (${p.username})`:""} · {w.role}{w.branch?` (${w.branch})`:""}</option>;})}
          </optgroup>)}
        </Select>
      </label>
      <button disabled={busy||!key} onClick={go} className="mt-4 rounded-lg bg-ink px-4 py-2.5 text-white disabled:opacity-50">{busy?"Signing in…":"Continue"}</button>
      <form onSubmit={create} className="mt-8 grid gap-3 rounded-xl border border-line bg-white p-5">
        <p className="font-medium">Create workspace</p>
        <p className="text-sm text-muted">Demo-only: creates a brand, agency or creator with zero roles. Normal onboarding needs a verified email.</p>
        <div className="grid gap-3 sm:grid-cols-3">
          <label className="text-sm">Persona key<input className="mt-1 h-10 w-full rounded border border-line px-2" value={draft.key} onChange={e=>setDraft({...draft,key:e.target.value})} placeholder={key||"new.persona"} pattern="[a-z0-9._-]+"/></label>
          <label className="text-sm">Type<Select className="mt-1 h-10 w-full rounded border border-line px-2" value={draft.kind} onChange={e=>setDraft({...draft,kind:e.target.value})}><option value="brand">Brand</option><option value="agency">Agency</option><option value="creator">Creator</option></Select></label>
          <label className="text-sm">Name<input className="mt-1 h-10 w-full rounded border border-line px-2" required minLength={2} maxLength={120} value={draft.name} onChange={e=>setDraft({...draft,name:e.target.value})}/></label>
        </div>
        <button disabled={creating} className="w-fit rounded-lg bg-ink px-4 py-2 text-white disabled:opacity-50">{creating?"Creating…":"Create workspace"}</button>
        {created&&<p className="text-sm text-ok">{created}</p>}
      </form>
    </>}
    {auth.status==="ready"&&auth.account.pending_manager_invites>0&&<div className="mt-6"><h2 className="mb-2 font-semibold">Invites to manage a creator</h2><ManagerInvites compact onAccepted={open}/></div>}
    {auth.status==="ready"&&<p className="mt-3 text-sm text-muted">Signed in as {auth.account.full_name}. <button className="text-accent" onClick={()=>nav(homeOf({workspaces:auth.account.workspaces}))}>Open workspace</button> · <button className="text-accent" onClick={auth.signOut}>Sign out</button></p>}
    {["denied","api_rejected","configuration","unavailable"].includes(auth.status)&&<p role="alert" className="mt-3 text-sm text-bad">{auth.error}</p>}
  </section>;
}

export default function AccountPage({workspace=false}){
  const auth=useAuth(), nav=useNavigate(), [params]=useSearchParams(); const open=useOpenManagedWorkspace();
  const next=safeReturn(params.get("next"));
  const [persona,setPersona]=useState("creator"),[name,setName]=useState(""),[error,setError]=useState(""),[busy,setBusy]=useState(false);
  useEffect(()=>{
    if(!demoMode&&auth.status==="ready"&&!workspace&&params.has("next"))nav(next,{replace:true});
  },[auth.status,workspace,next,params,nav]);
  const onboard=async e=>{
    e.preventDefault();setBusy(true);setError("");
    try{await api("/account/onboard","POST",{persona,name:name.trim()});await auth.refresh();}
    catch(e){setError(e.message);}finally{setBusy(false);}
  };
  if(demoMode)return <DemoSignIn next={next} hasNext={params.has("next")}/>;
  const a=auth.account;
  return <section className="mx-auto max-w-3xl p-6 sm:p-10">
    <Link to="/" className="text-sm text-accent">← CollaboNet</Link>
    {(auth.identity||auth.status==="unconfigured")&&<h1 className="mt-5 text-2xl font-semibold">{auth.status==="ready"?"Your workspaces":auth.status==="onboarding"?"Set up your workspace":"Your account"}</h1>}
    <AuthPanel returnTo={next}/>
    {auth.status==="onboarding"&&<form onSubmit={onboard} className="mt-5 grid gap-3 rounded-xl border border-line bg-white p-5">
      <p>Choose a new workspace. To join an existing brand or manage a creator, ask their administrator to assign your account.</p>
      <label>Workspace type<Select className="ml-2 rounded border p-2" value={persona} onChange={e=>setPersona(e.target.value)}><option value="creator">Creator profile</option><option value="brand">New brand (owner)</option><option value="agency">New agency (owner)</option></Select></label>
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
      <ManagerInvites compact onAccepted={open}/>
      {!a.workspaces?.length&&<p>No access yet. Ask an administrator to assign a role, or create a workspace below.</p>}
      {a.workspaces?.map((w,i)=><article key={w.id+":"+i} className="rounded-xl border border-line bg-white p-4">
        <p className="font-semibold">{w.name}</p><p className="text-sm text-muted">{w.side}{w.kind?` · ${w.kind}`:""} · {w.role}{w.branch?" · "+w.branch:""}</p>
        {!w.owner&&!(w.effective||[]).length&&<p className="mt-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-warn">No access yet. Your membership has no roles, so every action is denied until an administrator assigns one.</p>}
        {w.can_inbox&&<Link className="mt-3 inline-block rounded bg-ink px-3 py-2 text-white" to={"/"+w.side+"/inbox"}>Open {w.side} inbox</Link>}
        {personaOf(w)==="agency"&&<Link className="ml-3 inline-block text-accent" to="/agency/dashboard">Open agency</Link>}
        {personaOf(w)==="brand"&&routeDecision({sides:["brand"],workspaces:[w]},"brand","discover")==="allowed"&&
          <Link className="ml-3 inline-block text-accent" to={"/brand/discover?workspace="+encodeURIComponent(w.id)}>Discover creators</Link>}
        {w.side==="creator"&&routeDecision({sides:["creator"],workspaces:[w]},"creator","profile")==="allowed"&&
          <Link className="ml-3 inline-block text-accent" to={"/creator/profile?workspace="+encodeURIComponent(w.id)}>Edit media kit</Link>}
        <details className="mt-3 text-sm"><summary>Assigned permission scopes</summary><ul className="mt-2 list-disc pl-5 text-muted">{w.permissions.map((g,j)=><li key={j}>{g.permission_key}{g.scope?" · "+g.scope:""}{g.condition_key?" · "+g.condition_key:""}{g.requires_step_up?" · requires step-up":""}{g.requires_flag?" · "+g.requires_flag:""}{g.limit_kind?" · limit "+g.limit_kind:""}</li>)}</ul></details>
      </article>)}

    </div>}
  </section>;
}

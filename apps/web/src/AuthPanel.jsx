import {useState} from "react";
import {authClient} from "./auth.js";
import {useAuth} from "./features/account/AuthContext.jsx";
import {safeReturn} from "./features/account/access.js";

export default function AuthPanel({returnTo="/workspace"}){
  const auth=useAuth();
  const [mode,setMode]=useState("signin"),[name,setName]=useState(""),[email,setEmail]=useState(""),[password,setPassword]=useState(""),[error,setError]=useState(""),[busy,setBusy]=useState(false);
  const callbackURL=window.location.origin+"/start?next="+encodeURIComponent(safeReturn(returnTo));
  const attempt=async fn=>{
    setBusy(true);setError("");
    try{const result=await fn();if(result?.error)throw Error(result.error.message||"Authentication failed.");await auth.refresh();setPassword("");}
    catch(e){setError(e.message||"Authentication failed.");}finally{setBusy(false);}
  };
  if(!authClient)return null;
  if(auth.status==="loading")return <p>Checking sign-in…</p>;
  if(auth.identity&&auth.status!=="expired")return <div className="my-4 rounded-lg border border-line bg-white p-4">
    <p><strong>Signed in</strong> as {auth.identity.name||auth.identity.email}</p>
    <button className="mt-2 text-accent" onClick={()=>attempt(auth.signOut)} disabled={busy}>Sign out</button>
    {error&&<p role="alert">{error}</p>}
  </div>;
  return <div className="my-4 rounded-lg border border-line bg-white p-4">
    <form className="grid max-w-md gap-3" onSubmit={e=>{e.preventDefault();attempt(()=>mode==="signup"?authClient.signUp.email({name:name||email.split("@")[0],email,password,callbackURL}):authClient.signIn.email({email,password,callbackURL}));}}>
      {mode==="signup"&&<input className="rounded border p-2" placeholder="Name" value={name} onChange={e=>setName(e.target.value)}/>}
      <input className="rounded border p-2" type="email" placeholder="Email" required value={email} onChange={e=>setEmail(e.target.value)}/>
      <input className="rounded border p-2" type="password" placeholder="Password" required minLength={8} autoComplete={mode==="signup"?"new-password":"current-password"} value={password} onChange={e=>setPassword(e.target.value)}/>
      <button disabled={busy} className="rounded bg-ink p-2 text-white">{mode==="signup"?"Create account":"Sign in"}</button>
      <button disabled={busy} type="button" data-testid="google-signin" className="rounded border p-2" onClick={()=>attempt(()=>authClient.signIn.social({provider:"google",callbackURL}))}>Continue with Google</button>
      <button disabled={busy} type="button" className="text-accent" onClick={()=>setMode(mode==="signup"?"signin":"signup")}>{mode==="signup"?"Already have an account? Sign in":"Create an account"}</button>
    </form>
    {error&&<p role="alert" className="mt-2 text-red-700">{error}</p>}
  </div>;
}

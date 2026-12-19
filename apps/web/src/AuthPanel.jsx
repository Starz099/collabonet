import {useRef,useState} from "react";
import {FaGoogle,FaGithub,FaMicrosoft} from "react-icons/fa";
import {authClient} from "./auth.js";
import {useAuth} from "./features/account/AuthContext.jsx";
import {safeReturn} from "./features/account/access.js";
import {Auth1} from "./components/watermelon-ui/auth-01.jsx";

const providers={
  google:{name:"Google",icon:<FaGoogle className="size-4"/>},
  github:{name:"GitHub",icon:<FaGithub className="size-4"/>},
  microsoft:{name:"Microsoft",icon:<FaMicrosoft className="size-4"/>},
};
// Only expose providers enabled in the matching Neon Auth environment.
const enabled=[...new Set((import.meta.env.VITE_AUTH_SOCIAL_PROVIDERS??"google").split(",").map(v=>v.trim().toLowerCase()).filter(v=>Object.hasOwn(providers,v)))];

export default function AuthPanel({returnTo="/workspace"}){
  const auth=useAuth();
  const [mode,setMode]=useState("signin"),[error,setError]=useState(""),[busy,setBusy]=useState(false);
  const pending=useRef(false);
  const callbackURL=window.location.origin+"/start?next="+encodeURIComponent(safeReturn(returnTo));
  const attempt=async fn=>{
    if(pending.current)return;
    pending.current=true;setBusy(true);setError("");
    try{const result=await fn();if(result?.error)throw Error(result.error.message||"Authentication failed.");await auth.refresh({restart:true});}
    catch(e){setError(e.message||"Authentication failed.");}finally{pending.current=false;setBusy(false);}
  };
  if(!authClient)return null;
  if(auth.status==="loading")return <p role="status" className="py-8 text-center text-muted">Checking sign-in…</p>;
  if(auth.identity)return <div className="my-4 rounded-xl border border-line bg-white p-4">
    <p><strong>{auth.status==="session_unavailable"?"Last known account":"Signed in"}</strong> as {auth.identity.name||auth.identity.email}</p>
    <button className="mt-2 text-accent" onClick={()=>{if(pending.current)return;pending.current=true;setBusy(true);setError("");auth.signOut().catch(e=>setError(e.message)).finally(()=>{pending.current=false;setBusy(false);});}} disabled={busy}>Sign out</button>
    {error&&<p role="alert">{error}</p>}
  </div>;
  if(auth.status!=="signedout")return null;
  const signup=mode==="signup";
  return <Auth1
    key={mode}
    brandName="CollaboNet"
    heading={signup?"Create your account":"Welcome back"}
    subheading={signup?"Join CollaboNet as a brand or creator.":"Sign in to manage your collaborations and messages."}
    mode={mode}
    busy={busy}
    error={error}
    emailLabel="Email"
    emailPlaceholder="Email"
    passwordLabel="Password"
    passwordPlaceholder="Password"
    submitLabel={signup?"Create account":"Sign in"}
    socialProviders={enabled.map(id=>({...providers[id],id,onClick:()=>attempt(()=>authClient.signIn.social({provider:id,callbackURL}))}))}
    bottomPromptText={signup?"Already have an account?":"New to CollaboNet?"}
    bottomPromptLinkText={signup?"Sign in":"Create an account"}
    onBottomPromptClick={()=>{setError("");setMode(signup?"signin":"signup");}}
    onSubmit={(email,password,name)=>attempt(()=>signup?authClient.signUp.email({name:name.trim()||email.split("@")[0],email,password,callbackURL}):authClient.signIn.email({email,password,callbackURL}))}
  />;
}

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
const configured=[...new Set((import.meta.env.VITE_AUTH_SOCIAL_PROVIDERS??"").split(",").map(v=>v.trim().toLowerCase()).filter(v=>Object.hasOwn(providers,v)))];
const enabled=configured.length?configured:import.meta.env.DEV?["google"]:[];

export default function AuthPanel({returnTo="/workspace"}){
  const auth=useAuth();
  const [mode,setMode]=useState("signin"),[screen,setScreen]=useState("auth"),[error,setError]=useState(""),[notice,setNotice]=useState(""),[busy,setBusy]=useState(false);
  const [verificationEmail,setVerificationEmail]=useState(""),[verificationCode,setVerificationCode]=useState("");
  const [resetEmail,setResetEmail]=useState(""),[resetCode,setResetCode]=useState(""),[newPassword,setNewPassword]=useState("");
  const pending=useRef(false);
  const callbackURL=window.location.origin+"/start?next="+encodeURIComponent(safeReturn(returnTo));
  const attempt=async(fn,{refresh=true}={})=>{
    if(pending.current)return;
    pending.current=true;setBusy(true);setError("");
    try{
      const result=await fn();
      if(result?.error)throw Error(result.error.message||"Authentication failed.");
      if(refresh)await auth.refresh({restart:true});
      return result;
    }catch(e){setError(e.message||"Authentication failed.");return null;}
    finally{pending.current=false;setBusy(false);}
  };
  if(!authClient)return null;
  if(auth.status==="loading")return <p role="status" className="py-8 text-center text-muted">Checking sign-in…</p>;
  if(auth.identity)return <div className="my-4 rounded-xl border border-line bg-white p-4">
    <p><strong>{auth.status==="session_unavailable"?"Last known account":"Signed in"}</strong> as {auth.identity.name||auth.identity.email}</p>
    <button className="mt-2 text-accent" onClick={()=>{if(pending.current)return;pending.current=true;setBusy(true);setError("");auth.signOut().catch(e=>setError(e.message)).finally(()=>{pending.current=false;setBusy(false);});}} disabled={busy}>Sign out</button>
    {error&&<p role="alert">{error}</p>}
  </div>;
  const verifyEmail=async e=>{
    e.preventDefault();
    const result=await attempt(()=>authClient.emailOtp.verifyEmail({email:verificationEmail,otp:verificationCode}));
    if(result){
      setVerificationCode("");
      setScreen("auth");
      setMode("signin");
      setNotice(result.data?.session?"Email verified.":"Email verified. Sign in with your password.");
    }
  };
  const resendVerification=async email=>{
    const value=email?.trim();
    if(!value){setError("Enter your email address first.");return;}
    setVerificationEmail(value);setVerificationCode("");setNotice("");
    const result=await attempt(()=>authClient.emailOtp.sendVerificationOtp({email:value,type:"email-verification"}),{refresh:false});
    if(result){setScreen("verify");setNotice("If this address needs verification, a new code has been sent.");}
  };
  const requestPasswordReset=async email=>{
    const value=email?.trim();
    if(!value){setError("Enter your email address first.");return;}
    setResetEmail(value);setResetCode("");setNewPassword("");setNotice("");
    const result=await attempt(()=>authClient.forgetPassword.emailOtp({email:value}),{refresh:false});
    if(result){
      setScreen("reset");
      setNotice("If an account exists for this address, a password-reset code has been sent.");
    }
  };
  const resetPassword=async e=>{
    e.preventDefault();
    const result=await attempt(()=>authClient.emailOtp.resetPassword({email:resetEmail,otp:resetCode,password:newPassword}),{refresh:false});
    if(result){
      setScreen("auth");setMode("signin");setResetCode("");setNewPassword("");
      setNotice("Password reset. Sign in with your new password.");
    }
  };
  if(screen==="verify")return <form onSubmit={verifyEmail} className="mx-auto mt-6 max-w-sm rounded-xl border border-line bg-white p-5">
    <h2 className="text-xl font-semibold">Verify your email</h2>
    <p className="mt-2 text-sm text-muted">Enter the code sent to {verificationEmail}.</p>
    <label className="mt-5 block text-sm font-medium">Verification code
      <input className="mt-1 h-10 w-full rounded-lg border border-line bg-soft px-3" autoComplete="one-time-code" inputMode="numeric" maxLength={10} value={verificationCode} onChange={e=>setVerificationCode(e.target.value)} required/>
    </label>
    {error&&<p role="alert" className="mt-3 text-sm text-bad">{error}</p>}
    {notice&&<p role="status" className="mt-3 text-sm text-muted">{notice}</p>}
    <button disabled={busy} className="mt-4 w-full rounded-lg bg-ink px-3 py-2 text-white">{busy?"Please wait…":"Verify email"}</button>
    <button type="button" disabled={busy} onClick={()=>resendVerification(verificationEmail)} className="mt-3 w-full text-sm text-accent">Resend code</button>
    <button type="button" disabled={busy} onClick={()=>{setScreen("auth");setMode("signin");setError("");setNotice("");}} className="mt-2 w-full text-sm text-muted">Back to sign in</button>
  </form>;
  if(screen==="reset")return <form onSubmit={resetPassword} className="mx-auto mt-6 max-w-sm rounded-xl border border-line bg-white p-5">
    <h2 className="text-xl font-semibold">Reset your password</h2>
    <p className="mt-2 text-sm text-muted">Enter the code sent to {resetEmail} and choose a new password.</p>
    <label className="mt-5 block text-sm font-medium">Reset code
      <input className="mt-1 h-10 w-full rounded-lg border border-line bg-soft px-3" autoComplete="one-time-code" inputMode="numeric" maxLength={10} value={resetCode} onChange={e=>setResetCode(e.target.value)} required/>
    </label>
    <label className="mt-3 block text-sm font-medium">New password
      <input className="mt-1 h-10 w-full rounded-lg border border-line bg-soft px-3" type="password" autoComplete="new-password" minLength={8} value={newPassword} onChange={e=>setNewPassword(e.target.value)} required/>
    </label>
    {error&&<p role="alert" className="mt-3 text-sm text-bad">{error}</p>}
    {notice&&<p role="status" className="mt-3 text-sm text-muted">{notice}</p>}
    <button disabled={busy} className="mt-4 w-full rounded-lg bg-ink px-3 py-2 text-white">{busy?"Please wait…":"Set new password"}</button>
    <button type="button" disabled={busy} onClick={()=>{setScreen("auth");setMode("signin");setError("");setNotice("");}} className="mt-3 w-full text-sm text-muted">Back to sign in</button>
  </form>;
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
    onBottomPromptClick={()=>{setError("");setNotice("");setMode(signup?"signin":"signup");}}
    onSubmit={async(email,password,name)=>{
      const result=await attempt(()=>signup
        ?authClient.signUp.email({name:name.trim()||email.split("@")[0],email:email.trim(),password,callbackURL})
        :authClient.signIn.email({email:email.trim(),password,callbackURL}),{refresh:!signup});
      if(signup&&result){
        if(result.data?.user?.emailVerified){
          await auth.refresh({restart:true});
        }else{
          setVerificationEmail(email.trim());setVerificationCode("");setNotice("A verification code has been sent to your email.");
          setScreen("verify");
        }
      }
    }}
    onForgotPasswordClick={requestPasswordReset}
    onVerifyEmailClick={resendVerification}
    notice={notice}
  />;
}

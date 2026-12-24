// Watermelon UI Auth1 (auth-01 registry item).
// Source: https://registry.watermelon.sh/r/auth-01.json
// Adapted to CollaboNet's existing Vite/React and Tailwind theme.
import {useId,useState} from "react";
import {Button,Card,Input} from "../ui.jsx";
import {MdLock,MdEmail,MdVisibility,MdVisibilityOff,MdPerson} from "react-icons/md";

const Separator=()=> <div role="separator" className="h-px flex-1 bg-line"/>;

export function Auth1({
  brandName="CollaboNet",
  brandDescriptor,
  heading="Access your workspace",
  subheading="Connect with your team.",
  emailLabel="Email",
  emailPlaceholder="Email",
  passwordLabel="Password",
  passwordPlaceholder="Password",
  submitLabel="Sign in",
  socialProviders=[],
  dividerText="or continue with",
  bottomPromptText="First time here?",
  bottomPromptLinkText="Create an account",
  onBottomPromptClick,
  onForgotPasswordClick,
  onVerifyEmailClick,
  notice="",
  onSubmit,
  mode="signin",
  busy=false,
  error="",
}) {
  const id=useId();
  const [email,setEmail]=useState("");
  const [name,setName]=useState("");
  const [password,setPassword]=useState("");
  const [showPassword,setShowPassword]=useState(false);
  const signup=mode==="signup";
  const handleSubmit=e=>{
    e.preventDefault();
    if(!busy)onSubmit?.(email,password,name);
  };

  return (
    <div className="flex w-full flex-col items-center justify-center px-0 py-6 sm:py-12" data-testid="auth-01">
      <div className="w-full max-w-sm space-y-5">
        <div className="flex flex-col items-center gap-2 text-center">
          <div className="grid size-10 place-items-center rounded-xl bg-accent text-xl font-semibold text-white" aria-hidden="true">C</div>
          <p className="text-lg font-semibold tracking-tight">{brandName}</p>
          {brandDescriptor&&<p className="text-sm text-muted">{brandDescriptor}</p>}
        </div>
        <Card className="rounded-4xl border-line bg-soft p-2">
          <div className="rounded-3xl bg-card px-4 py-6 shadow-[0_2px_4px_0px_rgba(0,0,0,0.12)] sm:px-5">
            <header className="space-y-1 pb-5 text-center">
              <h1 className="text-xl font-extrabold tracking-tight sm:text-2xl">{heading}</h1>
              <p className="text-sm leading-relaxed text-muted">{subheading}</p>
            </header>
            <div className="space-y-4">
              <form onSubmit={handleSubmit} className="space-y-4" aria-busy={busy}>
                <div className="space-y-3">
                  {signup&&<div className="relative">
                    <label htmlFor={id+"-name"} className="sr-only">Name</label>
                    <MdPerson className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-muted" aria-hidden="true"/>
                    <Input id={id+"-name"} placeholder="Name" autoComplete="name" value={name} onChange={e=>setName(e.target.value)} disabled={busy} className="h-10 bg-soft pl-10"/>
                  </div>}
                  <div className="relative">
                    <label htmlFor={id+"-email"} className="sr-only">{emailLabel}</label>
                    <MdEmail className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-muted" aria-hidden="true"/>
                    <Input id={id+"-email"} type="email" placeholder={emailPlaceholder} autoComplete="email" value={email} onChange={e=>setEmail(e.target.value)} disabled={busy} className="h-10 bg-soft pl-10" required/>
                  </div>
                  <div className="relative">
                    <label htmlFor={id+"-password"} className="sr-only">{passwordLabel}</label>
                    <MdLock className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-muted" aria-hidden="true"/>
                    <Input id={id+"-password"} type={showPassword?"text":"password"} placeholder={passwordPlaceholder} autoComplete={signup?"new-password":"current-password"} value={password} onChange={e=>setPassword(e.target.value)} disabled={busy} minLength={8} required className="h-10 bg-soft pr-11 pl-10"/>
                    <button type="button" onClick={()=>setShowPassword(v=>!v)} className="absolute top-1/2 right-2 grid size-8 -translate-y-1/2 place-items-center rounded-lg text-muted transition-colors hover:text-ink focus-visible:outline-2 focus-visible:outline-accent" aria-label={showPassword?"Hide password":"Show password"} aria-pressed={showPassword}>
                      {showPassword?<MdVisibilityOff className="size-4"/>:<MdVisibility className="size-4"/>}
                    </button>
                  </div>
                </div>
                <Button type="submit" variant="accent" disabled={busy} className="h-11 w-full bg-linear-to-b from-accent to-[#0a5045] text-sm font-semibold">
                  {busy?"Please wait…":submitLabel}
                </Button>
                {error&&<p role="alert" className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-bad">{error}</p>}
              </form>
              {notice&&<p role="status" className="text-center text-sm text-muted">{notice}</p>}
              {!signup&&(onForgotPasswordClick||onVerifyEmailClick)&&<div className="flex flex-wrap justify-center gap-x-4 gap-y-2 text-sm">
                {onForgotPasswordClick&&<button type="button" disabled={busy} onClick={()=>onForgotPasswordClick(email)} className="text-accent underline-offset-4 hover:underline">Forgot password?</button>}
                {onVerifyEmailClick&&<button type="button" disabled={busy} onClick={()=>onVerifyEmailClick(email)} className="text-accent underline-offset-4 hover:underline">Verify email with a code</button>}
              </div>}
              {socialProviders.length>0&&<>
                <div className="flex items-center gap-3">
                  <Separator/><span className="shrink-0 text-xs text-muted">{dividerText}</span><Separator/>
                </div>
                <div className="flex flex-wrap gap-2.5">
                  {socialProviders.map(provider=><Button key={provider.name} variant="secondary" type="button" className="min-w-0 flex-1 h-10 border-0 bg-soft text-xs font-medium shadow-xs" disabled={busy} onClick={provider.onClick} aria-label={"Continue with "+provider.name} data-testid={provider.id+"-signin"}>
                    <span aria-hidden="true">{provider.icon}</span><span>{provider.name}</span>
                  </Button>)}
                </div>
              </>}
            </div>
          </div>
          <footer className="px-3 pt-4 pb-3 text-center">
            <p className="text-sm text-muted">{bottomPromptText}{" "}
              <button type="button" onClick={onBottomPromptClick} disabled={busy} className="font-semibold text-accent underline-offset-4 hover:underline disabled:opacity-50">{bottomPromptLinkText}</button>
            </p>
          </footer>
        </Card>
      </div>
    </div>
  );
}

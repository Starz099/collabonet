import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { authClient } from "../../auth.js";

export default function MessagingShell({account,side,online,children}) {
  const [signoutError,setSignoutError]=useState("");
  const nav=useNavigate();
  return <div className="flex h-full flex-col bg-white text-[#171717]">
    <header className="flex h-[59px] shrink-0 items-center gap-3 border-b border-[#e5e5e5] px-4 sm:px-6">
      <Link to="/start" aria-label="Back to start" title="Back to start" className="mr-2 text-[#737373] hover:text-[#12685b]"><ArrowLeft size={18}/></Link>
      <span className="text-sm font-bold">CollaboNet</span>
      <span className="rounded-full bg-[#f3f2f1] px-2.5 py-1 text-xs max-sm:hidden">Inbox</span>
      <div className="ml-auto flex min-w-0 items-center gap-3">
        {account.sides?.length>1&&<select aria-label="Inbox workspace" className="rounded-md border border-[#e5e5e5] bg-white px-1.5 py-1 text-xs" value={side} onChange={e=>nav("/"+e.target.value+"/inbox")}>{account.sides.map(s=><option key={s}>{s}</option>)}</select>}
        <span className="truncate text-xs text-[#737373] max-sm:hidden">{account.full_name} · {online?"Synced":"Retrying"}</span>
        <button className="shrink-0 text-sm text-[#12685b] hover:underline" onClick={async()=>{try{const result=await authClient.signOut();if(result?.error)throw Error(result.error.message||"Unable to sign out");nav("/start",{replace:true});}catch(e){setSignoutError(e.message);}}}>Sign out</button>
      </div>
    </header>
    {signoutError&&<p role="alert" className="px-4 py-2 text-xs text-red-600">{signoutError}</p>}
    <main className="min-h-0 flex-1 overflow-hidden">{children}</main>
  </div>;
}

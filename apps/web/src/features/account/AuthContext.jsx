import {createContext,useContext,useCallback,useEffect,useRef,useState} from "react";
import {authClient} from "../../auth.js";
import {api} from "../messaging/api.js";

const Context=createContext(null);
export const useAuth=()=>useContext(Context);
export const DEMO_ENABLED=import.meta.env.VITE_ENABLE_DEMO==="true" || (import.meta.env.DEV && !authClient);

export function AuthProvider({children}){
  const [state,setState]=useState({status:authClient?"loading":"unconfigured",identity:null,account:null,error:""});
  const epoch=useRef(0);
  const refresh=useCallback(async()=>{
    const n=++epoch.current;
    if(!authClient)return;
    let identity=null;
    try{
      const {data,error}=await authClient.getSession();
      if(n!==epoch.current)return;
      if(error)throw Error(error.message||"Could not verify session.");
      identity=data?.user||null;
      if(!identity){setState({status:"signedout",identity:null,account:null,error:""});return;}
      const result=await api("/account");
      if(n!==epoch.current)return;
      if(result.subject!==identity.id)throw Error("Account identity changed. Sign out and sign in again.");
      setState({status:result.state==="onboarding"?"onboarding":"ready",identity,account:result.user,error:""});
    }catch(e){
      if(n!==epoch.current)return;
      setState({status:e.status===401?"expired":e.status===403?"denied":e.status===503?"configuration":"unavailable",identity,account:null,error:e.message||"Unable to verify account."});
    }
  },[]);
  useEffect(()=>{
    refresh();
    const check=()=>{if(!document.hidden)refresh();};
    const timer=setInterval(check,30000);
    window.addEventListener("focus",check);
    document.addEventListener("visibilitychange",check);
    return()=>{epoch.current++;clearInterval(timer);window.removeEventListener("focus",check);document.removeEventListener("visibilitychange",check);};
  },[refresh]);
  const signOut=async()=>{
    ++epoch.current;
    setState({status:"loading",identity:null,account:null,error:""});
    try{
      const r=await authClient.signOut();
      if(r?.error)throw Error(r.error.message||"Sign out failed");
      ++epoch.current;
      setState({status:"signedout",identity:null,account:null,error:""});
    }catch(e){await refresh();throw e;}
  };
  return <Context.Provider value={{...state,refresh,signOut}}>{children}</Context.Provider>;
}

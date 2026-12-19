import {createContext,useContext,useCallback,useEffect,useRef,useState} from "react";
import {authClient} from "../../auth.js";
import {api,invalidateTokens,onApiAuthFailure} from "../messaging/api.js";
import {initialState,resolveAccount,accountFailure} from "./session-state.js";

const Context=createContext(null);
export const useAuth=()=>useContext(Context);
export const DEMO_ENABLED=import.meta.env.VITE_ENABLE_DEMO==="true" || (import.meta.env.DEV && !authClient);

export function AuthProvider({children}){
  const [state,setState]=useState(()=>initialState(authClient?"loading":"unconfigured"));
  const current=useRef(state), epoch=useRef(0), inFlight=useRef(null), signingOut=useRef(false), lastCheck=useRef(0);
  const publish=useCallback(next=>{current.current=next;setState(next);},[]);
  const refresh=useCallback(({restart=false}={})=>{
    if(!authClient||signingOut.current)return Promise.resolve();
    if(inFlight.current&&!restart)return inFlight.current;
    if(restart)invalidateTokens({block:true});
    const n=++epoch.current;
    const previous=current.current;
    lastCheck.current=Date.now();
    const work=resolveAccount({
      // The pinned Neon SDK consumes X-Force-Fetch internally, bypassing
      // its in-memory session cache while retaining its OAuth verifier hooks.
      getSession:()=>authClient.getSession({query:{disableCookieCache:true},fetchOptions:{headers:{"X-Force-Fetch":"true"}}}),
      previousIdentity:previous.identity,
      onIdentity:identity=>{
        if(n!==epoch.current)throw Error("Account check superseded");
        if(restart||!identity||identity.id!==previous.identity?.id||!["ready","onboarding"].includes(previous.status)){
          invalidateTokens({block:!identity});
          // Don't expose the previous user's workspace during an identity change.
          if(identity?.id!==previous.identity?.id)publish({...initialState("loading"),identity});
        }
      },
      getAccount:()=>api("/account"),
    }).then(next=>{
      if(n===epoch.current){
        if(!["ready","onboarding"].includes(next.status))invalidateTokens({block:true});
        publish(next);
      }
    }).catch(()=>{
      // Superseded checks must not resurrect an old account.
      if(n===epoch.current)publish(initialState("session_unavailable"));
    }).finally(()=>{if(inFlight.current===work)inFlight.current=null;});
    inFlight.current=work;
    return work;
  },[publish]);
  useEffect(()=>{
    refresh();
    const check=()=>{
      // Recheck healthy sessions and cross-tab sign-ins, but stop automatic
      // requests on terminal API/provider failures until explicit retry.
      if(!document.hidden&&["ready","onboarding","signedout"].includes(current.current.status)&&Date.now()-lastCheck.current>=30000)refresh();
    };
    const timer=setInterval(check,60000);
    window.addEventListener("focus",check);
    document.addEventListener("visibilitychange",check);
    const off=onApiAuthFailure(error=>{
      const s=current.current;
      if(!inFlight.current&&["ready","onboarding"].includes(s.status)){
        invalidateTokens({block:true});
        publish(accountFailure(error,s.identity));
      }
    });
    return()=>{epoch.current++;inFlight.current=null;invalidateTokens({block:true});off();clearInterval(timer);window.removeEventListener("focus",check);document.removeEventListener("visibilitychange",check);};
  },[refresh,publish]);
  const signOut=async()=>{
    if(signingOut.current)return;
    signingOut.current=true;
    ++epoch.current;inFlight.current=null;
    invalidateTokens({block:true});
    publish(initialState("loading"));
    try{
      const r=await authClient.signOut();
      if(r?.error)throw Error("Sign out failed. Retry account access.");
      publish(initialState("signedout"));
    }catch(e){
      signingOut.current=false;
      await refresh();throw e;
    }finally{signingOut.current=false;}
  };
  return <Context.Provider value={{...state,refresh,signOut}}>{children}</Context.Provider>;
}

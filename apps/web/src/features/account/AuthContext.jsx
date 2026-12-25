import {createContext,useContext,useCallback,useEffect,useRef,useState} from "react";
import {authClient,demoMode} from "../../auth.js";
import {api,invalidateTokens,onApiAuthFailure} from "../messaging/api.js";
import {initialState,resolveAccount,accountFailure} from "./session-state.js";
import {useApp} from "../../store.jsx";

const Context=createContext(null);
export const useAuth=()=>useContext(Context);

export function AuthProvider({children}){
  const app=useApp();
  const [state,setState]=useState(()=>initialState(!demoMode&&authClient?"loading":demoMode?"signedout":"unconfigured"));
  const current=useRef(state), epoch=useRef(0), inFlight=useRef(null), signingOut=useRef(false), lastCheck=useRef(0);
  const publish=useCallback(next=>{current.current=next;setState(next);},[]);
  const refresh=useCallback(({restart=false}={})=>{
    if(demoMode||!authClient||signingOut.current)return Promise.resolve();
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
    if(demoMode)return;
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
    if(demoMode){app.signOut();return;}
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
  const actor=app.actor;
  const demoIdentity=demoMode&&actor?{id:app.session.key,name:actor.name,email:`${app.session.key}@demo.local`}:null;
  const demoAccount=demoMode&&actor?{id:app.session.key,full_name:actor.name,sides:[actor.persona],inbox_sides:[],workspaces:[]}:null;
  const value=demoMode
    ?{...initialState(actor?"ready":"signedout"),identity:demoIdentity,account:demoAccount,refresh,signOut}
    :{...state,refresh,signOut};
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

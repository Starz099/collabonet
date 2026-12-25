import {createContext,useContext,useCallback,useEffect,useRef,useState} from "react";
import {authClient,demoMode} from "../../auth.js";
import {api,invalidateTokens,onApiAuthFailure} from "../messaging/api.js";
import {initialState,resolveAccount,accountFailure} from "./session-state.js";
import {demoPersona,setDemoPersona} from "./demo-session.js";

const Context=createContext(null);
export const useAuth=()=>useContext(Context);

// Demo mode signs in as a seeded persona through POST /api/v1/demo/session, then loads the
// same /account the real sign-in uses. The account, roles and data all come from the API.
async function resolveDemoAccount(){
  const key=demoPersona();
  if(!key)return initialState("signedout");
  try{
    const result=await api("/account");
    if(result.state!=="ready")throw Object.assign(Error("This demo persona has no workspace."),{status:403});
    return {...initialState("ready"),identity:{id:result.subject,name:result.user.full_name,email:`${key}@demo`,demoKey:key},account:result.user};
  }catch(e){return accountFailure(e,{id:"demo:"+key,demoKey:key});}
}

export function AuthProvider({children}){
  const [state,setState]=useState(()=>initialState(demoMode?(demoPersona()?"loading":"signedout"):authClient?"loading":"unconfigured"));
  const current=useRef(state), epoch=useRef(0), inFlight=useRef(null), signingOut=useRef(false), lastCheck=useRef(0);
  const publish=useCallback(next=>{current.current=next;setState(next);},[]);
  const refresh=useCallback(({restart=false}={})=>{
    if(demoMode){
      if(restart||!inFlight.current){
        invalidateTokens();
        const n=++epoch.current;
        if(demoPersona())publish({...initialState("loading"),identity:current.current.identity});
        inFlight.current=resolveDemoAccount().then(next=>{if(n===epoch.current)publish(next);}).finally(()=>{inFlight.current=null;});
      }
      return inFlight.current;
    }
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
    if(demoMode){refresh({restart:true});return;}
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
  // Demo only: switch to another seeded persona. Clears cached tokens and reloads the account.
  const signInDemo=useCallback(key=>{
    setDemoPersona(key);
    invalidateTokens();
    return refresh({restart:true});
  },[refresh]);
  const signOut=async()=>{
    if(demoMode){setDemoPersona("");invalidateTokens();++epoch.current;publish(initialState("signedout"));return;}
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
  const value={...state,refresh,signOut,signInDemo};
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

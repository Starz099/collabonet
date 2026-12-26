import { authClient, demoMode } from "../../auth.js";
import {authError,createTokenManager} from "../account/token-manager.js";
import {demoToken} from "../account/demo-session.js";
const base = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");
const tokens=createTokenManager(()=>{
  // Local demo: the API signs a token for the chosen seeded persona. Same checks as Neon tokens.
  if(demoMode)return demoToken();
  if(!authClient)throw authError("Authentication is not configured.",503,"configuration");
  // Neon 0.9.0 token() uses the JWT endpoint, not session.token (which
  // can contain the opaque cookie credential). No manual cookie handling.
  return authClient.token();
});
export const invalidateTokens=options=>tokens.invalidate(options);
const listeners=new Set();
export function onApiAuthFailure(listener){listeners.add(listener);return ()=>listeners.delete(listener);}
export async function token(){return (await tokens.get()).value;}
export async function api(path, method="GET", body, signal) {
  const generation=tokens.generation();
  const send=async credential=>{
    tokens.assertCurrent(generation);
    return fetch(base + "/api/v1" + path, {
      method, signal, cache: "no-store", headers: { Authorization: "Bearer " + credential.value, ...(body!==undefined ? {"Content-Type":"application/json"} : {}) },
      ...(body!==undefined ? {body:JSON.stringify(body)} : {}),
    });
  };
  try{
    const credential=await tokens.get();
    let res=await send(credential);
    // Retry reads once. Writes are never automatically replayed.
    if(res.status===401&&method==="GET"){
      await res.body?.cancel();
      res=await send(await tokens.get(credential));
    }
    const result=await res.json().catch(()=>({}));
    tokens.assertCurrent(generation);
    if(!res.ok){
      const detail=result.detail;
      // FastAPI validation errors are a list: show the first field and its message.
      const first=Array.isArray(detail)?detail[0]:null;
      const listed=first?.msg?`${(first.loc||[]).filter((x)=>x!=="body").join(".")||"Input"}: ${first.msg.replace(/^Value error, /,"")}`:null;
      throw authError(typeof detail==="string"?detail:listed||detail?.message||"Request failed ("+res.status+")",res.status,detail?.code||"api_rejected");
    }
    return result;
  }catch(e){
    if(generation===tokens.generation()&&e.status===401&&e.code!=="session_changed"){
      for(const listener of listeners)listener(e);
    }
    throw e;
  }
}

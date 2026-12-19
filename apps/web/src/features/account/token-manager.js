// JWTs live only in memory. The provider cookie, not a local login flag,
// restores the session. Decoding is for cache expiry only, never authorization.
export function authError(message,status=401,code="token_unavailable"){
  return Object.assign(new Error(message),{status,code});
}
function expiresAt(token){
  try{
    const part=token.split(".")[1].replace(/-/g,"+").replace(/_/g,"/");
    const exp=JSON.parse(atob(part)).exp;
    return typeof exp==="number"&&Number.isFinite(exp)?exp*1000:0;
  }catch{return 0;}
}
export function createTokenManager(fetchToken,{now=Date.now}={}){
  let generation=0, cached=null, pending=null, blocked=false;
  function invalidate({block=false}={}){
    generation++;cached=null;pending=null;blocked=block;
  }
  function assertCurrent(g){
    if(g!==generation||blocked)throw authError("Account changed. Retry with the current session.",401,"session_changed");
  }
  async function get(rejected=null){
    const g=generation;
    assertCurrent(g);
    // A concurrent request may already have renewed the rejected credential.
    if(cached&&cached.until>now()&&(!rejected||cached!==rejected))return cached;
    if(pending)return pending;
    const request=Promise.resolve().then(fetchToken).then(({data,error})=>{
      assertCurrent(g);
      if(error||typeof data?.token!=="string"||!/^[-\w]+\.[-\w]+\.[-\w]+$/.test(data.token)){
        throw authError("Could not obtain an API token from Neon Auth.",error?.status>=500?503:401);
      }
      const until=Math.min(now()+30000,expiresAt(data.token)-15000);
      cached={value:data.token,until};
      return cached;
    }).finally(()=>{if(pending===request)pending=null;});
    pending=request;
    return request;
  }
  return {get,invalidate,assertCurrent,generation:()=>generation};
}

// A provider identity and access to CollaboNet are independent.
export const initialState=status=>({status,identity:null,account:null,error:"",code:""});
export function accountFailure(error,identity){
  const status=error.status===401?"api_rejected":error.status===403?"denied":error.status===503?"configuration":"unavailable";
  return {status,identity,account:null,error:error.message||"Unable to verify account.",code:error.code||""};
}
export async function resolveAccount({getSession,getAccount,previousIdentity,onIdentity}){
  let identity=previousIdentity;
  try{
    const {data,error}=await getSession();
    if(error)throw Error("Could not verify the Neon session. Retry account access.");
    if(data!=null&&(!data.user||typeof data.user.id!=="string"||!data.user.id))throw Error("Unexpected Neon session response. Retry account access.");
    identity=data?.user||null;
  }catch(e){
    return {...initialState("session_unavailable"),identity,error:e.message||"Could not verify the Neon session."};
  }
  onIdentity(identity);
  if(!identity)return initialState("signedout");
  try{
    const result=await getAccount();
    if(result.subject!==identity.id)throw Error("Account identity changed. Sign out and sign in again.");
    if(!["ready","onboarding"].includes(result.state))throw Error("Unknown account state.");
    return {...initialState(result.state),identity,account:result.user};
  }catch(e){return accountFailure(e,identity);}
}

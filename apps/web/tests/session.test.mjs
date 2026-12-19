import test from "node:test";
import assert from "node:assert/strict";
import {createTokenManager} from "../src/features/account/token-manager.js";
import {resolveAccount} from "../src/features/account/session-state.js";
const identity={id:"user-1",email:"example@test.invalid"};
const session=()=>({data:{user:identity}});
const account=()=>({subject:identity.id,state:"ready",user:{id:"local-user"}});
const jwt=(n,exp=1000)=>"eyJhbGciOiJFZERTQSJ9."+Buffer.from(JSON.stringify({exp,n})).toString("base64url")+".signature";
const error=(status,code)=>Object.assign(Error("Rejected"),{status,code});
const resolve=(getSession,getAccount,previousIdentity=null)=>resolveAccount({getSession,getAccount,previousIdentity,onIdentity:()=>{}});

test("provider session restores without an application login flag",async()=>{
  const state=await resolve(session,account);
  assert.equal(state.status,"ready");assert.equal(state.identity,identity);
});
test("API rejection retains provider identity and removes account privileges",async()=>{
  for(const [status,code,expected] of [[401,"token_issuer_mismatch","api_rejected"],[403,"denied","denied"],[503,"auth_configuration","configuration"]]){
    const state=await resolve(session,()=>{throw error(status,code);});
    assert.equal(state.status,expected);assert.equal(state.identity,identity);assert.equal(state.account,null);assert.equal(state.code,code);
  }
});
test("provider absence shows login; provider error never masquerades as signed out",async()=>{
  const absent=await resolve(()=>({data:null}),()=>assert.fail("unexpected API call"));
  assert.equal(absent.status,"signedout");
  const outage=await resolve(()=>({error:{message:"offline"}}),()=>assert.fail("unexpected API call"),identity);
  assert.equal(outage.status,"session_unavailable");assert.equal(outage.identity,identity);assert.equal(outage.account,null);
});
test("mismatched account subject cannot grant roles",async()=>{
  const state=await resolve(session,()=>({...account(),subject:"different"}));
  assert.equal(state.account,null);assert.equal(state.status,"unavailable");
});
test("simultaneous calls share one JWT request and renewal",async()=>{
  let calls=0;
  const m=createTokenManager(async()=>({data:{token:jwt(++calls)}}),{now:()=>0});
  const [a,b]=await Promise.all([m.get(),m.get()]);
  assert.equal(a,b);assert.equal(calls,1);
  const [c,d]=await Promise.all([m.get(a),m.get(b)]);
  assert.equal(c,d);assert.notEqual(c,a);assert.equal(calls,2);
  assert.equal(await m.get(a),c);
});
test("expiry and short cache lifetime trigger fresh token",async()=>{
  let now=0,calls=0;
  const m=createTokenManager(async()=>({data:{token:jwt(++calls,100)}}),{now:()=>now});
  await m.get();now=31000;await m.get();assert.equal(calls,2);
  now=90000;await m.get();await m.get();assert.equal(calls,4);
});
test("opaque provider session token and malformed response are rejected",async()=>{
  const m=createTokenManager(async()=>({data:{token:"opaque-session"}}));
  await assert.rejects(m.get(),{code:"token_unavailable"});
});
test("signout invalidates pending credentials and prevents reuse",async()=>{
  let finish;
  const m=createTokenManager(()=>new Promise(r=>{finish=r;}),{now:()=>0});
  const p=m.get();await Promise.resolve();m.invalidate({block:true});
  finish({data:{token:jwt(1)}});
  await assert.rejects(p,{code:"session_changed"});
  await assert.rejects(m.get(),{code:"session_changed"});
});

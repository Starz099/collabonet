import test from 'node:test';
import assert from 'node:assert/strict';
import {safeReturn,routeDecision,personaOf,personasOf} from '../src/features/account/access.js';
import {navFor} from '../src/lib/perms.js';
import {statusLabel,statusTone,expiryText,cooldownText,requestState,errorKind,stafferLine,capValue,acceptBody,swapAcceptBody} from '../src/features/agency/model.js';

const keys=list=>list.map(key=>({key}));
const agencyWs=(effective,extra={})=>({side:'brand',kind:'agency',id:'a1',effective:keys(effective),...extra});
const brandWs=effective=>({side:'brand',kind:'brand',id:'b1',effective:keys(effective)});
const creatorWs=effective=>({side:'creator',id:'c1',effective:keys(effective)});
const account=(...workspaces)=>({sides:[...new Set(workspaces.map(w=>w.side))],workspaces});

test('agency workspaces get their own persona; brand and creator keep theirs',()=>{
  assert.equal(personaOf(agencyWs([])),'agency');
  assert.equal(personaOf(brandWs([])),'brand');
  assert.equal(personaOf({side:'brand'}),'brand');
  assert.equal(personaOf(creatorWs([])),'creator');
  assert.deepEqual(personasOf(account(agencyWs([]),brandWs([]),creatorWs([]))),['agency','brand','creator']);
  assert.deepEqual(personasOf({sides:['creator']}),['creator']);
});

test('agency routes need real talent, team, branch and portfolio keys',()=>{
  const acc=account(agencyWs(['org.talent.creators.search','org.talent.roster.view','org.team.members.view','org.branches.list.view','org.portfolio.draft.view']));
  for(const path of ['find-creators','talent','team','branches','portfolio'])assert.equal(routeDecision(acc,'agency',path),'allowed',path);
  assert.equal(routeDecision(acc,'agency',''),'allowed');
  const requestsOnly=account(agencyWs(['org.talent.requests.view']));
  assert.equal(routeDecision(requestsOnly,'agency','talent'),'allowed');
  assert.equal(routeDecision(requestsOnly,'agency','find-creators'),'denied');
  assert.equal(routeDecision(requestsOnly,'agency','team'),'denied');
  const none=account(agencyWs([]));
  for(const path of ['find-creators','talent','team','branches','portfolio'])assert.equal(routeDecision(none,'agency',path),'denied',path);
});

test('agency denies unknown paths, inbox, and other personas',()=>{
  const acc=account(agencyWs(['org.talent.creators.search']),{...creatorWs(['creator.team.managers.manage'])});
  assert.equal(routeDecision(acc,'agency','secret'),'denied');
  assert.equal(routeDecision(acc,'agency','discover'),'denied');
  assert.equal(routeDecision({...acc,inbox_sides:['brand','creator']},'agency','inbox'),'denied');
  assert.equal(routeDecision(account(brandWs(['org.talent.creators.search'])),'agency','find-creators'),'denied');
  assert.equal(routeDecision(account(creatorWs([])),'agency',''),'denied');
});

test('an agency workspace does not unlock brand routes, and a brand does not unlock agency routes',()=>{
  const agencyOnly=account(agencyWs(['org.team.members.view','org.discover.search.run']));
  assert.equal(routeDecision(agencyOnly,'brand','team'),'denied');
  assert.equal(routeDecision(agencyOnly,'brand',''),'denied');
  const both=account(agencyWs(['org.talent.roster.view']),brandWs(['org.team.members.view']));
  assert.equal(routeDecision(both,'brand','team'),'allowed');
  assert.equal(routeDecision(both,'agency','team'),'denied');
  assert.equal(routeDecision(both,'agency','talent'),'allowed');
  assert.equal(routeDecision(both,'brand','talent'),'denied');
});

test('creator agency page is a creator route, owner-gated by the shell',()=>{
  assert.equal(routeDecision(account(creatorWs(['creator.team.managers.manage'])),'creator','team'),'allowed');
});

test('navigation is permission driven for agencies',()=>{
  const session={persona:'agency',effective:keys(['org.dashboard.home.view','org.talent.roster.view'])};
  const labels=navFor({},session).map(n=>n.to);
  assert.deepEqual(labels,['/agency/dashboard','/agency/talent']);
  assert.deepEqual(navFor({},{persona:'agency',effective:[]}),[]);
});

test('safeReturn allows /agency paths and still rejects tricks',()=>{
  for(const path of ['/agency','/agency/dashboard','/agency/talent'])assert.equal(safeReturn(path),path);
  for(const path of ['/agency/../x','/agency//evil','/agency/%2f','//agency','/agencyx','/agency\\x'])assert.equal(safeReturn(path),'/workspace',path);
});

test('status labels and tones',()=>{
  assert.equal(statusLabel('pending'),'Waiting for the creator');
  assert.equal(statusLabel('declined'),'Declined');
  assert.equal(statusLabel('some_new_state'),'some new state');
  assert.equal(statusTone('active'),'ok');
  assert.equal(statusTone('pending'),'warn');
  assert.equal(statusTone('unknown'),'muted');
});

test('expiry text counts days from expires_at',()=>{
  const now=Date.parse('2030-01-01T00:00:00Z');
  assert.equal(expiryText('2030-01-13T00:00:00Z',now),'Expires in 12 days');
  assert.equal(expiryText('2030-01-01T10:00:00Z',now),'Expires in 1 day');
  assert.equal(expiryText('2029-12-31T00:00:00Z',now),'Expired');
  assert.equal(expiryText('nope',now),'');
});

test('request button state shows pending and cooldown',()=>{
  const now=Date.parse('2030-01-01T00:00:00Z');
  assert.deepEqual(requestState({request_pending:true},now),{disabled:true,label:'Request sent',note:'Waiting for the creator to answer.'});
  const cool=requestState({cooldown_until:'2030-02-01T00:00:00Z'},now);
  assert.equal(cool.disabled,true);
  assert.match(cool.note,/^Can be asked again on /);
  assert.equal(requestState({cooldown_until:'2029-01-01T00:00:00Z'},now).disabled,false);
  assert.equal(requestState({cooldown_until:null},now).note,'');
  assert.equal(cooldownText(null,now),'');
});

test('API errors map to screen states',()=>{
  assert.equal(errorKind({status:404}),'locked');
  assert.equal(errorKind({status:403}),'forbidden');
  assert.equal(errorKind({status:409}),'conflict');
  assert.equal(errorKind({status:422}),'invalid');
  assert.equal(errorKind({status:500}),'error');
  assert.equal(errorKind(null),'error');
});

test('staffer line and signing cap helpers',()=>{
  assert.equal(stafferLine({staffer_name:'Max Rao',staffer_title:'Talent Manager'}),'Max Rao, Talent Manager');
  assert.equal(stafferLine({full_name:'Max Rao',job_title:null}),'Max Rao');
  assert.equal(capValue(' 5000 '),5000);
  assert.equal(capValue(''),null);
  assert.equal(capValue('-3'),null);
  assert.equal(capValue('abc'),null);
});

test('accept body: template, role id wins, signing only when on',()=>{
  const base={askMeFirst:true,stepUpEventId:'ev1'};
  assert.deepEqual(acceptBody({...base,templateKey:'negotiator'}),{ask_me_first:true,step_up_event_id:'ev1',delegated_signing_enabled:false,template_key:'negotiator'});
  const withRole=acceptBody({...base,roleId:'r1',templateKey:'negotiator'});
  assert.equal(withRole.role_id,'r1');
  assert.equal('template_key' in withRole,false);
  const signing=acceptBody({...base,templateKey:'x',signing:true,cap:'250.5',currency:'INR'});
  assert.equal(signing.delegated_signing_enabled,true);
  assert.equal(signing.delegated_signing_cap,250.5);
  assert.equal(signing.delegated_signing_currency,'INR');
  assert.equal('delegated_signing_cap' in acceptBody({...base,templateKey:'x',cap:'9'}),false);
  assert.deepEqual(swapAcceptBody({...base,templateKey:'negotiator'}),{ask_me_first:true,step_up_event_id:'ev1',template_key:'negotiator'});
  assert.equal('delegated_signing_enabled' in swapAcceptBody({...base,roleId:'r1'}),false);
});

test("the creator Agency page is allowed with the key that only the creator holds", () => {
  const creator = { sides: ["creator"], workspaces: [{ side: "creator", effective: [{ key: "creator.agency.requests.decide" }] }] };
  assert.equal(routeDecision(creator, "creator", "agency"), "allowed");
  assert.equal(routeDecision({ sides: ["creator"], workspaces: [{ side: "creator", effective: [] }] }, "creator", "agency"), "denied");
});

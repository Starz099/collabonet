import test from 'node:test';
import assert from 'node:assert/strict';
import {routeDecision,threadsFor,agencyInboxAllowed} from '../src/features/account/access.js';
import {navFor} from '../src/lib/perms.js';
import {feeLines,feeText,validateFee,validatePitch,validateInvite,pitchBody,parseTab,groupByStage,groupPitches,approvedText,canPropose,canRemove,canApproach,linkSummary,dealAccessNote} from '../src/features/agency/campaigns-model.js';

const keys=list=>list.map(key=>({key}));
const agencyWs=(effective,extra={})=>({side:'brand',kind:'agency',id:'a1',effective:keys(effective),...extra});
const account=(workspaces,inbox_sides=['brand'])=>({sides:['brand'],inbox_sides,workspaces});

test('fee text from the deal fee object and the pitch row', () => {
  assert.deepEqual(feeLines({payer:'none'}),['No agency fee']);
  const both=feeLines({payer:'both',brand_terms:'Flat retainer',creator_percent:'10.00',creator_amount:'50.00'});
  assert.equal(both[0],'The brand and the creator both pay the agency');
  assert.ok(both.includes('Brand fee terms: Flat retainer'));
  assert.ok(both.includes("Creator pays 10% of the creator's rate"));
  assert.ok(both.includes('That is 50.00 on the proposed rate'));
  assert.match(feeText({fee_payer:'creator',creator_fee_percent:12.5,brand_fee_terms:'ignored'}),/^The creator pays the agency\. Creator pays 12\.5%/);
  assert.doesNotMatch(feeText({fee_payer:'creator',creator_fee_percent:12.5,brand_fee_terms:'ignored'}),/ignored/);
  assert.deepEqual(feeLines(null),[]);
});

test('fee validation uses the same sentences as the API', () => {
  assert.deepEqual(validateFee({fee_payer:'none'}),{});
  assert.equal(validateFee({fee_payer:'creator',creator_fee_percent:''}).creator_fee_percent,'Say what percentage the creator pays.');
  assert.equal(validateFee({fee_payer:'brand',brand_fee_terms:'  '}).brand_fee_terms,'Describe what the brand pays the agency.');
  const both=validatePitch({fee_payer:'both',brand_fee_terms:'',creator_fee_percent:null});
  assert.equal(Object.keys(both).length,2);
  assert.ok(validateFee({fee_payer:'creator',creator_fee_percent:'101'}).creator_fee_percent);
  assert.deepEqual(validateFee({fee_payer:'creator',creator_fee_percent:'0'}),{});
  assert.deepEqual(validateFee({fee_payer:'brand',brand_fee_terms:'Retainer',creator_fee_percent:''}),{});
});

test('pitch body sends only the fee fields that apply', () => {
  const b=pitchBody({approach:' Plan ',timeline:'',fee_payer:'brand',brand_fee_terms:' Retainer ',creator_fee_percent:'5'},{brief_id:'b1'});
  assert.deepEqual(b,{fee_payer:'brand',approach:'Plan',timeline:null,brand_fee_terms:'Retainer',creator_fee_percent:null,brief_id:'b1'});
  assert.equal(pitchBody({fee_payer:'creator',creator_fee_percent:'7.5',brand_fee_terms:'x'}).creator_fee_percent,7.5);
  assert.equal(pitchBody({fee_payer:'creator',creator_fee_percent:'7.5',brand_fee_terms:'x'}).brand_fee_terms,null);
});

test('invite validation needs a positive rate', () => {
  assert.ok(validateInvite({proposed_rate:''}).proposed_rate);
  assert.ok(validateInvite({proposed_rate:'0'}).proposed_rate);
  assert.ok(validateInvite({proposed_rate:'-4'}).proposed_rate);
  assert.deepEqual(validateInvite({proposed_rate:'2500.50'}),{});
});

test('tab parsing falls back to the first allowed tab', () => {
  assert.equal(parseTab('?tab=invites'),'invites');
  assert.equal(parseTab('?tab=campaigns'),'campaigns');
  assert.equal(parseTab('?tab=nope'),'pitches');
  assert.equal(parseTab(''),'pitches');
  assert.equal(parseTab('?tab=pitches',['campaigns']),'campaigns');
});

test('slots group by stage and count approvals', () => {
  const slots=[{id:1,stage:'invited',status:'invited'},{id:2,stage:'approved_active',status:'approved'},{id:3,stage:'invited',status:'invited'},{id:4,stage:'consented',status:'consented'}];
  const g=groupByStage(slots);
  assert.deepEqual(g.map(x=>[x.stage,x.items.length]),[['invited',2],['approved_active',1],['consented',1]]);
  assert.equal(approvedText(slots,{required_creator_count:5}),'1 of 5 creators approved');
  assert.equal(approvedText([],{required_creator_count:2}),'0 of 2 creators approved');
  assert.equal(canPropose({status:'consented'}),true);
  assert.equal(canPropose({status:'invited'}),false);
  assert.equal(canRemove({status:'proposed'}),true);
  assert.equal(canRemove({status:'approved'}),false);
  const p=groupPitches([{status:'draft'},{status:'active'},{status:'draft'}]);
  assert.equal(p.draft.length,2);assert.equal(p.declined.length,0);
});

test('brand link state, cooldown and deal access', () => {
  const now=Date.parse('2026-01-10T00:00:00Z');
  assert.equal(canApproach({link:null},now),true);
  assert.equal(canApproach({link:{status:'requested'}},now),false);
  assert.equal(canApproach({link:{status:'linked'}},now),false);
  assert.equal(canApproach({link:{status:'declined',cooldown_until:'2026-02-01T00:00:00Z'}},now),false);
  assert.equal(canApproach({link:{status:'declined',cooldown_until:'2026-01-01T00:00:00Z'}},now),true);
  assert.equal(linkSummary({status:'linked',lead_name:'Maya'}).text,'Lead: Maya');
  assert.equal(linkSummary(null),null);
  assert.equal(dealAccessNote({access:'full'}),null);
  assert.match(dealAccessNote({access:'status_and_fee'}),/status and fee only/);
});

test('route decisions for the new agency paths', () => {
  const all=agencyWs(['org.opportunities.briefs.view','org.brands.directory.view','org.pitches.list.view','org.inbox.threads.view']);
  const acc=account([all]);
  for(const p of ['opportunities','brands','campaigns','inbox'])assert.equal(routeDecision(acc,'agency',p),'allowed',p);
  const none=account([agencyWs(['org.dashboard.home.view'])]);
  for(const p of ['opportunities','brands','campaigns','inbox'])assert.equal(routeDecision(none,'agency',p),'denied',p);
  assert.equal(routeDecision(account([agencyWs(['org.campaigns.list.view'])]),'agency','campaigns'),'allowed');
  assert.equal(routeDecision(account([all],[]),'agency','inbox'),'denied');
  assert.equal(routeDecision(acc,'agency','unknown'),'denied');
  assert.equal(routeDecision(acc,'creator','opportunities'),'denied');
});

test('agency nav entries follow permissions', () => {
  const ws=agencyWs(['org.opportunities.briefs.view','org.inbox.threads.view']);
  const labels=navFor({}, {persona:'agency',workspace:ws}).map(n=>n.label);
  assert.ok(labels.includes('Opportunities'));assert.ok(labels.includes('Inbox'));
  assert.ok(!labels.includes('Brands'));assert.ok(!labels.includes('Pitches & Campaigns'));
});

test('inboxes list only their own threads', () => {
  const t=[
    {id:'1',side:'agency',thread_type:'brand_agency',workspace_id:'a1'},
    {id:'2',side:'agency',thread_type:'brand_agency',workspace_id:'a2'},
    {id:'3',side:'brand',thread_type:'brand_agency',workspace_id:'b1'},
    {id:'4',side:'brand',thread_type:'brand_creator',workspace_id:'b1'},
    {id:'5',side:'creator',thread_type:'brand_creator',workspace_id:'c1'},
  ];
  assert.deepEqual(threadsFor(t,'agency','a1').map(x=>x.id),['1']);
  assert.deepEqual(threadsFor(t,'agency',undefined).map(x=>x.id),[]);
  assert.deepEqual(threadsFor(t,'brand','b1').map(x=>x.id),['4']);
  assert.deepEqual(threadsFor(t,'creator','c1').map(x=>x.id),['5']);
  const acc=account([agencyWs(['org.inbox.threads.view'])]);
  assert.equal(agencyInboxAllowed(acc,'a1'),true);
  assert.equal(agencyInboxAllowed(acc,'zz'),false);
});

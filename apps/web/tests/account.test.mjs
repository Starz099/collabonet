import test from 'node:test';
import assert from 'node:assert/strict';
import {safeReturn,inboxSides,routeDecision} from '../src/features/account/access.js';
import {navFor} from '../src/lib/perms.js';

test('OAuth callback returns to requested inbox; rejects external or malformed URLs',()=>{
  for(const path of ['/brand/inbox','/creator/inbox/abc','/messages/abc'])assert.equal(safeReturn(path),path);
  for(const path of [null,'//evil.com','https://evil.com','/brand/../start','/brand/%2f%2fevil.com','/brand/\\evil.com','/start'])assert.equal(safeReturn(path),'/workspace');
});
test('server-assigned role gates inboxes and deep links',()=>{
  const owner={sides:['brand'],inbox_sides:['brand'],workspaces:[{side:'brand',effective:[{key:'org.inbox.threads.view'},{key:'org.team.members.view'}]}]};
  assert.equal(routeDecision(owner,'brand','inbox'),'allowed');
  assert.equal(routeDecision(owner,'creator','inbox'),'denied');
  // Every screen is served by the API now, so a granted section is allowed and the API re-checks it.
  assert.equal(routeDecision(owner,'brand','team'),'allowed');
  assert.equal(routeDecision(owner,'brand',''),'allowed');
  assert.equal(routeDecision(owner,'brand','approvals'),'denied');
  const finance={sides:['brand'],inbox_sides:[],workspaces:[{side:'brand',effective:[{key:'org.approvals.queue.view'}]}]};
  assert.equal(routeDecision(finance,'brand','inbox'),'denied');
  assert.equal(routeDecision(finance,'brand','team'),'denied');
  assert.equal(routeDecision(finance,'brand','approvals'),'allowed');
  assert.equal(routeDecision(finance,'brand','unknown-section'),'denied');
  assert.deepEqual(inboxSides(null),[]);
});
test('brand and creator navigation expose a dashboard destination',()=>{
  const brand={persona:'brand',person:{role:'Owner'},workspace:{owner:true,effective:[{key:'org.dashboard.home.view'}]}};
  assert.equal(navFor({}, brand)[0].label,'Dashboard');
  assert.equal(navFor({}, {persona:'creator',isManager:false,workspace:{effective:[]}})[0].to,'/creator/dashboard');
});

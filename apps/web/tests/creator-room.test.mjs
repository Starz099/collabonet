import test from 'node:test';
import assert from 'node:assert/strict';
import {canSubmitItem,submitLabel,parseValue,changeRequestBody,signingLine,earningsQuery,totalsLine} from '../src/features/deal-room/creator.js';

test('resubmitting after a change request needs its own permission',()=>{
  assert.equal(canSubmitItem({work_submit:true,work_resubmit:false},{status:'in_progress'}),true);
  assert.equal(canSubmitItem({work_submit:true,work_resubmit:false},{status:'changes_requested'}),false);
  assert.equal(canSubmitItem({work_submit:false,work_resubmit:true},{status:'changes_requested'}),true);
  assert.equal(submitLabel({status:'changes_requested'},2),'Resubmit 2 files for review');
  assert.equal(submitLabel({status:'in_progress'},1),'Submit 1 file for review');
});

test('change request body keeps typed values and drops empty rows',()=>{
  assert.equal(parseValue('96'),96);
  assert.equal(parseValue('longer window'),'longer window');
  assert.equal(parseValue('  '),null);
  assert.deepEqual(changeRequestBody(' Shorter ',[{field_path:'exclusivity_days',proposed_value:'30',comment:''},{field_path:' ',proposed_value:'1'}]),
    {summary:'Shorter',items:[{field_path:'exclusivity_days',proposed_value:30,comment:null}]});
});

test('delegated signing line follows the creator-set cap and Ask me first',()=>{
  const manager=(over)=>({role:'manager',ask_me_first:false,delegated_signing:{enabled:true,cap:50000,currency:'INR'},...over});
  assert.equal(signingLine({role:'creator'}),null);
  assert.match(signingLine(manager()),/up to INR 50,000/);
  assert.match(signingLine(manager({ask_me_first:true})),/creator signs/);
  assert.match(signingLine(manager({delegated_signing:{enabled:false}})),/off/);
});

test('earnings query and totals',()=>{
  assert.equal(earningsQuery(),'');
  assert.equal(earningsQuery({status:'paid',dealId:'d1',offset:25}),'?status=paid&deal_id=d1&offset=25');
  assert.equal(totalsLine([{currency:'INR',paid:'1000',upcoming:'500'}]),'INR 1,000 paid, 500 coming');
  assert.equal(totalsLine([]),'No money released yet');
});

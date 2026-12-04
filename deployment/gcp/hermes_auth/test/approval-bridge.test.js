import test from 'node:test';
import assert from 'node:assert/strict';
import { ApprovalBridge, approvalPath, taskDigest, approvalExpiry } from '../src/approval-bridge.js';

const task={task_id:'task_'+'a'.repeat(24),target_node:'pi5',operation:'shell',payload:{command:'rm fixture'},client_id:'oauth-test',user_identity:'owner',required_scope:'terminal:execute',approval_reason:'Remove a disposable fixture.',approval_consequences:'Deletes the named fixture.',created_at:new Date().toISOString(),approval_expires_at:new Date(Date.now()+15*60*1000).toISOString(),status:'approval_required',requires_approval:true,approved:false,approval_level:'critical'};
const config={token:'fixture-owner-approval-secret',botToken:'existing-bot',chatId:'1',origin:'https://example.test'};
const response=(data,status=200)=>({ok:status>=200&&status<300,status,json:async()=>data});

test('approval integrity binds exact payload, target, requester, scope, reason, consequences and expiry',()=>{
 const digest=taskDigest(task);
 for(const change of [
  {...task,payload:{command:'rm other'}},{...task,target_node:'oracle'},
  {...task,client_id:'different-client'},{...task,user_identity:'different-user'},
  {...task,required_scope:'services:manage'},{...task,approval_reason:'different'},
  {...task,approval_consequences:'different'}, {...task,created_at:'2026-01-01'},
 ])assert.notEqual(taskDigest(change),digest);
 assert.ok(approvalExpiry(task)>Math.floor(Date.now()/1000));
 assert.throws(()=>approvalPath('../admin','approve'));
});

test('single approval endpoint only accepts an exact live pending task and has no TOTP step-up input',async()=>{
 const calls=[];let pending=[task];
 const bridge=new ApprovalBridge({...config,fetcher:async(url,opts)=>{
  calls.push([url,opts.method]);
  return url.includes('pending-approval')?response({tasks:pending}):response({task_id:task.task_id,status:'queued',approved:true});
 }});
 await assert.rejects(bridge.resolve(task.task_id,'approve','wrong'));
 await assert.rejects(bridge.resolve(task.task_id,'approve-all',taskDigest(task)));
 assert.equal(calls.filter(c=>c[1]==='POST').length,0);
 const result=await bridge.resolve(task.task_id,'approve',taskDigest(task));
 assert.equal(result.status,'queued');assert.match(calls.at(-1)[0],/\/approve$/);
 assert.equal(calls.at(-1)[1],'POST');
 pending=[];await assert.rejects(bridge.resolve(task.task_id,'deny',taskDigest(task)));
});

test('expired task is rejected before invoking approval API',async()=>{
 const expired={...task,created_at:new Date(Date.now()-16*60*1000).toISOString(),approval_expires_at:new Date(Date.now()-60*1000).toISOString()};
 const calls=[];const bridge=new ApprovalBridge({...config,fetcher:async(url,opts)=>{calls.push(opts.method);return response({tasks:[expired]});}});
 await assert.rejects(bridge.resolve(expired.task_id,'approve',taskDigest(expired)),/expired/i);
 assert.deepEqual(calls,['GET']);
});

test('status polling is scoped to approval service route',async()=>{
 const calls=[];const bridge=new ApprovalBridge({...config,fetcher:async(url,opts)=>{calls.push([url,opts.method]);return response({task_id:task.task_id,status:'completed'});}});
 assert.equal((await bridge.status(task.task_id)).status,'completed');
 assert.match(calls[0][0],/approval-status$/);assert.equal(calls[0][1],'GET');
});

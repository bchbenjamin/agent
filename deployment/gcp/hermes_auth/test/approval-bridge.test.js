import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { ApprovalBridge, notice, approvalPath, taskDigest } from '../src/approval-bridge.js';
const task={task_id:'task_'+ 'a'.repeat(24),target_node:'pi5',operation:'exec',payload:{argv:['rm','fixture']},client_id:'oauth-test',created_at:'2026-12-03',status:'approval_required',requires_approval:true,approved:false,approval_level:'critical'};
const config={token:'fixture',botToken:'fixture',chatId:'1',origin:'https://example.test'};
const ok=data=>({ok:true,json:async()=>data});
test('notification has scoped review links and excludes command payload',()=>{
 const msg=notice(task,config.origin,config.chatId);
 assert.match(msg.text,/Coneale external task awaiting owner approval/);
 assert.equal(msg.reply_markup.inline_keyboard[0].length,2);
 assert.match(msg.reply_markup.inline_keyboard[0][0].url,/intent=approve$/);
 assert.match(msg.reply_markup.inline_keyboard[0][1].url,/intent=deny$/);
 assert.ok(!JSON.stringify(msg).includes('fixture'));
 assert.throws(()=>approvalPath('../admin','approve'));
});
test('no mutation until explicit resolve, task digest and state verified',async()=>{
 const calls=[]; let pending=[task];
 const bridge=new ApprovalBridge({...config,fetcher:async(url,opts)=>{calls.push([url,opts.method]);return url.includes('pending-approval')?ok({tasks:pending}):ok({status:'queued'});}});
 await bridge.pending();
 await assert.rejects(bridge.resolve(task.task_id,'approve','wrong'));
 await assert.rejects(bridge.resolve(task.task_id,'approve-all',taskDigest(task)));
 assert.equal(calls.filter(c=>c[1]==='POST').length,0);
 await assert.rejects(bridge.resolve(task.task_id,'approve',taskDigest(task)));
 await assert.rejects(bridge.resolve(task.task_id,'approve',taskDigest(task),{routineOnly:true,criticalAuthenticated:true}));
 assert.equal(calls.filter(c=>c[1]==='POST').length,0);
 assert.equal((await bridge.resolve(task.task_id,'approve',taskDigest(task),{criticalAuthenticated:true})).status,'queued');
 assert.match(calls.at(-1)[0],/\/approve$/);
 pending=[];
 await assert.rejects(bridge.resolve(task.task_id,'deny',taskDigest(task)));
});
test('deny only calls owner cancel endpoint for selected pending task',async()=>{
 const calls=[];
 const bridge=new ApprovalBridge({...config,fetcher:async(url,opts)=>{calls.push([url,opts.method]);return url.includes('pending-approval')?ok({tasks:[task]}):ok({status:'cancelled'});}});
 assert.equal((await bridge.resolve(task.task_id,'deny',taskDigest(task))).status,'cancelled');
 assert.match(calls.at(-1)[0],/\/cancel$/);
});
test('retry and persistent duplicate prevention without automatic resolution',async()=>{
 const dir=await mkdtemp(join(tmpdir(),'approval-test-'));
 try{
 let sends=0;
 const fetcher=async(url,opts)=>{
   if(url.includes('pending-approval'))return ok({tasks:[task]});
   assert.match(url,/sendMessage$/);
   sends++;return sends===1?{ok:false}:ok({ok:true});
 };
 const params={...config,fetcher,stateFile:join(dir,'state.json')};
 const bridge=new ApprovalBridge(params);await bridge.load();
 await assert.rejects(bridge.tick());await bridge.tick();await bridge.tick();assert.equal(sends,2);
 const restarted=new ApprovalBridge(params);await restarted.load();await restarted.tick();assert.equal(sends,2);
 }finally{await rm(dir,{recursive:true,force:true});}
});
